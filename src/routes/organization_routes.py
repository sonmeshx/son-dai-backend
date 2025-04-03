from fastapi import APIRouter, HTTPException, Depends
from typing import List, Dict, Any
from services.postgres_service import postgres_service
from auth import get_current_user
from uuid import UUID
import logging

logger = logging.getLogger(__name__)

router = APIRouter()

async def get_user_organization_ids(user: dict) -> List[str]:
    """Get all organization IDs (accounts) for the current user"""
    try:
        user_id = user.get("sub")
        if not user_id:
            logger.warning("No user_id (sub) found in token")
            return []
            
        # Try to get all organization IDs (account IDs) from user identifier
        user_uuid = UUID(user_id)
        organizations = await postgres_service.get_organizations_for_user(user_uuid)
        if organizations:
            return [org["id"] for org in organizations]
        else:
            logger.warning(f"No organizations found for user {user_id}")
            return []
    except (ValueError, TypeError) as e:
        logger.warning(f"Error retrieving organization IDs: {e}")
        return []
    except Exception as e:
        logger.error(f"Unexpected error getting organization IDs: {e}")
        return []

@router.get("/user-info", response_model=Dict[str, Any])
async def get_user_info(user: dict = Depends(get_current_user)):
    """
    Get information about the current user including user ID and organizations
    
    Returns a dictionary containing:
    - user_id: The ID of the current user
    - organizations: List of organizations the user belongs to with full details
    """
    try:
        user_id = user.get("sub")
        if not user_id:
            raise HTTPException(status_code=400, detail="Invalid user token - missing subject identifier")
        
        # Get all organizations (accounts) for the user with details
        organizations = []
        try:
            user_uuid = UUID(user_id)
            organizations = await postgres_service.get_organizations_for_user(user_uuid)
            logger.info(f"Found {len(organizations)} organizations for user {user_id}")
        except Exception as e:
            logger.error(f"Error retrieving organizations for user {user_id}: {e}")
        
        # Return user info with organizations
        return {
            "user_id": user_id,
            "organizations": organizations
        }
    except Exception as e:
        logger.error(f"Error retrieving user info: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}") 