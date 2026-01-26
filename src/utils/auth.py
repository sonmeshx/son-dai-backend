import logging
import time
from typing import Dict, Tuple

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ..config import config
from ..db.database import DbSessionDep
from ..models.sql_organisations import Organization
from ..models.sql_users import AuthenticatedUser, User
from ..models.sql_users_organizations import OrganizationRole
from ..services.service_organisation import OrganizationService
from ..services.service_user import UserService
from .auth0 import Auth0Service

# Security scheme for JWT tokens
security = HTTPBearer()

logger = logging.getLogger(__name__)

# Simple in-memory cache for authenticated users
# Key: access_token, Value: (AuthenticatedUser, expiry_timestamp)
# Cache TTL: 5 minutes - balances DB load reduction with user data freshness
_user_cache: Dict[str, Tuple[AuthenticatedUser, float]] = {}
_CACHE_TTL_SECONDS = 300  # 5 minutes


def _get_cached_user(access_token: str) -> AuthenticatedUser | None:
    """Get user from cache if not expired."""
    if access_token in _user_cache:
        user, expiry = _user_cache[access_token]
        if time.time() < expiry:
            return user
        # Expired, remove from cache
        del _user_cache[access_token]
    return None


def _cache_user(access_token: str, user: AuthenticatedUser) -> None:
    """Cache authenticated user with TTL."""
    expiry = time.time() + _CACHE_TTL_SECONDS
    _user_cache[access_token] = (user, expiry)

    # Simple cleanup: remove expired entries if cache gets large
    if len(_user_cache) > 1000:
        current_time = time.time()
        expired_keys = [k for k, (_, exp) in _user_cache.items() if current_time >= exp]
        for k in expired_keys:
            del _user_cache[k]


class UserAuthentication:
    """Authentication service for users
    This class is used to authenticate users and return the current User object.
    It also creates a new user if one doesn't exist.
    """

    def __init__(self):
        self.auth0_service = Auth0Service()

    async def verify(
        self,
        session: DbSessionDep,
        token: HTTPAuthorizationCredentials,
    ) -> AuthenticatedUser:
        """
        Verify JWT token and return the authenticated user.

        Uses caching to avoid repeated DB lookups. Cache hits return immediately
        without using the session. Cache misses use the provided session.
        """
        access_token = token.credentials

        # Check cache first - no DB needed for cache hits
        cached_user = _get_cached_user(access_token)
        if cached_user:
            logger.debug(f"User {cached_user.username} found in cache")
            return cached_user

        # Cache miss - verify token and lookup user in DB
        user_token = await self.auth0_service.verify(access_token)
        username = user_token.sub
        if not username:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Token subject (sub) is required",
            )

        user_service = UserService(session)
        user = await user_service.get_by_username(username)

        if not user:
            logger.info("User not found, creating new user")
            user = await self._create_new_user(session, user_service, username, token)

        # Ensure user is in default organization
        await self._ensure_user_in_organization(session, user_service, user)

        # Create AuthenticatedUser
        authenticated_user = AuthenticatedUser(
            id=user.id,
            username=user.username,
            email=user.email,
            name=user.name,
            theme=user.theme,
            language=user.language,
            timezone=user.timezone,
            picture=user.picture,
            access_token=access_token,
        )

        # Cache the user
        _cache_user(access_token, authenticated_user)

        return authenticated_user

    async def _create_new_user(
        self,
        session,
        user_service: UserService,
        username: str,
        token: HTTPAuthorizationCredentials,
    ) -> User:
        """Create a new user from Auth0 info."""
        user_info = await self.auth0_service.get_user_info(token.credentials)
        email = user_info.email
        if not email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email is required in token to create new user",
            )

        logger.debug(f"Checking if user already exists with email: {email}")
        existing_user_by_email = await user_service.find_by(User, email=email)
        if existing_user_by_email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User with email already exists",
            )

        # Extract name from token if available
        name = user_info.name or user_info.given_name + " " + user_info.family_name
        if not name.strip():
            name = email.split("@")[0]

        new_user = User(
            email=email,
            name=name,
            username=username,
            picture=user_info.picture,
            theme="system",
            language="en",
            timezone="UTC",
        )

        try:
            return await user_service.add(new_user)
        except Exception as add_error:
            if (
                "duplicate key" in str(add_error).lower()
                or "unique constraint" in str(add_error).lower()
            ):
                existing_user = await user_service.get_by_username(username)
                if existing_user:
                    return existing_user
            raise add_error

    async def _ensure_user_in_organization(
        self,
        session,
        user_service: UserService,
        user: User,
    ) -> None:
        """Ensure user is in the default organization."""
        default_org_name = config.foundation_organization
        logger.debug(f"Ensuring user {user.id} is in organisation {default_org_name}")

        organization_service = OrganizationService(session)
        organization = await organization_service.get_by_name(
            Organization,
            default_org_name,
        )

        if not organization:
            new_org = Organization(name=default_org_name)
            organization = await organization_service.create(new_org)

        is_user_in_organization = await user_service.is_user_in_organization(
            user.id, organization.id
        )
        if not is_user_in_organization:
            await user_service.add_user_to_organization(
                user.id, organization.id, OrganizationRole.MEMBER
            )


# Global instance for easy access
auth = UserAuthentication()


async def get_current_user(
    session: DbSessionDep,
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> AuthenticatedUser:
    """
    FastAPI dependency that provides the current authenticated user.

    Uses caching - most requests hit cache and return immediately without
    touching the database. Only cache misses use the session.

    Usage:
        @router.get("/protected")
        async def protected_endpoint(
            user: AuthenticatedUser = Depends(get_current_user)
        ):
            return {"message": f"Hello {user.name}!"}
    """
    return await auth.verify(session, credentials)


def public_endpoint():
    """
    Decorator to mark an endpoint as public (no authentication required).
    Use this when you need to bypass the global authentication for specific endpoints.
    """

    def decorator(func):
        func._is_public = True
        return func

    return decorator


# Type alias for authenticated user dependency
CurrentUser = Depends(get_current_user)
