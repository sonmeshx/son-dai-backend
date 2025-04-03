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
        user_id = user.get("sub")
        if not user_id:
            raise HTTPException(status_code=400, detail="Invalid user token - missing subject identifier")
        
        # Create the response dict with user_id
        user_info = {
            "user_id": user_id
        }
        
        try:
            # Get user details from postgres
            user_uuid = UUID(user_id)
            user_details = await postgres_service.get_user_details(user_uuid)
            
            # Add user details to response
            if user_details:
                user_info.update(user_details)
            
            # Get all organizations (accounts) for the user
            full_organizations = await postgres_service.get_organizations_for_user(user_uuid)
            
            # Create simplified organization list with just id and display_name
            simplified_organizations = []
            for org in full_organizations:
                simplified_organizations.append({
                    "id": org["id"],
                    "display_name": org.get("display_name", org.get("name", "Unknown"))
                })
                
            # Add organizations to response
            user_info["organizations"] = simplified_organizations
            
            logger.info(f"Found {len(full_organizations)} organizations for user {user_id}")
        except Exception as e:
            logger.error(f"Error retrieving data for user {user_id}: {e}")
            # Still return the user_id even if other data retrieval fails
            user_info["organizations"] = []
        
        return user_info
    except Exception as e:
        logger.error(f"Error retrieving user info: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}") 