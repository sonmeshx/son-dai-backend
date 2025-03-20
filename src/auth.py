from fastapi import Depends, Request, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from config import config
from tokens import TokenIntrospector, AuthorizationRequiredError, InvalidAuthorizationError, InsufficientPermissionsError
from functools import wraps

# Set up the HTTP Bearer scheme for token authentication
security = HTTPBearer()

# Create a token introspector instance
token_introspector = TokenIntrospector(config.secret_key)

async def get_current_user(request: Request, credentials: HTTPAuthorizationCredentials = Depends(security)) -> dict:
    """Dependency for getting the current authenticated user from JWT token."""
    if not credentials:
        raise AuthorizationRequiredError("No authentication token provided")
    
    token = credentials.credentials
    
    # Introspect the token
    user_data = await token_introspector.introspect_token(token)
    
    # Store user data in request state for use in route handlers
    request.state.user = user_data
    
    return user_data

def require_scopes(required_scopes: list[str]):
    """Dependency for checking if a user has the required scopes."""
    async def check_scopes(user: dict = Depends(get_current_user)):
        # Get user scopes from token
        user_scopes = user.get("scopes", [])
        
        # Check if the user has any of the required scopes
        if not any(scope in user_scopes for scope in required_scopes):
            raise InsufficientPermissionsError(
                f"Required scopes: {', '.join(required_scopes)}"
            )
        
        return user
    
    return check_scopes 