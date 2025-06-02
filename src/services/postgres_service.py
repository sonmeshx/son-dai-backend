import logging
import asyncpg
from typing import Dict, Any, Optional, List
from uuid import UUID
from config import config

logger = logging.getLogger(__name__)

class PostgresService:
    """Service for interacting with PostgreSQL database"""
    
    _pool = None
    
    @property
    async def pool(self):
        """
        Property to access the connection pool with auto-initialization
        Ensures pool is initialized before access
        
        Returns:
            The PostgreSQL connection pool
        """
        if self._pool is None:
            await self.init_pool()
        return self._pool
    
    @classmethod
    async def init_pool(cls):
        """Initialize the PostgreSQL connection pool"""
        if cls._pool is None:
            logger.info("Initializing PostgreSQL connection pool")
            try:
                # Use existing config, no modifications
                cls._pool = await asyncpg.create_pool(
                    dsn=config.postgres_dsn,
                    min_size=config.postgres_pool_min_size,
                    max_size=config.postgres_pool_max_size
                )
                logger.info("PostgreSQL connection pool initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize PostgreSQL connection pool: {e}")
                raise

    @classmethod
    async def close(cls):
        """Close the PostgreSQL connection pool"""
        if cls._pool:
            logger.info("Closing PostgreSQL connection pool")
            await cls._pool.close()
            cls._pool = None
            logger.info("PostgreSQL connection pool closed")


    async def get_organizations_for_user(self, user_identifier: UUID) -> List[Dict[str, Any]]:
        """
        Get all organizations (accounts) with details for a user based on their UUID identifier
        
        Args:
            user_identifier: UUID from the JWT token
            
        Returns:
            List of organization objects with id, name and other details
        """
        if self._pool is None:
            await self.init_pool()
            
        try:
            # Query to find all organizations with details for a user based on their UUID identifier
            query = """
            SELECT 
                a.identifier as id,
                a.display_name as name,
                a.created_at as created_at
            FROM public.user_account ua
            JOIN public."user" u ON ua.user_id = u.id
            JOIN public.account a ON ua.account_id = a.id
            WHERE u.identifier = $1
            ORDER BY a.name
            """
            
            async with self._pool.acquire() as conn:
                rows = await conn.fetch(query, user_identifier)
                
                organizations = []
                for row in rows:
                    organizations.append({
                        "id": str(row['id']),
                        "name": row['name'],
                        "created_at": row['created_at'].isoformat() if row['created_at'] else None
                    })
                
                logger.info(f"Found {len(organizations)} organizations for user identifier {user_identifier}")
                return organizations
                    
        except Exception as e:
            logger.error(f"Error getting organizations for user identifier {user_identifier}: {e}")
            return []
            
    async def get_user_details(self, user_identifier: UUID) -> Dict[str, Any]:
        """
        Get user details including first_name, last_name, username, email
        
        Args:
            user_identifier: UUID from the JWT token
            
        Returns:
            Dictionary with user details or empty dict if user not found
        """
        if self._pool is None:
            await self.init_pool()
            
        try:
            query = """
            SELECT 
                u.first_name,
                u.last_name,
                u.username,
                u.email
            FROM public."user" u
            WHERE u.identifier = $1
            """
            
            async with self._pool.acquire() as conn:
                row = await conn.fetchrow(query, user_identifier)
                
                if row:
                    user_details = {
                        "first_name": row['first_name'],
                        "last_name": row['last_name'],
                        "username": row['username'],
                        "email": row['email']
                    }
                    logger.info(f"Found user details for identifier {user_identifier}")
                    return user_details
                else:
                    logger.warning(f"No user found with identifier {user_identifier}")
                    return {}
                    
        except Exception as e:
            logger.error(f"Error getting user details for identifier {user_identifier}: {e}")
            return {}

# Create a singleton instance
postgres_service = PostgresService() 