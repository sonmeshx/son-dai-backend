"""
MCP-like Context System for Text-to-SQL

This module provides a Model Context Protocol (MCP) inspired interface for exposing
data entities (dashboards, tiles, data products) to the LLM in a secure, filtered manner.
The context respects user security boundaries and organization access controls.
"""

from typing import List, Dict, Any, Optional, Union, Tuple, Set
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
import logging
from datetime import datetime
from bson import ObjectId

from models.dashboard_models import Dashboard, Tile
from postgres.product import Product
from services.user_service import user_service
from services.dashboard_service import DashboardService
from text2sql.dashboard_utils import get_dashboard_products
from async_mongo_client import engine
import asyncpg

logger = logging.getLogger(__name__)


class EntityType(Enum):
    """Types of entities available in the context"""
    DASHBOARD = "dashboard"
    TILE = "tile"
    DATA_PRODUCT = "data_product"


class PermissionLevel(Enum):
    """Permission levels for entity access"""
    READ = "read"
    WRITE = "write"
    ADMIN = "admin"


@dataclass
class SecurityContext:
    """Security context for a user session"""
    user_id: str
    organization_ids: List[str]
    access_token: Optional[str] = None
    permissions: Dict[str, PermissionLevel] = field(default_factory=dict)


@dataclass
class EntityMetadata:
    """Metadata about an entity"""
    id: str
    name: str
    entity_type: EntityType
    description: Optional[str] = None
    organization_id: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    permissions: List[PermissionLevel] = field(default_factory=list)


@dataclass
class DataProductContext:
    """Context information for a data product"""
    metadata: EntityMetadata
    product: Product
    tables: List[str] = field(default_factory=list)
    schema_info: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DashboardContext:
    """Context information for a dashboard"""
    metadata: EntityMetadata
    dashboard: Dashboard
    tile_count: int = 0
    data_products: List[DataProductContext] = field(default_factory=list)
    tiles: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class TileContext:
    """Context information for a tile"""
    metadata: EntityMetadata
    tile: Tile
    dashboard_id: Optional[str] = None
    data_product: Optional[DataProductContext] = None
    config_summary: Dict[str, Any] = field(default_factory=dict)


class EntityProvider(ABC):
    """Abstract base class for entity providers"""
    
    @abstractmethod
    async def get_entities(self, security_ctx: SecurityContext, filters: Dict[str, Any] = None) -> List[EntityMetadata]:
        """Get filtered list of entities based on security context"""
        pass
    
    @abstractmethod
    async def get_entity_details(self, entity_id: str, security_ctx: SecurityContext) -> Optional[Dict[str, Any]]:
        """Get detailed information about a specific entity"""
        pass
    
    @abstractmethod
    def get_entity_type(self) -> EntityType:
        """Get the type of entities this provider handles"""
        pass


class DashboardProvider(EntityProvider):
    """Provider for dashboard entities"""
    
    def __init__(self):
        # Cache entities by user to avoid redundant queries
        self._entity_cache = {}  # key: user_id, value: (entities, timestamp)
        self._cache_duration = 300  # 5 minutes cache
    
    def get_entity_type(self) -> EntityType:
        return EntityType.DASHBOARD
    
    def _get_cache_key(self, security_ctx: SecurityContext) -> str:
        """Generate cache key based on user and their organizations"""
        org_ids = sorted(security_ctx.organization_ids) if security_ctx.organization_ids else []
        return f"{security_ctx.user_id}:{':'.join(org_ids)}"
    
    def _is_cache_valid(self, cache_entry: tuple) -> bool:
        """Check if cache entry is still valid"""
        if not cache_entry:
            return False
        entities, timestamp = cache_entry
        from datetime import datetime
        return (datetime.now() - timestamp).seconds < self._cache_duration
    
    async def get_entities(self, security_ctx: SecurityContext, filters: Dict[str, Any] = None) -> List[EntityMetadata]:
        """Get dashboards accessible to the user with caching"""
        
        # Check cache first
        cache_key = self._get_cache_key(security_ctx)
        if cache_key in self._entity_cache and self._is_cache_valid(self._entity_cache[cache_key]):
            cached_entities, _ = self._entity_cache[cache_key]
            logger.info(f"🚀 DashboardProvider: Using cached entities ({len(cached_entities)} dashboards) for user {security_ctx.user_id}")
            return cached_entities
        
        # Cache miss - do full query
        logger.info(f"🔍 DashboardProvider: Cache miss - getting entities for user {security_ctx.user_id}")
        logger.info(f"🔍 DashboardProvider: User organizations: {security_ctx.organization_ids}")
        
        try:
            # Build more efficient query using MongoDB $in operator
            if security_ctx.organization_ids:
                # Use MongoDB $in operator for better performance with multiple organization IDs
                # Also include dashboards without organization_id (legacy/public dashboards)
                query = (Dashboard.organization_id.in_(security_ctx.organization_ids)) | (Dashboard.organization_id == None)
                logger.info("🔍 DashboardProvider: Executing optimized MongoDB query...")
            else:
                # User has no organizations - only show public dashboards
                query = (Dashboard.organization_id == None)
                logger.info("🔍 DashboardProvider: User has no organizations - querying public dashboards only...")
            
            dashboards = await engine.find(Dashboard, query)
            logger.info(f"🔍 DashboardProvider: Found {len(dashboards)} dashboards from MongoDB")
            
            entities = []
            for dashboard in dashboards:
                # Check access (this is fast since we already filtered by organization)
                has_access = (
                    dashboard.organization_id is None or  # Public dashboard
                    dashboard.organization_id in security_ctx.organization_ids
                )
                
                if has_access:
                    logger.info(f"🔍 DashboardProvider: Processing dashboard {dashboard.name} (org: {dashboard.organization_id}, public: {dashboard.organization_id is None})")
                    
                    entity = EntityMetadata(
                        id=str(dashboard.id),
                        name=dashboard.name,
                        entity_type=EntityType.DASHBOARD,
                        description=dashboard.description,
                        organization_id=dashboard.organization_id,
                        created_at=dashboard.created_at,
                        updated_at=dashboard.updated_at,
                        permissions=[PermissionLevel.READ]
                    )
                    entities.append(entity)
                    logger.info(f"🔍 DashboardProvider: Access check for {dashboard.name}: True")
            
            logger.info(f"✅ DashboardProvider: Returning {len(entities)} accessible entities")
            
            # Cache the results
            from datetime import datetime
            self._entity_cache[cache_key] = (entities, datetime.now())
            logger.info(f"💾 DashboardProvider: Cached {len(entities)} entities for user {security_ctx.user_id}")
            
            return entities
            
        except Exception as e:
            logger.error(f"❌ DashboardProvider: Error getting entities: {e}")
            return []
    
    async def get_entity_details(self, entity_id: str, security_ctx: SecurityContext) -> Optional[DashboardContext]:
        """Get detailed dashboard information"""
        try:
            dashboard = await engine.find_one(Dashboard, Dashboard.id == ObjectId(entity_id))
            if not dashboard:
                return None
            
            # Check access
            has_access = (
                dashboard.is_public or 
                dashboard.organization_id in security_ctx.organization_ids
            )
            
            if not has_access:
                return None
            
            # Get data products for this dashboard
            data_products = []
            try:
                # This would need a PostgreSQL connection - we'll handle this in the context manager
                pass
            except Exception as e:
                logger.warning(f"Could not get data products for dashboard {entity_id}: {e}")
            
            metadata = EntityMetadata(
                id=str(dashboard.id),
                name=dashboard.name,
                entity_type=EntityType.DASHBOARD,
                description=dashboard.description,
                organization_id=dashboard.organization_id,
                tags=dashboard.tags or [],
                created_at=dashboard.created_at,
                updated_at=dashboard.updated_at
            )
            
            return DashboardContext(
                metadata=metadata,
                dashboard=dashboard,
                tile_count=len(dashboard.tile_ids),
                data_products=data_products
            )
        except Exception as e:
            logger.error(f"❌ DashboardProvider: Error getting dashboard details for {entity_id}: {e}")
            logger.error(f"❌ DashboardProvider: Error type: {type(e).__name__}")
            import traceback
            logger.error(f"❌ DashboardProvider: Dashboard details traceback: {traceback.format_exc()}")
            return None


