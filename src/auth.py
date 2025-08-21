from typing import List, Optional

import httpx
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer, SecurityScopes
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from config import config
from db.database import get_async_session
from models.sql_models import User, UserRepository


class UserToken(BaseModel):
    """User token for authentication"""

    sub: str
    aud: List[str]
    iss: str
    scope: str


class UserInfo(BaseModel):
    """User information from Auth0"""

    sub: str
    email: Optional[str] = None
    email_verified: Optional[bool] = None
    name: Optional[str] = None
    given_name: Optional[str] = None
    family_name: Optional[str] = None
    nickname: Optional[str] = None
    picture: Optional[str] = None
    updated_at: Optional[str] = None


class UnauthorizedException(HTTPException):
    def __init__(self, detail: str, **kwargs):
        """Returns HTTP 403"""
        super().__init__(status.HTTP_403_FORBIDDEN, detail=detail)


class UnauthenticatedException(HTTPException):
    def __init__(self):
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Requires authentication"
        )


class VerifyToken:
    """Does all the token verification using PyJWT"""

    def __init__(self):
        self.config = config

        # This gets the JWKS from a given URL and does processing so you can
        # use any of the keys available
        jwks_url = f"https://{self.config.auth0_domain}/.well-known/jwks.json"
        self.jwks_client = jwt.PyJWKClient(jwks_url)

    async def verify(
        self,
        security_scopes: SecurityScopes,
        token: Optional[HTTPAuthorizationCredentials] = Depends(HTTPBearer()),
    ) -> UserToken:
        if token is None:
            raise UnauthenticatedException

        # This gets the 'kid' from the passed token
        try:
            signing_key = self.jwks_client.get_signing_key_from_jwt(
                token.credentials
            ).key
        except jwt.exceptions.PyJWKClientError as error:
            raise UnauthorizedException(str(error))
        except jwt.exceptions.DecodeError as error:
            raise UnauthorizedException(str(error))
        try:
            payload = jwt.decode(
                token.credentials,
                signing_key,
                algorithms=self.config.auth0_algorithms,
                audience=self.config.auth0_audience,
                issuer=self.config.auth0_issuer,
            )
        except Exception as error:
            raise UnauthorizedException(str(error))

        return UserToken(
            sub=payload["sub"],
            aud=payload["aud"],
            iss=payload["iss"],
            scope=payload["scope"],
        )

    async def _get_user_auth0_info(self, token: str) -> UserInfo:
        """Fetch user information from Auth0 Management API"""
        try:
            # Use the Auth0 Management API to get user details
            url = f"https://{self.config.auth0_domain}/userinfo"
            headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            }

            async with httpx.AsyncClient() as client:
                response = await client.get(url, headers=headers)

                if response.status_code == 200:
                    user_data = response.json()
                    return UserInfo(
                        sub=user_data.get("sub"),
                        email=user_data.get("email"),
                        email_verified=user_data.get("email_verified"),
                        name=user_data.get("name"),
                        given_name=user_data.get("given_name"),
                        family_name=user_data.get("family_name"),
                        nickname=user_data.get("nickname"),
                        picture=user_data.get("picture"),
                        updated_at=user_data.get("updated_at"),
                    )
                else:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="User not found in Auth0",
                    )

        except httpx.RequestError as e:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Failed to connect to Auth0: {str(e)}",
            )
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error fetching user info: {str(e)}",
            )


async def get_current_user(
    userToken: UserToken = Depends(VerifyToken().verify),
    session: AsyncSession = Depends(get_async_session),
) -> User:
    """
    Dependency that verifies the JWT token and returns the current User object.
    Creates a new user if one doesn't exist.

    This dependency can be used in any endpoint that requires authentication
    and needs access to the current user's information.
    """
    # Extract user ID from token
    user_id = userToken.sub
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Token subject (sub) is required",
        )

    user_repo = UserRepository(session)
    user = await user_repo.get_by_username(user_id)

    if user:
        return user
    else:
        # Get user info from Auth0 to create new user
        # We need to get the raw token from the request
        # For now, we'll raise an error and suggest using the full endpoint
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found. Please use /api/v1/users/me endpoint first to create your user profile.",
        )


async def get_current_user_or_create(
    userToken: UserToken = Depends(VerifyToken().verify),
    session: AsyncSession = Depends(get_async_session),
    token: HTTPAuthorizationCredentials = Depends(HTTPBearer()),
) -> User:
    """
    Dependency that verifies the JWT token and returns the current User object.
    Automatically creates a new user if one doesn't exist.

    This dependency can be used in any endpoint that requires authentication
    and needs access to the current user's information.
    """
    # Extract user ID from token
    user_id = userToken.sub
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Token subject (sub) is required",
        )

    user_repo = UserRepository(session)
    user = await user_repo.get_by_username(user_id)

    if user:
        return user
    else:
        # Get user info from Auth0
        user_info = await VerifyToken().get_user_info(token.credentials)

        username = user_info.sub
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
        full_name = user_info.name or user_info.given_name + " " + user_info.family_name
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
