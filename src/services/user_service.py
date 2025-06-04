import logging
import asyncio
import traceback
from typing import List, Dict, Any
from uuid import UUID
from services.postgres_service import postgres_service
from services.user_mapping_service import user_mapping_service

logger = logging.getLogger(__name__)

class UserService:
    """Service for user-related operations"""
    
    async def get_user_organization_ids(self, user: dict, access_token: str = None) -> List[str]:
        """
        Get all organization IDs (accounts) for the current user
        
        Args:
            user: User object from the JWT token
            access_token: Auth0 access token (optional)
            
        Returns:
            List of organization IDs the user belongs to
        """
        logger.info("🔄 Starting get_user_organization_ids...")
        try:
            user_id = user.get("sub")
            if not user_id:
                logger.warning("No user_id (sub) found in token")
                return []
            
            logger.info(f"👤 User ID from token: {user_id}")
            
            # If we have an access token, try to get the PostgreSQL user ID from Auth0 mapping
            if access_token:
                logger.info("🔄 Getting PostgreSQL user ID from Auth0 mapping...")
                try:
                    # Add timeout to user mapping service call
                    pg_user_id = await asyncio.wait_for(
                        user_mapping_service.get_pg_user_id(user_id, access_token),
                        timeout=3.0
                    )
                    if pg_user_id:
                        logger.info(f"✅ Got PostgreSQL user ID: {pg_user_id}")
                        user_id = pg_user_id
                    else:
                        logger.info("ℹ️ No PostgreSQL user ID mapping found")
                except asyncio.TimeoutError:
                    logger.error("❌ Timeout getting PostgreSQL user ID mapping after 3 seconds")
                    logger.error(f"❌ User mapping timeout traceback: {traceback.format_exc()}")
                    # Continue with original user_id
                except Exception as e:
                    logger.error(f"❌ Error getting PostgreSQL user ID: {e}")
                    logger.error(f"❌ Error type: {type(e).__name__}")
                    logger.error(f"❌ User mapping error traceback: {traceback.format_exc()}")
                    # Continue with original user_id
            else:
                logger.info("ℹ️ No access token provided, using original user ID")
                
            # Get all organization IDs (account IDs) from user identifier
            logger.info(f"🔄 Converting user ID to UUID: {user_id}")
            try:
                user_uuid = UUID(user_id)
                logger.info(f"✅ User UUID: {user_uuid}")
            except Exception as e:
                logger.error(f"❌ Error converting user ID to UUID: {e}")
                logger.error(f"❌ UUID conversion error type: {type(e).__name__}")
                logger.error(f"❌ UUID conversion traceback: {traceback.format_exc()}")
                # Return empty list instead of raising
                return []
            
            logger.info("🔄 Getting organizations for user from PostgreSQL...")
            try:
                # Add timeout to PostgreSQL query
                organizations = await asyncio.wait_for(
                    postgres_service.get_organizations_for_user(user_uuid),
                    timeout=30.0  # Increased timeout to 30 seconds
                )
                logger.info(f"✅ Got organizations: {organizations}")
            except asyncio.TimeoutError:
                logger.error("❌ Timeout getting organizations from PostgreSQL after 30 seconds")
                logger.error(f"❌ PostgreSQL organizations timeout traceback: {traceback.format_exc()}")
                # Return empty list as fallback
                return []
            except Exception as e:
                logger.error(f"❌ Error getting organizations from PostgreSQL: {e}")
                logger.error(f"❌ PostgreSQL organizations error type: {type(e).__name__}")
                logger.error(f"❌ PostgreSQL organizations error traceback: {traceback.format_exc()}")
                # Return empty list as fallback
                return []
            
            if organizations:
                org_ids = [org["id"] for org in organizations]
                logger.info(f"✅ Returning organization IDs: {org_ids}")
                return org_ids
            else:
                logger.warning(f"No organizations found for user {user_id}")
                return []
        except (ValueError, TypeError) as e:
            logger.warning(f"Error retrieving organization IDs: {e}")
            logger.warning(f"ValueError/TypeError traceback: {traceback.format_exc()}")
            return []
        except Exception as e:
            logger.error(f"Unexpected error getting organization IDs: {e}")
            logger.error(f"Unexpected error type: {type(e).__name__}")
            logger.error(f"Unexpected error traceback: {traceback.format_exc()}")
            return []
    
    async def get_user_details_with_organizations(self, user: dict, access_token: str = None) -> Dict[str, Any]:
        """
        Get comprehensive user information including personal details and organizations
        
        Args:
            user: User object from the JWT token
            access_token: Auth0 access token (optional)
            
        Returns:
            Dictionary with user details and organizations
        """
        try:
            user_id = user.get("sub")
            if not user_id:
                logger.warning("No user_id (sub) found in token")
                return {"user_id": None, "organizations": []}
            
            # If we have an access token, try to get the PostgreSQL user ID from Auth0 mapping
            if access_token:
                try:
                    pg_user_id = await user_mapping_service.get_pg_user_id(user_id, access_token)
                    if pg_user_id:
                        user_id = pg_user_id
                except Exception as e:
                    logger.error(f"❌ Error getting PostgreSQL user ID in get_user_details_with_organizations: {e}")
                    logger.error(f"❌ Error type: {type(e).__name__}")
                    logger.error(f"❌ User mapping error traceback: {traceback.format_exc()}")
                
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
                logger.error(f"Error type: {type(e).__name__}")
                logger.error(f"User data retrieval error traceback: {traceback.format_exc()}")
                # Still return the user_id even if other data retrieval fails
                user_info["organizations"] = []
            
            return user_info
        except Exception as e:
            logger.error(f"Unexpected error getting user info: {e}")
            logger.error(f"Unexpected error type: {type(e).__name__}")
            logger.error(f"Unexpected error traceback: {traceback.format_exc()}")
            return {"user_id": None, "organizations": []}

# Create a singleton instance
user_service = UserService() 