class TileProvider(EntityProvider):
    """Provider for tile entities"""
    
    def __init__(self):
        # Cache entities by user to avoid redundant queries
        self._entity_cache = {}  # key: user_id, value: (entities, timestamp)
        self._cache_duration = 300  # 5 minutes cache
    
    def get_entity_type(self) -> EntityType:
        return EntityType.TILE
    
    def _get_cache_key(self, security_ctx: SecurityContext) -> str:
        """Generate cache key based on user and their organizations"""
        org_ids = sorted(security_ctx.organization_ids) if security_ctx.organization_ids else []
        return f"{security_ctx.user_id}:{':'.join(org_ids)}"
    
    def _is_cache_valid(self, cache_entry: tuple) -> bool:
        """Check if cache entry is still valid"""
        if not cache_entry:
            return False
        entities, timestamp = cache_entry
        from datetime import datetime
        return (datetime.now() - timestamp).seconds < self._cache_duration
    
    async def get_entities(self, security_ctx: SecurityContext, filters: Dict[str, Any] = None) -> List[EntityMetadata]:
        """Get tiles accessible to the user with caching"""
        
        # Check cache first
        cache_key = self._get_cache_key(security_ctx)
        if cache_key in self._entity_cache and self._is_cache_valid(self._entity_cache[cache_key]):
            cached_entities, _ = self._entity_cache[cache_key]
            logger.info(f"🚀 TileProvider: Using cached entities ({len(cached_entities)} tiles) for user {security_ctx.user_id}")
            return cached_entities
        
        # Cache miss - do full query
        logger.info(f"🔍 TileProvider: Cache miss - getting entities for user {security_ctx.user_id}")
        logger.info(f"🔍 TileProvider: User organizations: {security_ctx.organization_ids}")
        
        try:
            # Build more efficient query using MongoDB $in operator
            if security_ctx.organization_ids:
                # Use MongoDB $in operator for better performance with multiple organization IDs
                # Also include tiles without organization_id (legacy/public tiles)
                query = (Tile.organization_id.in_(security_ctx.organization_ids)) | (Tile.organization_id == None)
                logger.info("🔍 TileProvider: Executing optimized MongoDB query...")
            else:
                # User has no organizations - only show public tiles
                query = (Tile.organization_id == None)
                logger.info("🔍 TileProvider: User has no organizations - querying public tiles only...")
            
            tiles = await engine.find(Tile, query)
            logger.info(f"🔍 TileProvider: Found {len(tiles)} tiles from MongoDB")
            
            entities = []
            for tile in tiles:
                # Check access (this is fast since we already filtered by organization)
                has_access = (
                    tile.organization_id is None or  # Public tile
                    tile.organization_id in security_ctx.organization_ids
                )
                
                if has_access:
                    logger.info(f"🔍 TileProvider: Processing tile {tile.name} (org: {tile.organization_id})")
                    
                    entity = EntityMetadata(
                        id=str(tile.id),
                        name=tile.name,
                        entity_type=EntityType.TILE,
                        description=tile.description,
                        organization_id=tile.organization_id,
                        created_at=tile.created_at,
                        updated_at=tile.updated_at,
                        permissions=[PermissionLevel.READ]
                    )
                    entities.append(entity)
                    logger.info(f"🔍 TileProvider: Access check for {tile.name}: True")
            
            logger.info(f"✅ TileProvider: Returning {len(entities)} accessible entities")
            
            # Cache the results
            from datetime import datetime
            self._entity_cache[cache_key] = (entities, datetime.now())
            logger.info(f"💾 TileProvider: Cached {len(entities)} entities for user {security_ctx.user_id}")
            
            return entities
            
        except Exception as e:
            logger.error(f"❌ TileProvider: Error getting entities: {e}")
            return []
    
    async def get_entity_details(self, entity_id: str, security_ctx: SecurityContext) -> Optional[TileContext]:
        """Get detailed tile information"""
        try:
            tile = await engine.find_one(Tile, Tile.id == ObjectId(entity_id))
            if not tile:
                return None
            
            # Check access
            has_access = (
                tile.organization_id is None or 
                tile.organization_id in security_ctx.organization_ids
            )
            
            if not has_access:
                return None
            
            # Create config summary (sanitized for LLM)
            config_summary = {}
            if tile.config:
                config_summary = {
                    "table_name": tile.config.get("table_name"),
                    "product_name": tile.config.get("product_name"),
                    "date_column": tile.config.get("date_column"),
                    "value_column": tile.config.get("value_column"),
                    "aggregation": tile.config.get("aggregation"),
                    "time_resolution": tile.config.get("time_resolution"),
                    "filters": tile.config.get("filters", {}),
                    "secondary_dimension": tile.config.get("secondary_dimension")
                }
            
            metadata = EntityMetadata(
                id=str(tile.id),
                name=tile.name,
                entity_type=EntityType.TILE,
                description=tile.description,
                organization_id=tile.organization_id,
                tags=tile.tags or [],
                created_at=tile.created_at,
                updated_at=tile.updated_at
            )
            
            return TileContext(
                metadata=metadata,
                tile=tile,
                config_summary=config_summary
            )
        except Exception as e:
            logger.error(f"❌ TileProvider: Error getting tile details for {entity_id}: {e}")
            logger.error(f"❌ TileProvider: Error type: {type(e).__name__}")
            import traceback
            logger.error(f"❌ TileProvider: Tile details traceback: {traceback.format_exc()}")
            return None


class DataProductProvider(EntityProvider):
    """Provider for data product entities"""
    
    def __init__(self):
        # Don't store a connection - use the pool instead
        pass
    
    def get_entity_type(self) -> EntityType:
        return EntityType.DATA_PRODUCT
    
    async def get_entities(self, security_ctx: SecurityContext, filters: Dict[str, Any] = None) -> List[EntityMetadata]:
        """Get data products accessible to the user"""
        try:
            # Get a fresh connection from the pool for each request
            from services.postgres_service import postgres_service
            from postgres.product import get_all_products_by_mesh_id
            
            pool = await postgres_service.pool
            async with pool.acquire() as conn:
                products = await get_all_products_by_mesh_id(conn)
            
            entities = []
            for product in products:
                entities.append(EntityMetadata(
                    id=product.name,  # Use product name as ID
                    name=product.name,
                    entity_type=EntityType.DATA_PRODUCT,
                    description=product.description,
                    permissions=[PermissionLevel.READ]
                ))
            
            return entities
        except Exception as e:
            logger.error(f"❌ DataProductProvider: Error getting data products: {e}")
            logger.error(f"❌ DataProductProvider: Error type: {type(e).__name__}")
            import traceback
            logger.error(f"❌ DataProductProvider: Data products retrieval traceback: {traceback.format_exc()}")
            return []
    
    async def get_entity_details(self, entity_id: str, security_ctx: SecurityContext) -> Optional[DataProductContext]:
        """Get detailed data product information"""
        try:
            # Get a fresh connection from the pool for each request
            from services.postgres_service import postgres_service
            from postgres.product import get_product_by_name
            
            pool = await postgres_service.pool
            async with pool.acquire() as conn:
                product = await get_product_by_name(conn, entity_id)
            
            if not product:
                return None
            
            # Extract schema information
            schema_info = {
                "tables": [product.table_name],
                "fields": [
                    {
                        "name": field.name,
                        "type": field.data_type,
                        "description": field.description
                    }
                    for field in product.data_schema
                ]
            }
            
            metadata = EntityMetadata(
                id=product.name,
                name=product.name,
                entity_type=EntityType.DATA_PRODUCT,
                description=product.description,
                permissions=[PermissionLevel.READ]
            )
            
            return DataProductContext(
                metadata=metadata,
                product=product,
                tables=[product.table_name],
                schema_info=schema_info
            )
        except Exception as e:
            logger.error(f"❌ DataProductProvider: Error getting data product details for {entity_id}: {e}")
            logger.error(f"❌ DataProductProvider: Error type: {type(e).__name__}")
            import traceback
            logger.error(f"❌ DataProductProvider: Data product details traceback: {traceback.format_exc()}")
            return None


