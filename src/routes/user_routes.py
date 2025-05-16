from fastapi import APIRouter, HTTPException, Depends
from typing import List, Dict, Any
from services.postgres_service import postgres_service
from services.user_service import user_service
from auth import get_current_user
from uuid import UUID
import logging

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/user-info", response_model=Dict[str, Any])
async def get_user_info(user: dict = Depends(get_current_user)):
    """
    Get information about the current user including user ID, personal details, and organizations
    
    Returns a dictionary containing:
    - user_id: The ID of the current user
    - first_name: User's first name
    - last_name: User's last name
    - username: User's username
    - email: User's email address
    - organizations: List of organizations the user belongs to with id and display_name
    """
    try:
        # Get comprehensive user info including organizations using the user service
        user_info = await user_service.get_user_details_with_organizations(user, user.get("access_token"))
        
        if not user_info:
            raise HTTPException(status_code=500, detail="Failed to retrieve user information")
            
        return user_info
    except Exception as e:
        logger.error(f"Error retrieving user info: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}") 