from fastapi import Depends, Request, HTTPException, status, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from config import config
from tokens import TokenIntrospector, AuthorizationRequiredError, InvalidAuthorizationError, InsufficientPermissionsError, ExpiredAuthorizationError
from functools import wraps
import logging
import os
from typing import Optional

# Set up the HTTP Bearer scheme for token authentication
security = HTTPBearer(auto_error=False)

logger = logging.getLogger(__name__)

# Initialize the token introspector with a secret key
# If config.secret_key is empty or None, generate a random one for development
if not config.secret_key:
    import secrets
    generated_secret = secrets.token_hex(32)
    logger.warning(f"No secret_key found in config. Generated random key for development: {generated_secret[:5]}...")
    token_introspector = TokenIntrospector(generated_secret)
else:
    token_introspector = TokenIntrospector(config.secret_key)

logger.info("Token introspector initialized")

async def get_current_user(request: Request, credentials: HTTPAuthorizationCredentials = Depends(security)) -> dict:
    """Dependency for getting the current authenticated user from JWT token."""
    if not credentials or not credentials.credentials:
        raise AuthorizationRequiredError("Authorization header is required")

    token = credentials.credentials
    
    try:
        decoded_token = await token_introspector.introspect_token(token)
        return decoded_token
    except ExpiredAuthorizationError:
        raise
    except Exception as e:
        logger.exception(f"Token validation failed: {e}")
        raise InvalidAuthorizationError("Invalid token")

def requires_scopes(scopes):
    """Decorator for requiring specific scopes (permissions)."""
    def check_scopes(user_token: dict = Depends(get_current_user)):
        user_scopes = user_token.get("scope", "").split()
        for scope in scopes:
            if scope not in user_scopes:
                raise InsufficientPermissionsError(
                    title="Insufficient permissions",
                    detail=f"Required scope: {scope}"
                )
        return user_token
    
    return check_scopes 

# MongoDB connection check function
async def check_mongo_connection() -> bool:
    """Check if MongoDB connection is healthy"""
    from database import mongo_client
    try:
        await mongo_client.admin.command('ping')
        return True
    except Exception as e:
        logger.error(f"MongoDB connection failed: {e}")
        return False 