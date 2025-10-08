import logging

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
        Dependency that verifies the JWT token and returns the current
        AuthenticatedUser object.
        Automatically creates a new user if one doesn't exist.

        This dependency can be used in any endpoint that requires authentication
        and needs access to the current user's information.
        """
        user_token = await self.auth0_service.verify(token.credentials)
        access_token = token.credentials
        # Extract user ID from token
        username = user_token.sub
        if not username:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Token subject (sub) is required",
            )

        # TODO: check token validity and cache it
        # TODO: user permissions goes here
        # TODO: dep injection
        user_service = UserService(session)
        user = await user_service.get_by_username(username)
        if not user:
            logger.info("User not found, creating new user")
            # Get user info from Auth0
            user_info = await self.auth0_service.get_user_info(token.credentials)
            email = user_info.email
            if not email:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Email is required in token to create new user",
                )

            logger.debug(f"Checking if user already exists with email: {email}")
            # Check if user already exists with this email
            existing_user_by_email = await user_service.find_by(User, email=email)
            if existing_user_by_email:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="User with email already exists",
                )

            # Extract name from token if available
            name = user_info.name or user_info.given_name + " " + user_info.family_name
            if not name.strip():
                name = email.split("@")[0]  # Use email prefix as fallback

            # Create new user using repository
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
                # Add the user to the database and return it
                user = await user_service.add(new_user)
            except Exception as add_error:
                # Check if the error is due to a constraint violation
                if (
                    "duplicate key" in str(add_error).lower()
                    or "unique constraint" in str(add_error).lower()
                ):
                    # User might have been created by another request
                    existing_user = await user_service.get_by_username(username)
                    if existing_user:
                        user = existing_user
                    else:
                        raise add_error
                else:
                    raise add_error

        # TODO this is temporary
        # Add user to default organisation
        default_org_name = config.foundation_organization
        logger.debug(f"Adding user {user.id} to organisation {default_org_name} by default")
        organization_service = OrganizationService(session)
        organization = await organization_service.get_by_name(
            Organization,
            default_org_name,
        )

        if not organization:
            org_service = OrganizationService(session)
            new_org = Organization(name=default_org_name)
            organization = await org_service.create(new_org)
        is_user_in_organization = await user_service.is_user_in_organization(
            user.id, organization.id
        )
        if not is_user_in_organization:
            await user_service.add_user_to_organization(
                user.id, organization.id, OrganizationRole.MEMBER
            )

        # Create AuthenticatedUser with access token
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
        return authenticated_user


# Global instance for easy access
auth = UserAuthentication()


async def get_current_user(
    session: DbSessionDep,
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> AuthenticatedUser:
    """
    FastAPI dependency that provides the current authenticated user.

    This function can be used as a dependency in any endpoint that requires
    authentication.

    It automatically verifies the JWT token and returns the current
    AuthenticatedUser object.

    Usage:
        @router.get("/protected")
        async def protected_endpoint(
            user: AuthenticatedUser = Depends(get_current_user)
        ):
            return {"message": f"Hello {user.name}!"}

    Returns:
        AuthenticatedUser: The current authenticated user with access token

    Raises:
        HTTPException: If authentication fails or user is not found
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
