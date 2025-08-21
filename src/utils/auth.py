from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from db.database import DbSessionDep
from models.sql_models import User, UserRepository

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
        print("verify")
        user_token = await self.auth0_service.verify(token.credentials)
        print(user_token)
        # Extract user ID from token
        username = user_token.sub
        if not username:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Token subject (sub) is required",
            )

        # TODO: check token validity and cache it
        # TODO: user permissions goes here
        print("get_by_username")
        user_repo = UserRepository(session)
        user = await user_repo.get_by_username(username)
        print(user)
        if user:
            return user
        else:
            print("get_user_info")
            # Get user info from Auth0
            user_info = await self.auth0_service.get_user_info(token.credentials)
            email = user_info.email
            print(email)
            if not email:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Email is required in token to create new user",
                )

            # Check if user already exists with this email
            existing_user_by_email = await user_repo.find_by(User, email=email)
            if existing_user_by_email:
                # User exists with this email, return the existing user
                return existing_user_by_email[0]

            # Extract name from token if available
            full_name = (
                user_info.name or user_info.given_name + " " + user_info.family_name
            )
            if not full_name.strip():
                full_name = email.split("@")[0]  # Use email prefix as fallback

            # Create new user using repository
            new_user = User(
                email=email,
                full_name=full_name,
                username=username,
                picture=user_info.picture,
                theme="system",
                language="en",
                timezone="UTC",
            )

            try:
                # Add the user to the database and return it
                created_user = await user_repo.add(new_user)
                return created_user
            except Exception as add_error:
                # Check if the error is due to a constraint violation
                if (
                    "duplicate key" in str(add_error).lower()
                    or "unique constraint" in str(add_error).lower()
                ):
                    # User might have been created by another request, try to fetch it
                    existing_user = await user_repo.get_by_username(username)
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
            return {"message": f"Hello {user.full_name}!"}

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
