from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer, SecurityScopes
from sqlalchemy.ext.asyncio import AsyncSession

from db.database import DbSessionDep
from libs.auth0 import Auth0Service
from models.sql_models import User, UserRepository


class UserAuthentication:
    """Authentication service for users
    This class is used to authenticate users and return the current User object.
    It also creates a new user if one doesn't exist.
    """

    def __init__(self):
        self.auth0_service = Auth0Service()

    async def auth(
        self,
        security_scopes: SecurityScopes,
        session: AsyncSession = DbSessionDep,
        token: Optional[HTTPAuthorizationCredentials] = Depends(HTTPBearer()),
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
        # TOOD: user permissions goes here

        user_repo = UserRepository(session)
        user = await user_repo.get_by_username(username)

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


UserAuthDep = Depends(UserAuthentication().auth)
