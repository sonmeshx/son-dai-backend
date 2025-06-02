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

# Add a service API key for MCP-LLM communication
MCP_SERVICE_API_KEY = os.getenv("MCP_SERVICE_API_KEY", "")
if not MCP_SERVICE_API_KEY:
    # Generate a random key for development if none exists
    # In production, this should be set as an environment variable
    import secrets
    MCP_SERVICE_API_KEY = secrets.token_urlsafe(32)
    # Save the generated key to environment variable for persistence
    os.environ["MCP_SERVICE_API_KEY"] = MCP_SERVICE_API_KEY
    logger.warning(f"No MCP_SERVICE_API_KEY environment variable found. Generated random key for development: {MCP_SERVICE_API_KEY[:5]}...")
    logger.warning(f"IMPORTANT: Set MCP_SERVICE_API_KEY={MCP_SERVICE_API_KEY} in your environment for persistent service-to-service auth")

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

async def validate_service_api_key(x_api_key: Optional[str] = Header(None)) -> bool:
    """
    Validate the service API key for MCP service-to-service communication
    
    Args:
        x_api_key: API key header value
        
    Returns:
        True if valid
        
    Raises:
        HTTPException: If API key is missing or invalid
    """
    if not x_api_key:
        logger.error("X-API-Key header is missing in the request")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="X-API-Key header is required",
            headers={"WWW-Authenticate": "X-API-Key"},
        )
    
    logger.debug(f"Validating API key: {x_api_key[:5]}... against stored key: {MCP_SERVICE_API_KEY[:5]}...")
    
    if x_api_key != MCP_SERVICE_API_KEY:
        logger.error(f"Invalid API key: {x_api_key[:5]}... != {MCP_SERVICE_API_KEY[:5]}...")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
            headers={"WWW-Authenticate": "X-API-Key"},
        )
    
    logger.debug("API key validation successful")
    return True 