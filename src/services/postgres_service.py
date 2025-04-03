import logging
import asyncpg
from typing import Dict, Any, Optional, List
from uuid import UUID
from config import config

logger = logging.getLogger(__name__)

class PostgresService:
    """Service for interacting with PostgreSQL database"""
    
    _pool = None
    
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

    async def get_all_account_ids_for_user(self, user_identifier: UUID) -> List[int]:
        """
        Get all account IDs for a user based on their UUID identifier
        
        Args:
            user_identifier: UUID from the JWT token
            
        Returns:
            List of Account IDs (organization IDs) that the user belongs to
        """
        if self._pool is None:
            await self.init_pool()
            
        try:
            # Query to find all account IDs for a user based on their UUID identifier
            query = """
            SELECT a.identifier as account_id
            FROM public.user_account ua
            JOIN public."user" u ON ua.user_id = u.id
            JOIN public.account a ON ua.account_id = a.id
            WHERE u.identifier = $1
            ORDER BY a.id
            """
            
            async with self._pool.acquire() as conn:
                rows = await conn.fetch(query, user_identifier)
                
                account_ids = [row['account_id'] for row in rows]
                logger.info(f"Found {len(account_ids)} accounts for user identifier {user_identifier}")
                return account_ids
                    
        except Exception as e:
            logger.error(f"Error getting account IDs for user identifier {user_identifier}: {e}")
            return []

# Create a singleton instance
postgres_service = PostgresService() 