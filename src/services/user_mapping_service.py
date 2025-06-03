import logging
import asyncio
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
        logger.info("🔄 Getting Auth0 user info...")
        try:
            async def fetch_user_info():
                async with httpx.AsyncClient() as client:
                    response = await client.get(
                        f"https://{config.auth0_domain}/userinfo",
                        headers={"Authorization": f"Bearer {access_token}"},
                        timeout=5.0  # Add timeout to HTTP request
                    )
                    
                    if response.status_code != 200:
                        logger.error(f"Failed to get user info from Auth0: {response.text}")
                        return None
                        
                    return response.json()
            
            # Add overall timeout
            user_info = await asyncio.wait_for(fetch_user_info(), timeout=3.0)
            logger.info("✅ Got Auth0 user info")
            return user_info
            
        except asyncio.TimeoutError:
            logger.error("❌ Timeout getting Auth0 user info")
            return None
        except Exception as e:
            logger.error(f"❌ Error getting Auth0 user info: {e}")
            return None
            
    async def get_pg_user_by_email(self, email: str) -> Optional[str]:
        """
        Get PostgreSQL user UUID by email using the postgres service
        
        Args:
            email: User's email address
            
        Returns:
            User UUID if found, None otherwise
        """
        logger.info(f"🔄 Getting PostgreSQL user by email: {email}")
        try:
            # Use the existing query from postgres_service but modified to return identifier
            query = """
            SELECT identifier
            FROM public."user"
            WHERE email = $1
            """
            
            async def execute_query():
                pool = await postgres_service.pool
                async with pool.acquire() as conn:
                    logger.info("✅ Connection acquired for email lookup")
                    row = await conn.fetchrow(query, email)
                    if row:
                        logger.info("✅ Found user by email")
                        return str(row['identifier'])
                    logger.info("ℹ️ No user found with that email")
                    return None
            
            # Add timeout to prevent hanging
            result = await asyncio.wait_for(execute_query(), timeout=3.0)
            return result
            
        except asyncio.TimeoutError:
            logger.error(f"❌ Timeout getting PostgreSQL user by email: {email}")
            return None
        except Exception as e:
            logger.error(f"❌ Error getting PostgreSQL user by email: {e}")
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
        logger.info(f"🔄 Getting PostgreSQL user ID for Auth0 ID: {auth0_id}")
        
        # Check cache first
        if auth0_id in self.user_mapping_cache:
            logger.info("✅ Found cached user mapping")
            return self.user_mapping_cache[auth0_id]
            
        try:
            # Get user info from Auth0 with timeout
            user_info = await asyncio.wait_for(
                self.get_auth0_user_info(access_token),
                timeout=5.0
            )
            
            if not user_info or "email" not in user_info:
                logger.error("Could not get email from Auth0 user info")
                return None
                
            # Find matching PostgreSQL user with timeout
            pg_user_id = await asyncio.wait_for(
                self.get_pg_user_by_email(user_info["email"]),
                timeout=5.0
            )
            
            if not pg_user_id:
                logger.warning(f"No PostgreSQL user found for email: {user_info['email']}")
                return None
                
            # Cache the mapping
            self.user_mapping_cache[auth0_id] = pg_user_id
            logger.info("✅ Successfully mapped Auth0 user to PostgreSQL user")
            
            return pg_user_id
            
        except asyncio.TimeoutError:
            logger.error(f"❌ Timeout getting PostgreSQL user ID for Auth0 ID: {auth0_id}")
            return None
        except Exception as e:
            logger.error(f"❌ Error getting PostgreSQL user ID: {e}")
            return None
        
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