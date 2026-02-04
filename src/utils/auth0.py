from typing import List, Optional

import httpx
import jwt
from fastapi import HTTPException, status
from pydantic import BaseModel

from ..config import config


class UserToken(BaseModel):
    """User token for authentication"""

    sub: str
    aud: List[str]
    iss: str
    scope: Optional[str] = None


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


class Auth0Service:
    """Does all the token verification using Auth0"""

    def __init__(self):
        self.config = config
        jwks_url = f"https://{self.config.auth0_domain}/.well-known/jwks.json"
        self.jwks_client = jwt.PyJWKClient(jwks_url)

    async def verify(self, token: str) -> UserToken:
        try:
            signing_key = self.jwks_client.get_signing_key_from_jwt(token).key
        except jwt.exceptions.PyJWKClientError as error:
            raise UnauthorizedException(str(error))
        except jwt.exceptions.DecodeError as error:
            raise UnauthorizedException(str(error))
        try:
            payload = jwt.decode(
                token,
                signing_key,
                algorithms=self.config.auth0_algorithms,
                audience=self.config.auth0_audience,
                issuer=self.config.auth0_issuer,
            )
        except jwt.exceptions.InvalidTokenError as error:
            raise UnauthorizedException(str(error))

        return UserToken(
            sub=payload["sub"],
            aud=payload["aud"],
            iss=payload["iss"],
            scope=payload.get("scope"),
        )

    async def get_user_info(self, token: str) -> UserInfo:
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
