import logging
import asyncpg
import asyncio
import traceback
from typing import Dict, Any, Optional, List
from config import config

logger = logging.getLogger(__name__)

class PostgresService:
    """Service for interacting with PostgreSQL database"""
    
    _pool = None
    _initialization_lock = asyncio.Lock()
    _last_init_attempt = 0
    _init_retry_delay = 5  # seconds
    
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
        """Initialize the PostgreSQL connection pool with retry logic"""
        async with cls._initialization_lock:
            current_time = asyncio.get_event_loop().time()
            
            # If we recently tried to initialize, wait before retrying
            if cls._last_init_attempt > 0 and current_time - cls._last_init_attempt < cls._init_retry_delay:
                logger.warning("Skipping pool initialization - too soon after last attempt")
                return
                
            cls._last_init_attempt = current_time
            
            if cls._pool is not None:
                try:
                    # Test the pool
                    async with cls._pool.acquire() as conn:
                        await conn.execute('SELECT 1')
                    logger.info("Existing PostgreSQL connection pool is valid")
                    return
                except Exception as e:
                    logger.warning(f"Existing pool is invalid, will recreate: {e}")
                    await cls._pool.close()
                    cls._pool = None
            
            logger.info("Initializing PostgreSQL connection pool")
            try:
                # Use existing config, no modifications
                cls._pool = await asyncpg.create_pool(
                    dsn=config.postgres_dsn,
                    min_size=config.postgres_pool_min_size,
                    max_size=config.postgres_pool_max_size,
                    command_timeout=60,  # Add command timeout
                    server_settings={
                        'application_name': 'foundation-micro',
                        'tcp_keepalives_idle': '600',
                        'tcp_keepalives_interval': '30',
                        'tcp_keepalives_count': '3'
                    }
                )
                
                # Test the pool
                async with cls._pool.acquire() as conn:
                    await conn.execute('SELECT 1')
                    
                logger.info(f"PostgreSQL connection pool initialized successfully with min_size={config.postgres_pool_min_size}, max_size={config.postgres_pool_max_size}")
            except Exception as e:
                logger.error(f"Failed to initialize PostgreSQL connection pool: {e}")
                logger.error(f"PostgreSQL pool initialization traceback: {traceback.format_exc()}")
                cls._pool = None
                raise

    @classmethod
    async def close(cls):
        """Close the PostgreSQL connection pool"""
        if cls._pool:
            logger.info("Closing PostgreSQL connection pool")
            try:
                await cls._pool.close()
                cls._pool = None
                logger.info("PostgreSQL connection pool closed")
            except Exception as e:
                logger.error(f"Error closing PostgreSQL connection pool: {e}")
                logger.error(f"PostgreSQL pool close traceback: {traceback.format_exc()}")

    @classmethod
    async def get_pool_status(cls):
        """Get connection pool status for monitoring"""
        if cls._pool is None:
            return {"status": "not_initialized"}
        
        return {
            "status": "active",
            "size": cls._pool.get_size(),
            "min_size": cls._pool.get_min_size(),
            "max_size": cls._pool.get_max_size(),
            "idle_size": cls._pool.get_idle_size()
        }

    async def get_organizations_for_user(self, user_identifier: str) -> List[Dict[str, Any]]:
        """
        Get all organizations (accounts) with details for a user based on their string identifier
        
        Args:
            user_identifier: String identifier from the JWT token (e.g., 'google-oauth2|100924844543664469994')
            
        Returns:
            List of organization objects with id, name and other details
        """
        logger.info(f"🔄 Getting organizations for user {user_identifier}...")
        
        if self._pool is None:
            logger.info("🔄 Initializing pool...")
            await self.init_pool()
            
        try:
            # Query to find all organizations with details for a user based on their string identifier
            query = """
            SELECT 
                o.identifier as id,
                o.display_name as name,
                o.created_at as created_at
            FROM public.user_organization uo
            JOIN public."user" u ON uo.user_id = u.id
            JOIN public.organization o ON uo.organization_id = o.id
            WHERE u.identifier = $1
            ORDER BY o.display_name
            """
            
            logger.info("🔄 Acquiring connection from pool...")
            logger.info(f"🔍 Pool status before query: size={self._pool.get_size()}, idle={self._pool.get_idle_size()}")
            
            # Add timeout to prevent hanging
            async def execute_query():
                async with self._pool.acquire() as conn:
                    logger.info("✅ Connection acquired, executing query...")
                    rows = await conn.fetch(query, user_identifier)
                    logger.info(f"✅ Query executed, got {len(rows)} rows")
                    return rows
            
            # Execute with 30 second timeout
            rows = await asyncio.wait_for(execute_query(), timeout=30.0)
            
            organizations = []
            for row in rows:
                org_data = {
                    "id": str(row['id']),
                    "name": row['name'],
                    "created_at": row['created_at'].isoformat() if row['created_at'] else None
                }
                organizations.append(org_data)
                logger.info(f"✅ Found organization membership: {org_data['name']} (ID: {org_data['id']})")
            
            logger.info(f"✅ Found {len(organizations)} organizations for user identifier {user_identifier}")
            if len(organizations) == 0:
                logger.warning(f"⚠️ No organizations found for user {user_identifier} - user may not have any organization memberships")
                # Let's also check if the user exists at all
                user_check_query = "SELECT identifier, first_name, last_name FROM public.\"user\" WHERE identifier = $1"
                try:
                    async with self._pool.acquire() as conn:
                        user_rows = await conn.fetch(user_check_query, user_identifier)
                        if user_rows:
                            logger.info(f"✅ User exists: {user_rows[0]['first_name']} {user_rows[0]['last_name']}")
                        else:
                            logger.warning(f"⚠️ User {user_identifier} does not exist in the database")
                except Exception as e:
                    logger.error(f"❌ Error checking user existence: {e}")
            
            return organizations
                
        except asyncio.TimeoutError:
            logger.error(f"❌ Timeout getting organizations for user {user_identifier} after 30 seconds")
            logger.error(f"🔍 Pool status during timeout: size={self._pool.get_size() if self._pool else 'None'}, idle={self._pool.get_idle_size() if self._pool else 'None'}")
            return []
        except asyncpg.PostgresError as e:
            logger.error(f"❌ PostgreSQL error getting organizations for user {user_identifier}: {e}")
            logger.error(f"❌ PostgreSQL error details: sqlstate={getattr(e, 'sqlstate', 'N/A')}, severity={getattr(e, 'severity', 'N/A')}")
            logger.error(f"❌ PostgreSQL error traceback: {traceback.format_exc()}")
            return []
        except Exception as e:
            logger.error(f"❌ Unexpected error getting organizations for user identifier {user_identifier}: {e}")
            logger.error(f"❌ Error type: {type(e).__name__}")
            logger.error(f"❌ Full traceback: {traceback.format_exc()}")
            return []
            
    async def get_user_details(self, user_identifier: str) -> Dict[str, Any]:
        """
        Get user details including first_name, last_name, username, email
        
        Args:
            user_identifier: String identifier from the JWT token (e.g., 'google-oauth2|100924844543664469994')
            
        Returns:
            Dictionary with user details or empty dict if user not found
        """
        logger.info(f"🔄 Getting user details for {user_identifier}...")
        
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
            
            logger.info(f"🔍 Pool status before user details query: size={self._pool.get_size()}, idle={self._pool.get_idle_size()}")
            
            # Add timeout to prevent hanging
            async def execute_query():
                async with self._pool.acquire() as conn:
                    logger.info("✅ Connection acquired for user details, executing query...")
                    row = await conn.fetchrow(query, user_identifier)
                    logger.info("✅ User details query executed")
                    return row
            
            # Execute with 30 second timeout
            row = await asyncio.wait_for(execute_query(), timeout=30.0)
            
            if row:
                user_details = {
                    "first_name": row['first_name'],
                    "last_name": row['last_name'],
                    "username": row['username'],
                    "email": row['email']
                }
                logger.info(f"✅ Found user details for identifier {user_identifier}")
                return user_details
            else:
                logger.warning(f"⚠️ No user found with identifier {user_identifier}")
                return {}
                
        except asyncio.TimeoutError:
            logger.error(f"❌ Timeout getting user details for {user_identifier} after 30 seconds")
            logger.error(f"🔍 Pool status during timeout: size={self._pool.get_size() if self._pool else 'None'}, idle={self._pool.get_idle_size() if self._pool else 'None'}")
            return {}
        except asyncpg.PostgresError as e:
            logger.error(f"❌ PostgreSQL error getting user details for {user_identifier}: {e}")
            logger.error(f"❌ PostgreSQL error details: sqlstate={getattr(e, 'sqlstate', 'N/A')}, severity={getattr(e, 'severity', 'N/A')}")
            logger.error(f"❌ PostgreSQL error traceback: {traceback.format_exc()}")
            return {}
        except Exception as e:
            logger.error(f"❌ Unexpected error getting user details for identifier {user_identifier}: {e}")
            logger.error(f"❌ Error type: {type(e).__name__}")
            logger.error(f"❌ Full traceback: {traceback.format_exc()}")
            return {}

# Create a singleton instance
postgres_service = PostgresService() 