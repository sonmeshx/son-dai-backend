from fastapi import APIRouter, Depends, HTTPException, status, Request, Response
from fastapi.responses import RedirectResponse, JSONResponse
from pydantic import BaseModel
from typing import Dict, Any, Optional
import secrets
import logging
import traceback
from config import config
from services.auth0_service import auth0_service
from services.postgres_service import postgres_service
from uuid import UUID
from auth import get_current_user

router = APIRouter(prefix="/auth", tags=["Authentication"])
logger = logging.getLogger(__name__)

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
        logger.error(f"❌ AuthRoutes: Error getting user organizations: {e}")
        logger.error(f"❌ AuthRoutes: Error type: {type(e).__name__}")
        logger.error(f"❌ AuthRoutes: Full traceback: {traceback.format_exc()}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get user organizations: {str(e)}"
        ) 