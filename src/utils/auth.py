from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from db.database import DbSessionDep
from models.sql_organisations import Organization
from models.sql_users import User
from models.sql_users_organizations import OrganizationRole
from services.service_organisation import OrganizationService
from services.service_user import UserService

from .auth0 import Auth0Service

# Security scheme for JWT tokens
security = HTTPBearer()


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
    ) -> User:
        """
        Dependency that verifies the JWT token and returns the current User object.
        Automatically creates a new user if one doesn't exist.

        This dependency can be used in any endpoint that requires authentication
        and needs access to the current user's information.
        """
        user_token = await self.auth0_service.verify(token.credentials)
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
        if user:
            return user
        else:
            # Get user info from Auth0
            user_info = await self.auth0_service.get_user_info(token.credentials)
            email = user_info.email
            if not email:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Email is required in token to create new user",
                )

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
                created_user = await user_service.add(new_user)

                # TODO this is temporary
                # Add user to organisation veloria by default
                print(
                    f"Adding user {created_user.id} to organisation veloria by default"
                )
                organization_service = OrganizationService(session)
                organization = await organization_service.get_by_name(
                    Organization, "veloria"
                )

                if not organization:
                    org_service = OrganizationService(session)
                    new_org = Organization(name="veloria")
                    organization = await org_service.create(new_org)
                await user_service.add_user_to_organization(
                    created_user.id, organization.id, OrganizationRole.MEMBER
                )

                return created_user
            except Exception as add_error:
                # Check if the error is due to a constraint violation
                if (
                    "duplicate key" in str(add_error).lower()
                    or "unique constraint" in str(add_error).lower()
                ):
                    # User might have been created by another request, try to fetch it
                    existing_user = await user_service.get_by_username(username)
                    if existing_user:
                        return existing_user
                raise add_error


# Global instance for easy access
auth = UserAuthentication()


async def get_current_user(
    session: DbSessionDep,
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> User:
    """
    FastAPI dependency that provides the current authenticated user.

    This function can be used as a dependency in any endpoint that requires authentication.
    It automatically verifies the JWT token and returns the current User object.

    Usage:
        @router.get("/protected")
        async def protected_endpoint(user: User = Depends(get_current_user)):
            return {"message": f"Hello {user.name}!"}

    Returns:
        User: The current authenticated user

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
