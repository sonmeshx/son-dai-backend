import logging
from typing import Optional, Dict
from cachetools import TTLCache
import httpx
from config import config
from datetime import timedelta
from uuid import UUID
from services.postgres_service import postgres_service

logger = logging.getLogger(__name__)

class UserMappingService:
    """Service for mapping Auth0 users to PostgreSQL users"""
    
    def __init__(self):
        # Cache Auth0 ID -> PostgreSQL UUID mappings
        # Cache for 1 hour, max 1000 entries
        self.user_mapping_cache = TTLCache(maxsize=1000, ttl=3600)
        
    async def get_auth0_user_info(self, access_token: str) -> Optional[Dict]:
        """
        Get user info from Auth0's userinfo endpoint
        
        Args:
            access_token: Auth0 access token
            
        Returns:
            User info dictionary containing email, or None if failed
        """
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"https://{config.auth0_domain}/userinfo",
                    headers={"Authorization": f"Bearer {access_token}"}
                )
                
                if response.status_code != 200:
                    logger.error(f"Failed to get user info from Auth0: {response.text}")
                    return None
                    
                return response.json()
        except Exception as e:
            logger.error(f"Error getting Auth0 user info: {e}")
            return None
            
    async def get_pg_user_by_email(self, email: str) -> Optional[str]:
        """
        Get PostgreSQL user UUID by email using the postgres service
        
        Args:
            email: User's email address
            
        Returns:
            User UUID if found, None otherwise
        """
        try:
            # Use the existing query from postgres_service but modified to return identifier
            query = """
            SELECT identifier
            FROM public."user"
            WHERE email = $1
            """
            
            async with postgres_service._pool.acquire() as conn:
                row = await conn.fetchrow(query, email)
                if row:
                    return str(row['identifier'])
                return None
        except Exception as e:
            logger.error(f"Error getting PostgreSQL user by email: {e}")
            return None
            
    async def get_pg_user_id(self, auth0_id: str, access_token: str) -> Optional[str]:
        """
        Get PostgreSQL user UUID for an Auth0 user
        
        Args:
            auth0_id: Auth0 user ID
            access_token: Auth0 access token (needed to get user info if not cached)
            
        Returns:
            PostgreSQL user UUID if found, None otherwise
        """
        # Check cache first
        if auth0_id in self.user_mapping_cache:
            return self.user_mapping_cache[auth0_id]
            
        # Get user info from Auth0
        user_info = await self.get_auth0_user_info(access_token)
        if not user_info or "email" not in user_info:
            logger.error("Could not get email from Auth0 user info")
            return None
            
        # Find matching PostgreSQL user
        pg_user_id = await self.get_pg_user_by_email(user_info["email"])
        if not pg_user_id:
            logger.warning(f"No PostgreSQL user found for email: {user_info['email']}")
            return None
            
        # Cache the mapping
        self.user_mapping_cache[auth0_id] = pg_user_id
        
        return pg_user_id
        
    def invalidate_cache(self, auth0_id: Optional[str] = None):
        """
        Invalidate the user mapping cache
        
        Args:
            auth0_id: Specific Auth0 ID to invalidate, or None to clear entire cache
        """
        if auth0_id:
            self.user_mapping_cache.pop(auth0_id, None)
        else:
            self.user_mapping_cache.clear()

# Create singleton instance
user_mapping_service = UserMappingService() 