class MCPContext:
    """Main MCP-like context manager for text-to-SQL operations"""
    
    def __init__(self, pg_conn: asyncpg.Connection = None):
        # pg_conn parameter is now optional and not used for DataProductProvider
        self.pg_conn = pg_conn
        self.providers = {
            EntityType.DASHBOARD: DashboardProvider(),
            EntityType.TILE: TileProvider(),
            EntityType.DATA_PRODUCT: DataProductProvider()  # No connection passed
        }
    
    async def create_security_context(self, user: dict, access_token: str = None) -> SecurityContext:
        """Create security context from user information"""
        logger.info("🔄 Starting security context creation...")
        
        user_id = user.get("sub")
        if not user_id:
            raise ValueError("User ID not found in token")
        
        logger.info(f"👤 User ID: {user_id}")
        
        # Get user's organization IDs
        logger.info("🔄 Getting user organization IDs...")
        try:
            org_ids = await user_service.get_user_organization_ids(user, access_token)
            logger.info(f"✅ Got organization IDs: {org_ids}")
        except Exception as e:
            logger.error(f"❌ MCPContext: Error getting organization IDs: {e}")
            logger.error(f"❌ MCPContext: Error type: {type(e).__name__}")
            import traceback
            logger.error(f"❌ MCPContext: Security context creation traceback: {traceback.format_exc()}")
            # Return a minimal security context with just the user ID if we can't get org IDs
            logger.warning("⚠️ Returning minimal security context with just user ID")
            return SecurityContext(
                user_id=user_id,
                organization_ids=[],
                access_token=access_token
            )
        
        logger.info("🔄 Creating SecurityContext object...")
        security_context = SecurityContext(
            user_id=user_id,
            organization_ids=org_ids,
            access_token=access_token
        )
        logger.info("✅ SecurityContext created successfully")
        
        return security_context
    
    async def search_entities(
        self, 
        security_ctx: SecurityContext, 
        entity_types: List[EntityType] = None,
        query: str = None,
        filters: Dict[str, Any] = None
    ) -> List[EntityMetadata]:
        """Search for entities matching the given criteria"""
        logger.info(f"🔍 MCPContext: Starting search with query '{query}', types {entity_types}")
        
        # If no entity types specified, search all types
        if not entity_types:
            entity_types = [EntityType.DASHBOARD, EntityType.TILE, EntityType.DATA_PRODUCT]
            
        all_entities = []
        
        # Only get entities from providers that match the requested types
        if EntityType.DASHBOARD in entity_types:
            logger.info("🔍 MCPContext: Getting entities from dashboard provider...")
            dashboard_entities = await self.providers[EntityType.DASHBOARD].get_entities(security_ctx, filters)
            logger.info(f"🔍 MCPContext: Got {len(dashboard_entities)} entities from dashboard provider")
            all_entities.extend(dashboard_entities)
            
        if EntityType.TILE in entity_types:
            logger.info("🔍 MCPContext: Getting entities from tile provider...")
            # Pass the query directly to the provider to use MongoDB's text search
            tile_filters = filters or {}
            if query:
                tile_filters['text_search'] = query
            tile_entities = await self.providers[EntityType.TILE].get_entities(security_ctx, tile_filters)
            logger.info(f"🔍 MCPContext: Got {len(tile_entities)} entities from tile provider")
            all_entities.extend(tile_entities)
            
        if EntityType.DATA_PRODUCT in entity_types:
            logger.info("🔍 MCPContext: Getting entities from data_product provider...")
            data_product_entities = await self.providers[EntityType.DATA_PRODUCT].get_entities(security_ctx, filters)
            logger.info(f"🔍 MCPContext: Got {len(data_product_entities)} entities from data_product provider")
            all_entities.extend(data_product_entities)
            
        logger.info(f"✅ MCPContext: search_entities returning {len(all_entities)} total entities")
        return all_entities
    
    async def get_entity_details(
        self, 
        entity_id: str, 
        entity_type: EntityType, 
        security_ctx: SecurityContext
    ) -> Optional[Union[DashboardContext, TileContext, DataProductContext]]:
        """Get detailed information about a specific entity"""
        if entity_type not in self.providers:
            return None
        
        return await self.providers[entity_type].get_entity_details(entity_id, security_ctx)
    
    async def get_dashboard_context(
        self, 
        dashboard_id: str, 
        security_ctx: SecurityContext
    ) -> Optional[DashboardContext]:
        """Get comprehensive dashboard context including data products and tiles"""
        dashboard_ctx = await self.get_entity_details(dashboard_id, EntityType.DASHBOARD, security_ctx)
        
        if not dashboard_ctx:
            return None
        
        # Get the actual tiles for this dashboard
        tiles = []
        try:
            if dashboard_ctx.dashboard.tile_ids:
                logger.info(f"🔍 Getting {len(dashboard_ctx.dashboard.tile_ids)} tiles for dashboard {dashboard_id}")
                
                # Get tile details for each tile ID
                for tile_id in dashboard_ctx.dashboard.tile_ids:
                    try:
                        tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
                        if tile:
                            # Check if user has access to this tile
                            has_access = (
                                tile.organization_id is None or 
                                tile.organization_id in security_ctx.organization_ids
                            )
                            
                            if has_access:
                                tiles.append({
                                    "id": str(tile.id),
                                    "name": tile.name,
                                    "description": tile.description,
                                    "type": getattr(tile, 'tile_type', 'unknown'),
                                    "config": {
                                        "table_name": tile.config.get("table_name") if tile.config else None,
                                        "product_name": tile.config.get("product_name") if tile.config else None,
                                        "aggregation": tile.config.get("aggregation") if tile.config else None,
                                        "time_resolution": tile.config.get("time_resolution") if tile.config else None
                                    }
                                })
                    except Exception as e:
                        logger.warning(f"❌ MCPContext: Could not get tile {tile_id}: {e}")
                        logger.warning(f"❌ MCPContext: Tile error type: {type(e).__name__}")
                        import traceback
                        logger.warning(f"❌ MCPContext: Tile retrieval traceback: {traceback.format_exc()}")
                
                logger.info(f"✅ Retrieved {len(tiles)} accessible tiles")
        except Exception as e:
            logger.warning(f"❌ MCPContext: Could not get tiles for dashboard {dashboard_id}: {e}")
            logger.warning(f"❌ MCPContext: Tiles error type: {type(e).__name__}")
            import traceback
            logger.warning(f"❌ MCPContext: Dashboard tiles traceback: {traceback.format_exc()}")
        
        # Store tiles in the dashboard context
        dashboard_ctx.tiles = tiles
        
        # Get data products for this dashboard
        try:
            # Use connection pool instead of stored connection
            from services.postgres_service import postgres_service
            
            pool = await postgres_service.pool
            async with pool.acquire() as conn:
                products = await get_dashboard_products(dashboard_id, conn)
            
            data_product_contexts = []
            
            for product in products:
                metadata = EntityMetadata(
                    id=product.name,
                    name=product.name,
                    entity_type=EntityType.DATA_PRODUCT,
                    description=product.description,
                    permissions=[PermissionLevel.READ]
                )
                
                schema_info = {
                    "tables": [product.table_name],
                    "fields": [
                        {
                            "name": field.name,
                            "type": field.data_type,
                            "description": field.description
                        }
                        for field in product.data_schema
                    ]
                }
                
                data_product_contexts.append(DataProductContext(
                    metadata=metadata,
                    product=product,
                    tables=[product.table_name],
                    schema_info=schema_info
                ))
            
            dashboard_ctx.data_products = data_product_contexts
            
        except Exception as e:
            logger.warning(f"❌ MCPContext: Could not get data products for dashboard {dashboard_id}: {e}")
            logger.warning(f"❌ MCPContext: Data products error type: {type(e).__name__}")
            import traceback
            logger.warning(f"❌ MCPContext: Dashboard data products traceback: {traceback.format_exc()}")
        
        return dashboard_ctx
    
    async def get_context_summary(self, security_ctx: SecurityContext, populate_cache_for: object = None) -> Dict[str, Any]:
        """Get a summary of available context for the user
        
        Args:
            security_ctx: Security context
            populate_cache_for: Optional object to populate entity cache for (e.g., MCPTextToSQL instance)
        """
        summary = {
            "user_id": security_ctx.user_id,
            "organization_count": len(security_ctx.organization_ids),
            "entity_counts": {},
            "available_entities": []
        }
        
        # Track entities by type for caching
        entities_by_type = {}
        
        for entity_type in EntityType:
            if entity_type in self.providers:
                entities = await self.providers[entity_type].get_entities(security_ctx)
                summary["entity_counts"][entity_type.value] = len(entities)
                
                # Store entities for caching
                entities_by_type[entity_type] = entities
                
                # Add sample entities for context
                sample_entities = entities[:5]  # First 5 entities
                for entity in sample_entities:
                    summary["available_entities"].append({
                        "id": entity.id,
                        "name": entity.name,
                        "type": entity.entity_type.value,
                        "description": entity.description
                    })
        
        # Populate cache if requested
        if populate_cache_for and hasattr(populate_cache_for, '_cache_loaded'):
            logger.info("🔄 Populating entity cache during context summary...")
            populate_cache_for._cached_dashboards = entities_by_type.get(EntityType.DASHBOARD, [])
            populate_cache_for._cached_tiles = entities_by_type.get(EntityType.TILE, [])
            populate_cache_for._cached_data_products = entities_by_type.get(EntityType.DATA_PRODUCT, [])
            populate_cache_for._cache_loaded = True
            
            logger.info(f"✅ Populated cache: {len(populate_cache_for._cached_dashboards)} dashboards, "
                       f"{len(populate_cache_for._cached_tiles)} tiles, {len(populate_cache_for._cached_data_products)} data products")
        
        return summary
    
    async def get_dashboard_data(self, dashboard_id: str, use_cache: bool, security_ctx: SecurityContext) -> Optional[Dict[str, Any]]:
        """Get current populated data for a dashboard"""
        try:
            # Import here to avoid circular imports
            from services.dashboard_service import DashboardService
            from services.trino_runner import TrinoRunner
            from async_mongo_client import engine
            from models.dashboard_models import Dashboard
            from bson import ObjectId
            
            # Get the dashboard
            dashboard = await engine.find_one(Dashboard, Dashboard.id == ObjectId(dashboard_id))
            if not dashboard:
                return None
            
            # Check access
            has_access = (
                getattr(dashboard, 'is_public', False) or 
                dashboard.organization_id in security_ctx.organization_ids
            )
            
            if not has_access:
                return None
            
            # Create dashboard service
            trino_runner = TrinoRunner()
            dashboard_service = DashboardService(trino_runner)
            
            # Get populated dashboard data
            populated_dashboard = await dashboard_service.populate_dashboard(
                dashboard=dashboard,
                use_cache=use_cache,
                refresh_cache=False,
                hide_future=False
            )
            
            # Format the data for LLM consumption
            dashboard_data = {
                "dashboard_id": dashboard_id,
                "name": dashboard.name,
                "description": dashboard.description,
                "tile_count": len(dashboard.tile_ids),
                "tiles": []
            }
            
            # Add tile data
            for tile_data in populated_dashboard.tiles:
                tile_info = {
                    "tile_id": str(tile_data.tile_id),
                    "name": tile_data.name,
                    "description": getattr(tile_data, 'description', None),
                    "current_value": tile_data.data.value,
                    "quality_score": tile_data.data.quality_score,
                    "error": tile_data.data.error,
                    "last_updated": tile_data.data.effective_date.isoformat() if tile_data.data.effective_date else None,
                    "reference_metrics": {}
                }
                
                # Add reference metrics if available
                if hasattr(tile_data.data, 'reference_values') and tile_data.data.reference_values:
                    for ref_value in tile_data.data.reference_values:
                        tile_info["reference_metrics"][ref_value.name] = {
                            "value": ref_value.value,
                            "type": ref_value.type.value if ref_value.type else None
                        }
                
                dashboard_data["tiles"].append(tile_info)
            
            return dashboard_data
            
        except Exception as e:
            logger.error(f"❌ MCPContext: Error getting dashboard data for {dashboard_id}: {e}")
            logger.error(f"❌ MCPContext: Error type: {type(e).__name__}")
            import traceback
            logger.error(f"❌ MCPContext: Dashboard data traceback: {traceback.format_exc()}")
            return None
    
    async def get_tile_data(self, tile_id: str, include_history: bool, days_historical: int, security_ctx: SecurityContext) -> Optional[Dict[str, Any]]:
        """Get current data for a specific tile"""
        try:
            # Import here to avoid circular imports
            from services.dashboard_service import DashboardService
            from services.trino_runner import TrinoRunner
            from async_mongo_client import engine
            from models.dashboard_models import Tile
            from bson import ObjectId
            
            # Get the tile
            tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
            if not tile:
                return None
            
            # Check access
            has_access = (
                tile.organization_id is None or 
                tile.organization_id in security_ctx.organization_ids
            )
            
            if not has_access:
                return None
            
            # Create dashboard service
            trino_runner = TrinoRunner()
            dashboard_service = DashboardService(trino_runner)
            
            # Get tile data
            tile_data = await dashboard_service.get_populated_tile_data(
                tile=tile,
                use_cache=True,
                refresh_cache=False,
                days_prediction=0,
                hide_future=False
            )
            
            # Get chart data if history is requested
            chart_data = None
            if include_history:
                chart_data = await dashboard_service.get_tile_chart_data(
                    tile=tile,
                    days_historical=days_historical,
                    days_prediction=0,
                    hide_future=False
                )
            
            # Format the data for LLM consumption
            result = {
                "tile_id": tile_id,
                "name": tile.name,
                "description": tile.description,
                "current_value": tile_data.data.value,
                "quality_score": tile_data.data.quality_score,
                "error": tile_data.data.error,
                "last_updated": tile_data.data.effective_date.isoformat() if tile_data.data.effective_date else None,
                "reference_metrics": {}
            }
            
            # Add reference metrics if available
            if hasattr(tile_data.data, 'reference_values') and tile_data.data.reference_values:
                for ref_value in tile_data.data.reference_values:
                    result["reference_metrics"][ref_value.name] = {
                        "value": ref_value.value,
                        "type": ref_value.type.value if ref_value.type else None
                    }
            
            # Add historical data if requested
            if chart_data:
                result["historical_data"] = {
                    "data_points": [
                        {
                            "date": point.date.isoformat(),
                            "value": point.value,
                            "quality_score": point.quality_score
                        }
                        for point in chart_data.data_points
                    ],
                    "trend_direction": chart_data.trend_direction.value if hasattr(chart_data, 'trend_direction') else None,
                    "average_value": chart_data.average_value if hasattr(chart_data, 'average_value') else None
                }
            
            return result
            
        except Exception as e:
            logger.error(f"❌ MCPContext: Error getting tile data for {tile_id}: {e}")
            logger.error(f"❌ MCPContext: Error type: {type(e).__name__}")
            import traceback
            logger.error(f"❌ MCPContext: Tile data traceback: {traceback.format_exc()}")
            return None
    
    async def get_dashboard_metrics(self, dashboard_id: str, include_trends: bool, security_ctx: SecurityContext) -> Optional[Dict[str, Any]]:
        """Get summary metrics and KPIs for a dashboard"""
        try:
            # Get dashboard data first
            dashboard_data = await self.get_dashboard_data(dashboard_id, True, security_ctx)
            if not dashboard_data:
                return None
            
            # Calculate summary metrics
            total_tiles = len(dashboard_data["tiles"])
            tiles_with_data = sum(1 for tile in dashboard_data["tiles"] if tile["current_value"] is not None)
            tiles_with_errors = sum(1 for tile in dashboard_data["tiles"] if tile["error"] is not None)
            
            # Calculate average quality score
            quality_scores = [tile["quality_score"] for tile in dashboard_data["tiles"] if tile["quality_score"] is not None]
            avg_quality = sum(quality_scores) / len(quality_scores) if quality_scores else None
            
            # Collect all current values
            current_values = [tile["current_value"] for tile in dashboard_data["tiles"] if tile["current_value"] is not None]
            
            metrics = {
                "dashboard_id": dashboard_id,
                "name": dashboard_data["name"],
                "description": dashboard_data["description"],
                "summary": {
                    "total_tiles": total_tiles,
                    "tiles_with_data": tiles_with_data,
                    "tiles_with_errors": tiles_with_errors,
                    "data_coverage_percentage": (tiles_with_data / total_tiles * 100) if total_tiles > 0 else 0,
                    "average_quality_score": avg_quality,
                    "total_current_value": sum(current_values) if current_values else None
                },
                "tile_metrics": []
            }
            
            # Add individual tile metrics
            for tile in dashboard_data["tiles"]:
                tile_metric = {
                    "tile_id": tile["tile_id"],
                    "name": tile["name"],
                    "current_value": tile["current_value"],
                    "quality_score": tile["quality_score"],
                    "has_error": tile["error"] is not None,
                    "last_updated": tile["last_updated"]
                }
                
                # Add trend information if available
                if include_trends and tile["reference_metrics"]:
                    tile_metric["trends"] = tile["reference_metrics"]
                
                metrics["tile_metrics"].append(tile_metric)
            
            return metrics
            
        except Exception as e:
            logger.error(f"❌ MCPContext: Error getting dashboard metrics for {dashboard_id}: {e}")
            logger.error(f"❌ MCPContext: Error type: {type(e).__name__}")
            import traceback
            logger.error(f"❌ MCPContext: Dashboard metrics traceback: {traceback.format_exc()}")
            return None
    
    async def compare_dashboard_periods(self, dashboard_id: str, current_period, comparison_period, metrics: List[str], security_ctx: SecurityContext) -> Optional[Dict[str, Any]]:
        """Compare dashboard metrics between two time periods"""
        try:
            # Get dashboard data for both periods
            current_data = await self.get_dashboard_data(dashboard_id, True, security_ctx)
            if not current_data:
                return None
            
            # Calculate dates for both periods
            current_dates = self._calculate_period_dates(datetime.now(), current_period)
            comparison_dates = self._calculate_period_dates(datetime.now(), comparison_period)
            
            # For now, return a simplified comparison structure
            # In a full implementation, you would fetch data for both periods
            comparison_result = {
                "dashboard_id": dashboard_id,
                "dashboard_name": current_data.get("name", "Unknown"),
                "current_period": {
                    "period": current_period,
                    "start_date": current_dates["start_date"].isoformat(),
                    "end_date": current_dates["end_date"].isoformat(),
                    "tile_count": len(current_data.get("tiles", []))
                },
                "comparison_period": {
                    "period": comparison_period,
                    "start_date": comparison_dates["start_date"].isoformat(),
                    "end_date": comparison_dates["end_date"].isoformat()
                },
                "metrics": metrics,
                "comparison_available": False,
                "note": "Period comparison requires historical data access which is not fully implemented"
            }
            
            return comparison_result
            
        except Exception as e:
            logger.error(f"Error comparing dashboard periods: {e}")
            return None

    def _calculate_period_dates(self, reference_date: datetime, period):
        """Calculate start and end dates for a given period"""
        try:
            # Simple period calculation - in production you'd use a proper date library
            def relativedelta(months=0, years=0):
                # Simple approximation for month/year calculations
                from datetime import timedelta
                days = years * 365 + months * 30
                return timedelta(days=days)
            
            if period == "current_month":
                start_date = reference_date.replace(day=1)
                end_date = reference_date
            elif period == "previous_month":
                start_date = (reference_date.replace(day=1) - relativedelta(months=1))
                end_date = reference_date.replace(day=1) - timedelta(days=1)
            elif period == "last_30_days":
                start_date = reference_date - timedelta(days=30)
                end_date = reference_date
            elif period == "last_7_days":
                start_date = reference_date - timedelta(days=7)
                end_date = reference_date
            else:
                # Default to current month
                start_date = reference_date.replace(day=1)
                end_date = reference_date
            
            return {
                "start_date": start_date,
                "end_date": end_date
            }
        except Exception as e:
            logger.error(f"Error calculating period dates: {e}")
            # Fallback to current month
            return {
                "start_date": reference_date.replace(day=1),
                "end_date": reference_date
            }

    async def execute_sql(self, sql: str, security_ctx: SecurityContext) -> Optional[Dict[str, Any]]:
        """Execute a SQL query and return formatted results"""
        try:
            # Import here to avoid circular imports
            from services.trino_runner import TrinoRunner
            from utils.sql_validation import validate_table_name
            import re
            
            # Clean the SQL query (remove trailing semicolons, add LIMIT if needed)
            cleaned_sql = sql.strip()
            if cleaned_sql.endswith(';'):
                cleaned_sql = cleaned_sql[:-1]
            
            # Add safety LIMIT if not present and it's a SELECT query that might return many rows
            sql_lower = cleaned_sql.lower()
            has_limit = "limit " in sql_lower
            is_select = sql_lower.strip().startswith("select")
            is_aggregate_query = any(agg in sql_lower for agg in ["count(", "sum(", "min(", "max(", "avg("]) and "group by" not in sql_lower
            is_describe_query = sql_lower.startswith("describe ") or sql_lower.startswith("show ")
            
            if is_select and not has_limit and not is_aggregate_query and not is_describe_query:
                cleaned_sql = f"{cleaned_sql} LIMIT 100"
                logger.info("Added LIMIT 100 to SQL query for safety")
            
            # Create a TrinoRunner instance
            trino_runner = TrinoRunner()
            
            logger.info(f"Executing SQL query: {cleaned_sql[:200]}...")
            
            # Execute the query
            result = await trino_runner.execute_query_sync(cleaned_sql)
            
            if result and result.get('success', False):
                # Format the results for LLM consumption
                formatted_result = {
                    "sql_executed": cleaned_sql,
                    "success": True,
                    "row_count": len(result.get('data', [])),
                    "columns": result.get('columns', []),
                    "data": result.get('data', []),
                    "execution_time_ms": result.get('execution_time_ms'),
                    "summary": f"Query executed successfully. Returned {len(result.get('data', []))} rows."
                }
                
                # Add sample data for LLM (first few rows)
                if result.get('data'):
                    sample_size = min(5, len(result['data']))
                    formatted_result["sample_data"] = result['data'][:sample_size]
                    if len(result['data']) > sample_size:
                        formatted_result["summary"] += f" Showing first {sample_size} rows."
                
                logger.info(f"SQL execution successful: {len(result.get('data', []))} rows returned")
                return formatted_result
                
            else:
                error_msg = result.get('error', 'Unknown error') if result else 'No result returned'
                logger.error(f"SQL execution failed: {error_msg}")
                return {
                    "sql_executed": cleaned_sql,
                    "success": False,
                    "error": error_msg,
                    "summary": f"Query execution failed: {error_msg}"
                }
                
        except Exception as e:
            logger.error(f"Error executing SQL query: {e}")
            return {
                "sql_executed": sql,
                "success": False,
                "error": str(e),
                "summary": f"Query execution failed with exception: {str(e)}"
            }

    async def get_distinct_values(self, table_name: str, column_name: str, limit: int, security_ctx: SecurityContext) -> List[str]:
        """Get distinct values for a specific column in a table"""
        try:
            # Import here to avoid circular imports
            from services.trino_runner import TrinoRunner
            
            # Create a TrinoRunner instance
            trino_runner = TrinoRunner()
            
            # Build the query to get distinct values
            query = f"""
            SELECT DISTINCT {column_name}
            FROM {table_name}
            WHERE {column_name} IS NOT NULL
            ORDER BY {column_name}
            LIMIT {limit}
            """
            
            logger.info(f"Getting distinct values for {table_name}.{column_name}")
            
            # Execute the query
            result = await trino_runner.execute_query_sync(query)
            
            if result and 'data' in result:
                # Extract the values from the result
                values = [str(row[0]) for row in result['data'] if row[0] is not None]
                logger.info(f"Found {len(values)} distinct values for {table_name}.{column_name}")
                return values
            else:
                logger.warning(f"No data returned for distinct values query: {table_name}.{column_name}")
                return []
                
        except Exception as e:
            logger.error(f"Error getting distinct values for {table_name}.{column_name}: {e}")
            return []
    
    async def get_table_schema(self, table_name: str, security_ctx: SecurityContext) -> Optional[Dict[str, Any]]:
        """Get detailed schema information for a specific table"""
        try:
            # Get a fresh connection from the pool for each request
            from services.postgres_service import postgres_service
            from postgres.product import get_product_by_name
            
            # Extract product name from table name if it's a full table name
            # Table names are usually like: iceberg.foundation."product_name_hash"
            # We need to find the product that matches this table
            
            pool = await postgres_service.pool
            async with pool.acquire() as conn:
                # Query to find product by table name
                product_query = """
                SELECT p.name, p.description, pt.full_table_name
                FROM product p
                JOIN product_table pt ON p.id = pt.product_id
                WHERE pt.full_table_name = $1 OR pt.table_name = $1
                LIMIT 1
                """
                
                product_record = await conn.fetchrow(product_query, table_name)
                
                if not product_record:
                    logger.warning(f"No product found for table: {table_name}")
                    return None
                
                product_name = product_record['name']
                product = await get_product_by_name(conn, product_name)
                
                if not product:
                    logger.warning(f"Product not found: {product_name}")
                    return None
                
                # Format schema information
                schema_info = {
                    "table_name": table_name,
                    "product_name": product.name,
                    "description": product.description,
                    "columns": []
                }
                
                for field in product.data_schema:
                    column_info = {
                        "name": field.name,
                        "type": field.data_type.value,
                        "description": field.description,
                        "primary": field.primary,
                        "optional": field.optional,
                        "classification": field.classification,
                        "sensitivity": field.sensitivity
                    }
                    schema_info["columns"].append(column_info)
                
                logger.info(f"Retrieved schema for {table_name}: {len(schema_info['columns'])} columns")
                return schema_info
                
        except Exception as e:
            logger.error(f"Error getting table schema for {table_name}: {e}")
            return None


