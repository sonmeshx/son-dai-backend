from fastapi import APIRouter, Depends, HTTPException, status, Request, Response
from fastapi.responses import RedirectResponse, JSONResponse
from pydantic import BaseModel
from typing import Dict, Any, Optional
import secrets
import logging
from config import config
from services.auth0_service import auth0_service
from services.postgres_service import postgres_service
from auth import get_current_user
from uuid import UUID

router = APIRouter(prefix="/auth", tags=["Authentication"])
logger = logging.getLogger(__name__)

class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    expires_in: int
    refresh_token: Optional[str] = None
    id_token: Optional[str] = None

@router.get("/login")
async def login(request: Request):
    """
    Initiate Auth0 login flow using the official SDK
    
    Returns a redirect to Auth0 login page
    """
    if not config.auth0_enabled:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": "Auth0 authentication is not enabled"}
        )
    
    client = auth0_service.get_oauth_client()
    if not client:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Failed to create Auth0 client"}
        )
    
    # Generate state for CSRF protection
    state = secrets.token_urlsafe(32)
    
    # Redirect to Auth0 login
    redirect_uri = await client.authorize_redirect(
        request,
        config.auth0_redirect_uri,
        audience=config.auth0_audience,
        state=state
    )
    
    return redirect_uri

@router.get("/callback")
async def auth0_callback(request: Request):
    """
    Handle Auth0 callback after login using the official SDK
    
    Returns tokens or redirects based on configuration
    """
    if not config.auth0_enabled:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": "Auth0 authentication is not enabled"}
        )
    
    client = auth0_service.get_oauth_client()
    if not client:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Failed to create Auth0 client"}
        )
    
    try:
        # Exchange code for token
        token = await client.authorize_access_token(request)
        if not token:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to get access token"
            )
        
        # Get user info
        user_info = await client.parse_id_token(request, token)
        
        # TODO: Create or update user in database
        # This would be implemented in a similar way to your previous approach
        
        # Return tokens for API usage
        return TokenResponse(
            access_token=token.get("access_token"),
            token_type=token.get("token_type", "Bearer"),
            expires_in=token.get("expires_in", 0),
            refresh_token=token.get("refresh_token"),
            id_token=token.get("id_token")
        )
    except Exception as e:
        logger.error(f"Error in Auth0 callback: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Authorization error: {str(e)}"
        )

@router.post("/refresh")
async def refresh_token(refresh_token: str):
    """
    Refresh an expired access token using the Auth0 SDK
    
    Args:
        refresh_token: The refresh token
        
    Returns:
        New tokens
    """
    if not config.auth0_enabled:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": "Auth0 authentication is not enabled"}
        )
    
    # Refresh the token
    tokens = await auth0_service.refresh_token(refresh_token)
    if not tokens or "access_token" not in tokens:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to refresh token"
        )
    
    return TokenResponse(
        access_token=tokens.get("access_token"),
        token_type=tokens.get("token_type", "Bearer"),
        expires_in=tokens.get("expires_in", 0),
        refresh_token=tokens.get("refresh_token", refresh_token)
    )

@router.get("/logout")
async def logout(request: Request):
    """
    Log out the user from Auth0 using the SDK
    
    Returns a redirect to the Auth0 logout endpoint
    """
    if not config.auth0_enabled:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": "Auth0 authentication is not enabled"}
        )
    
    client = auth0_service.get_oauth_client()
    if not client:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Failed to create Auth0 client"}
        )
    
    # Construct Auth0 logout URL
    return_to = config.auth0_redirect_uri.split("/callback")[0]  # Base URL without callback
    logout_url = f"https://{config.auth0_domain}/v2/logout?client_id={config.auth0_client_id}&returnTo={return_to}"
    
    return RedirectResponse(url=logout_url)

@router.get("/user-organizations")
async def get_user_organizations(request: Request, user: dict = Depends(get_current_user)):
    """
    Get organizations for the current user using the Auth0 SDK
    
    Returns:
        List of organizations the user belongs to
    """
    try:
        user_id = user.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid user token - missing subject identifier"
            )
        
        # Handle differently based on auth type (Auth0 or local)
        if config.auth0_enabled and user.get("auth0", False):
            # For Auth0 users, get organizations from Auth0
            auth0_user_id = user.get("sub")
            organizations = await auth0_service.get_user_organizations(auth0_user_id)
        else:
            # For local users, get organizations from postgres
            user_uuid = UUID(user_id)
            organizations = await postgres_service.get_organizations_for_user(user_uuid)
        
        return {"organizations": organizations}
    except Exception as e:
        logger.error(f"Error getting user organizations: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get user organizations: {str(e)}"
        ) 