# Utility functions for LLM integration

def format_entity_for_llm(entity: EntityMetadata) -> str:
    """Format entity metadata for LLM consumption"""
    entity_type_descriptions = {
        "dashboard": "UI Dashboard (container with visualizations)",
        "data_product": "Data Source/Table (for SQL queries)",
        "tile": "Visualization/Chart (within dashboard)"
    }
    
    entity_type_desc = entity_type_descriptions.get(entity.entity_type.value, entity.entity_type.value)
    
    parts = [
        f"**{entity.name}** ({entity_type_desc})",
        f"ID: {entity.id}"
    ]
    
    if entity.description:
        parts.append(f"Description: {entity.description}")
    
    if entity.tags:
        parts.append(f"Tags: {', '.join(entity.tags)}")
    
    return "\n".join(parts)


def format_dashboard_context_for_llm(ctx: DashboardContext) -> str:
    """Format dashboard context for LLM consumption"""
    parts = [
        f"# UI Dashboard: {ctx.metadata.name}",
        f"Type: User Interface Dashboard (contains visualizations/tiles)",
        f"ID: {ctx.metadata.id}",
        f"Number of Tiles/Visualizations: {ctx.tile_count}"
    ]
    
    if ctx.metadata.description:
        parts.append(f"Description: {ctx.metadata.description}")
    
    # Add tile information if available
    if hasattr(ctx, 'tiles') and ctx.tiles:
        parts.append(f"\n## Tiles/Visualizations in this Dashboard ({len(ctx.tiles)} tiles):")
        for i, tile in enumerate(ctx.tiles, 1):
            tile_info = f"{i}. **{tile['name']}** (ID: {tile['id']})"
            if tile.get('description'):
                tile_info += f"\n   Description: {tile['description']}"
            if tile.get('type'):
                tile_info += f"\n   Type: {tile['type']}"
            if tile.get('config'):
                config_parts = []
                if tile['config'].get('table_name'):
                    config_parts.append(f"Table: {tile['config']['table_name']}")
                if tile['config'].get('product_name'):
                    config_parts.append(f"Product: {tile['config']['product_name']}")
                if tile['config'].get('aggregation'):
                    config_parts.append(f"Aggregation: {tile['config']['aggregation']}")
                if tile['config'].get('time_resolution'):
                    config_parts.append(f"Time Resolution: {tile['config']['time_resolution']}")
                if config_parts:
                    tile_info += f"\n   Configuration: {', '.join(config_parts)}"
            parts.append(tile_info)
    elif ctx.tile_count > 0:
        parts.append(f"\n## Tiles: {ctx.tile_count} tiles available (details not loaded)")
    
    if ctx.data_products:
        parts.append("\n## Associated Data Sources (for SQL queries):")
        for dp in ctx.data_products:
            parts.append(f"- **{dp.metadata.name}** (Data Source/Table): {dp.metadata.description or 'No description'}")
            if dp.schema_info.get("tables"):
                parts.append(f"  Database Tables: {', '.join(dp.schema_info['tables'])}")
    else:
        parts.append("\n## No associated data sources found")
    
    return "\n".join(parts)


def format_data_product_context_for_llm(ctx: DataProductContext) -> str:
    """Format data product context for LLM consumption"""
    parts = [
        f"# Data Source: {ctx.metadata.name}",
        f"Type: Data Product/Table (for SQL queries)",
        f"Description: {ctx.metadata.description or 'No description'}",
        f"Database Tables: {', '.join(ctx.tables)}"
    ]
    
    if ctx.schema_info.get("fields"):
        parts.append("\n## Table Schema (for SQL generation):")
        for field in ctx.schema_info["fields"]:
            field_desc = f"- **{field['name']}** ({field['type']})"
            if field.get("description"):
                field_desc += f": {field['description']}"
            parts.append(field_desc)
    
    return "\n".join(parts)


class DataPrivacyGuard:
    """Guard to ensure no sensitive data is sent to the LLM"""
    
    # Safe metadata fields that can be sent to LLM
    SAFE_METADATA_FIELDS = {
        "name", "description", "type", "id", "count", "total", "status", "message",
        "table_name", "column_name", "catalog", "db_schema", "time_resolution", "unit",
        "created_at", "updated_at", "organization_id", "tags", "is_public",
        "row_count", "column_count", "columns", "fields", "tables", "entities",
        "exact_match_found", "entity_type", "details", "schema", "values",
        "dashboard_id", "dashboard_name", "tile_id", "tile_name", "product_name"
    }
    
    # Safe data types that can be sent to LLM
    SAFE_DATA_TYPES = {
        "distinct_values",  # Only distinct values are allowed
        "schema_info",      # Schema information is metadata
        "entity_metadata"   # Entity metadata is safe
    }
    
    # Patterns that indicate actual data rows
    DATA_ROW_INDICATORS = [
        "data", "rows", "results", "records", "values", "records",
        "query_result", "execution_result", "raw_data", "actual_data",
        "tile_data", "dashboard_data", "user_data", "customer_data",
        "transaction_data", "sales_data", "metrics_data"
    ]
    
    # Patterns that indicate sensitive information
    SENSITIVE_PATTERNS = [
        "email", "password", "phone", "address", "ssn", "credit_card",
        "social_security", "personal_id", "user_id", "customer_id",
        "account_number", "bank_account", "salary", "income"
    ]
    
    # Maximum allowed values for distinct values
    MAX_DISTINCT_VALUES = 1000
    
    # Maximum allowed items in lists
    MAX_LIST_ITEMS = 100
    
    @classmethod
    def log_privacy_violation(cls, tool_name: str, result: Any, reason: str):
        """
        Log a privacy violation for monitoring and alerting
        
        Args:
            tool_name: Name of the tool that produced the result
            result: The result that violated privacy rules
            reason: Reason for the violation
        """
        import json
        from datetime import datetime
        
        violation_log = {
            "timestamp": datetime.now().isoformat(),
            "tool_name": tool_name,
            "violation_reason": reason,
            "result_type": type(result).__name__,
            "result_keys": list(result.keys()) if isinstance(result, dict) else None,
            "result_length": len(result) if hasattr(result, '__len__') else None
        }
        
        # Log the violation
        logger.error(f"🚨 PRIVACY VIOLATION DETECTED: {json.dumps(violation_log, indent=2)}")
        
        # In a production environment, you might want to:
        # 1. Send to a security monitoring system
        # 2. Alert administrators
        # 3. Store in a security audit log
        # 4. Trigger automated responses
    
    @classmethod
    def validate_tool_result(cls, tool_name: str, result: Any) -> Tuple[bool, str]:
        """
        Validate that a tool result is safe to send to the LLM
        
        Args:
            tool_name: Name of the tool that produced the result
            result: The result to validate
            
        Returns:
            Tuple of (is_safe, reason)
        """
        try:
            # Special handling for distinct values - this is the only allowed data
            if tool_name == "get_distinct_values":
                return cls._validate_distinct_values(result)
            
            # Special handling for schema information
            if tool_name == "get_table_schema":
                return cls._validate_schema_info(result)
            
            # Special handling for SQL execution - only metadata allowed
            if tool_name == "execute_sql":
                return cls._validate_sql_result(result)
            
            # For other tools, validate based on content
            return cls._validate_general_result(result)
            
        except Exception as e:
            logger.error(f"Error validating tool result for {tool_name}: {e}")
            return False, f"Validation error: {str(e)}"
    
    @classmethod
    def _validate_distinct_values(cls, result: Any) -> Tuple[bool, str]:
        """Validate distinct values result - this is the only allowed data"""
        if not isinstance(result, dict):
            return False, "Distinct values result must be a dictionary"
        
        # Check for required fields
        required_fields = {"values", "table_name", "column_name"}
        if not all(field in result for field in required_fields):
            return False, f"Distinct values result missing required fields: {required_fields}"
        
        # Validate values is a list
        values = result.get("values", [])
        if not isinstance(values, list):
            return False, "Values field must be a list"
        
        # Check for suspicious patterns in values
        if len(values) > cls.MAX_DISTINCT_VALUES:
            return False, f"Too many distinct values (max {cls.MAX_DISTINCT_VALUES} allowed)"
        
        # Check if values look like actual data rows rather than distinct values
        if len(values) > 0 and isinstance(values[0], (dict, list)):
            return False, "Values appear to be data rows rather than distinct values"
        
        return True, "Distinct values are safe"
    
    @classmethod
    def _validate_schema_info(cls, result: Any) -> Tuple[bool, str]:
        """Validate schema information result"""
        if not isinstance(result, dict):
            return False, "Schema result must be a dictionary"
        
        # Check for required fields
        if "schema" not in result:
            return False, "Schema result missing 'schema' field"
        
        schema = result.get("schema", {})
        if not isinstance(schema, dict):
            return False, "Schema field must be a dictionary"
        
        # Check for fields array
        fields = schema.get("fields", [])
        if not isinstance(fields, list):
            return False, "Schema fields must be a list"
        
        # Validate each field only contains safe metadata
        for field_info in fields:
            if not isinstance(field_info, dict):
                return False, "Field info must be a dictionary"
            
            # Check for unsafe fields in field info
            unsafe_fields = set(field_info.keys()) - cls.SAFE_METADATA_FIELDS
            if unsafe_fields:
                return False, f"Field info contains unsafe fields: {unsafe_fields}"
        
        return True, "Schema information is safe"
    
    @classmethod
    def _validate_sql_result(cls, result: Any) -> Tuple[bool, str]:
        """Validate SQL execution result - only metadata allowed"""
        if not isinstance(result, dict):
            return False, "SQL result must be a dictionary"
        
        # Check for data row indicators
        for indicator in cls.DATA_ROW_INDICATORS:
            if indicator in result:
                # If it contains data rows, it's unsafe
                if isinstance(result[indicator], list) and len(result[indicator]) > 0:
                    return False, f"SQL result contains actual data rows in '{indicator}' field"
        
        # Only allow metadata fields
        unsafe_fields = set(result.keys()) - cls.SAFE_METADATA_FIELDS
        if unsafe_fields:
            return False, f"SQL result contains unsafe fields: {unsafe_fields}"
        
        return True, "SQL result metadata is safe"
    
    @classmethod
    def _validate_general_result(cls, result: Any) -> Tuple[bool, str]:
        """Validate general tool results"""
        if isinstance(result, dict):
            # Check for data row indicators
            for indicator in cls.DATA_ROW_INDICATORS:
                if indicator in result:
                    if isinstance(result[indicator], list) and len(result[indicator]) > 0:
                        return False, f"Result contains actual data rows in '{indicator}' field"
            
            # Check for sensitive patterns in field names
            for key in result.keys():
                if any(pattern in key.lower() for pattern in cls.SENSITIVE_PATTERNS):
                    return False, f"Result contains sensitive field: '{key}'"
            
            # Check for unsafe fields
            unsafe_fields = set(result.keys()) - cls.SAFE_METADATA_FIELDS
            if unsafe_fields:
                return False, f"Result contains unsafe fields: {unsafe_fields}"
            
            # Check list sizes
            for key, value in result.items():
                if isinstance(value, list):
                    if len(value) > cls.MAX_LIST_ITEMS:
                        return False, f"List '{key}' too large (max {cls.MAX_LIST_ITEMS} items)"
                    
                    # Check if list contains data rows
                    if len(value) > 0:
                        if isinstance(value[0], dict):
                            # Check first item for data row indicators
                            first_item = value[0]
                            for indicator in cls.DATA_ROW_INDICATORS:
                                if indicator in first_item:
                                    return False, f"List contains data rows with '{indicator}' field"
                            
                            # Check for sensitive patterns in first item
                            for key in first_item.keys():
                                if any(pattern in key.lower() for pattern in cls.SENSITIVE_PATTERNS):
                                    return False, f"List contains sensitive field: '{key}'"
            
            # Recursively validate nested dictionaries
            for key, value in result.items():
                if isinstance(value, dict):
                    is_safe, reason = cls._validate_general_result(value)
                    if not is_safe:
                        return False, f"Nested field '{key}': {reason}"
        
        elif isinstance(result, list):
            # Check list size
            if len(result) > cls.MAX_LIST_ITEMS:
                return False, f"List too large (max {cls.MAX_LIST_ITEMS} items)"
            
            # Check if list contains data rows
            if len(result) > 0:
                if isinstance(result[0], dict):
                    # Check first item for data row indicators
                    first_item = result[0]
                    for indicator in cls.DATA_ROW_INDICATORS:
                        if indicator in first_item:
                            return False, f"List contains data rows with '{indicator}' field"
                    
                    # Check for sensitive patterns in first item
                    for key in first_item.keys():
                        if any(pattern in key.lower() for pattern in cls.SENSITIVE_PATTERNS):
                            return False, f"List contains sensitive field: '{key}'"
        
        return True, "Result is safe"
    
    @classmethod
    def sanitize_result(cls, tool_name: str, result: Any) -> Any:
        """
        Sanitize a tool result to ensure it's safe for LLM consumption
        
        Args:
            tool_name: Name of the tool that produced the result
            result: The result to sanitize
            
        Returns:
            Sanitized result safe for LLM
        """
        try:
            # Validate first
            is_safe, reason = cls.validate_tool_result(tool_name, result)
            if is_safe:
                return result
            
            # Log the privacy violation
            cls.log_privacy_violation(tool_name, result, reason)
            
            logger.warning(f"Tool {tool_name} result failed validation: {reason}. Sanitizing...")
            
            # Sanitize based on tool type
            if tool_name == "execute_sql":
                return cls._sanitize_sql_result(result)
            elif tool_name == "search_entities":
                return cls._sanitize_entity_search_result(result)
            elif tool_name == "get_entity_details":
                return cls._sanitize_entity_details_result(result)
            else:
                return cls._sanitize_general_result(result)
                
        except Exception as e:
            logger.error(f"Error sanitizing tool result for {tool_name}: {e}")
            return {"error": "Data sanitization failed", "message": "Result contained unsafe data"}
    
    @classmethod
    def _sanitize_sql_result(cls, result: Any) -> Dict[str, Any]:
        """Sanitize SQL execution result"""
        if not isinstance(result, dict):
            return {"error": "Invalid SQL result format"}
        
        # Extract only safe metadata
        sanitized = {}
        for key in cls.SAFE_METADATA_FIELDS:
            if key in result:
                sanitized[key] = result[key]
        
        # Add safety message
        sanitized["_sanitized"] = True
        sanitized["_message"] = "Actual data rows were removed for privacy"
        
        return sanitized
    
    @classmethod
    def _sanitize_entity_search_result(cls, result: Any) -> Dict[str, Any]:
        """Sanitize entity search result"""
        if not isinstance(result, dict):
            return {"error": "Invalid search result format"}
        
        entities = result.get("entities", [])
        if not isinstance(entities, list):
            return {"error": "Invalid entities format"}
        
        # Extract only safe metadata from entities
        sanitized_entities = []
        for entity in entities:
            if isinstance(entity, dict):
                sanitized_entity = {}
                for key in cls.SAFE_METADATA_FIELDS:
                    if key in entity:
                        sanitized_entity[key] = entity[key]
                sanitized_entities.append(sanitized_entity)
        
        return {
            "entities": sanitized_entities,
            "exact_match_found": result.get("exact_match_found", False),
            "_sanitized": True,
            "_message": "Entity details were sanitized for privacy"
        }
    
    @classmethod
    def _sanitize_entity_details_result(cls, result: Any) -> Dict[str, Any]:
        """Sanitize entity details result"""
        if not isinstance(result, dict):
            return {"error": "Invalid entity details format"}
        
        # Extract only safe metadata
        sanitized = {}
        for key in cls.SAFE_METADATA_FIELDS:
            if key in result:
                sanitized[key] = result[key]
        
        # Handle nested details
        details = result.get("details", {})
        if isinstance(details, dict):
            sanitized_details = {}
            for key in cls.SAFE_METADATA_FIELDS:
                if key in details:
                    sanitized_details[key] = details[key]
            sanitized["details"] = sanitized_details
        
        sanitized["_sanitized"] = True
        sanitized["_message"] = "Entity details were sanitized for privacy"
        
        return sanitized
    
    @classmethod
    def _sanitize_general_result(cls, result: Any) -> Dict[str, Any]:
        """Sanitize general tool result"""
        if isinstance(result, dict):
            sanitized = {}
            for key in cls.SAFE_METADATA_FIELDS:
                if key in result:
                    sanitized[key] = result[key]
            sanitized["_sanitized"] = True
            sanitized["_message"] = "Result was sanitized for privacy"
            return sanitized
        else:
            return {
                "message": "Operation completed successfully",
                "_sanitized": True,
                "_message": "Result was sanitized for privacy"
            }
    
    @classmethod
    def run_comprehensive_test(cls) -> Dict[str, Any]:
        """
        Run comprehensive tests to verify the guard is working correctly
        
        Returns:
            Dictionary with test results
        """
        test_results = {
            "passed": 0,
            "failed": 0,
            "details": []
        }
        
        # Test 1: Safe distinct values
        safe_distinct = {
            "values": ["value1", "value2", "value3"],
            "table_name": "test_table",
            "column_name": "test_column"
        }
        is_safe, reason = cls.validate_tool_result("get_distinct_values", safe_distinct)
        if is_safe:
            test_results["passed"] += 1
            test_results["details"].append("✅ Safe distinct values passed")
        else:
            test_results["failed"] += 1
            test_results["details"].append(f"❌ Safe distinct values failed: {reason}")
        
        # Test 2: Unsafe distinct values (too many)
        unsafe_distinct = {
            "values": [f"value{i}" for i in range(1001)],
            "table_name": "test_table",
            "column_name": "test_column"
        }
        is_safe, reason = cls.validate_tool_result("get_distinct_values", unsafe_distinct)
        if not is_safe:
            test_results["passed"] += 1
            test_results["details"].append("✅ Unsafe distinct values (too many) correctly rejected")
        else:
            test_results["failed"] += 1
            test_results["details"].append("❌ Unsafe distinct values (too many) incorrectly allowed")
        
        # Test 3: Safe schema info
        safe_schema = {
            "schema": {
                "fields": [
                    {"name": "id", "type": "string"},
                    {"name": "name", "type": "string"}
                ]
            }
        }
        is_safe, reason = cls.validate_tool_result("get_table_schema", safe_schema)
        if is_safe:
            test_results["passed"] += 1
            test_results["details"].append("✅ Safe schema info passed")
        else:
            test_results["failed"] += 1
            test_results["details"].append(f"❌ Safe schema info failed: {reason}")
        
        # Test 4: Unsafe SQL result with data rows
        unsafe_sql = {
            "row_count": 5,
            "column_count": 3,
            "columns": ["id", "name", "email"],
            "data": [
                {"id": 1, "name": "John", "email": "john@example.com"},
                {"id": 2, "name": "Jane", "email": "jane@example.com"}
            ]
        }
        is_safe, reason = cls.validate_tool_result("execute_sql", unsafe_sql)
        if not is_safe:
            test_results["passed"] += 1
            test_results["details"].append("✅ Unsafe SQL result with data rows correctly rejected")
        else:
            test_results["failed"] += 1
            test_results["details"].append("❌ Unsafe SQL result with data rows incorrectly allowed")
        
        # Test 5: Safe SQL result (metadata only)
        safe_sql = {
            "row_count": 5,
            "column_count": 3,
            "columns": ["id", "name", "email"]
        }
        is_safe, reason = cls.validate_tool_result("execute_sql", safe_sql)
        if is_safe:
            test_results["passed"] += 1
            test_results["details"].append("✅ Safe SQL result (metadata only) passed")
        else:
            test_results["failed"] += 1
            test_results["details"].append(f"❌ Safe SQL result (metadata only) failed: {reason}")
        
        # Test 6: Unsafe entity search with detailed data
        unsafe_entities = {
            "entities": [
                {
                    "id": "123",
                    "name": "Test Dashboard",
                    "description": "Test description",
                    "raw_data": [{"user_id": 1, "email": "test@example.com"}]
                }
            ]
        }
        is_safe, reason = cls.validate_tool_result("search_entities", unsafe_entities)
        if not is_safe:
            test_results["passed"] += 1
            test_results["details"].append("✅ Unsafe entity search with detailed data correctly rejected")
        else:
            test_results["failed"] += 1
            test_results["details"].append("❌ Unsafe entity search with detailed data incorrectly allowed")
        
        # Test 7: Safe entity search
        safe_entities = {
            "entities": [
                {
                    "id": "123",
                    "name": "Test Dashboard",
                    "description": "Test description",
                    "type": "dashboard"
                }
            ]
        }
        is_safe, reason = cls.validate_tool_result("search_entities", safe_entities)
        if is_safe:
            test_results["passed"] += 1
            test_results["details"].append("✅ Safe entity search passed")
        else:
            test_results["failed"] += 1
            test_results["details"].append(f"❌ Safe entity search failed: {reason}")
        
        # Test 8: Test sanitization
        sanitized = cls.sanitize_result("execute_sql", unsafe_sql)
        if sanitized.get("_sanitized") and "data" not in sanitized:
            test_results["passed"] += 1
            test_results["details"].append("✅ Sanitization correctly removed unsafe data")
        else:
            test_results["failed"] += 1
            test_results["details"].append("❌ Sanitization failed to remove unsafe data")
        
        return test_results 