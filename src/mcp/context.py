"""
MCP-like Context System for Text-to-SQL

This module provides a Model Context Protocol (MCP) inspired interface for exposing
data entities (dashboards, tiles, data products) to the LLM in a secure, filtered manner.
The context respects user security boundaries and organization access controls.
"""

from typing import List, Dict, Any, Optional, Union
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
        """Compare dashboard performance between different time periods"""
        try:
            from datetime import datetime, timedelta
            from dateutil.relativedelta import relativedelta
            
            # Get current dashboard data
            current_data = await self.get_dashboard_data(dashboard_id, True, security_ctx)
            if not current_data:
                return None
            
            # Calculate date ranges based on periods
            now = datetime.now()
            current_start, current_end = self._calculate_period_dates(now, current_period)
            comparison_start, comparison_end = self._calculate_period_dates(now, comparison_period)
            
            # For now, return a simplified comparison based on current data
            # In a full implementation, you would query historical data for the comparison period
            comparison_result = {
                "dashboard_id": dashboard_id,
                "name": current_data["name"],
                "current_period": {
                    "period": current_period.value,
                    "start_date": current_start.isoformat(),
                    "end_date": current_end.isoformat(),
                    "data": current_data
                },
                "comparison_period": {
                    "period": comparison_period.value,
                    "start_date": comparison_start.isoformat(),
                    "end_date": comparison_end.isoformat(),
                    "note": "Historical data comparison would require additional implementation"
                },
                "summary": {
                    "total_tiles": len(current_data["tiles"]),
                    "comparison_available": False,
                    "note": "This is a simplified comparison. Full historical comparison requires additional data retrieval."
                }
            }
            
            return comparison_result
            
        except Exception as e:
            logger.error(f"❌ MCPContext: Error comparing dashboard periods for {dashboard_id}: {e}")
            logger.error(f"❌ MCPContext: Error type: {type(e).__name__}")
            import traceback
            logger.error(f"❌ MCPContext: Dashboard comparison traceback: {traceback.format_exc()}")
            return None
    
    def _calculate_period_dates(self, reference_date: datetime, period):
        """Calculate start and end dates for a given period"""
        from datetime import datetime, timedelta
        
        try:
            from dateutil.relativedelta import relativedelta
        except ImportError:
            # Fallback if dateutil is not available
            def relativedelta(months=0, years=0):
                # Simple approximation for month/year calculations
                if years:
                    return timedelta(days=365 * years)
                elif months:
                    return timedelta(days=30 * months)
                else:
                    return timedelta()
        
        if period.value == "current_month":
            start = reference_date.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            try:
                end = start + relativedelta(months=1) - timedelta(days=1)
            except:
                # Fallback calculation
                if start.month == 12:
                    end = start.replace(year=start.year+1, month=1, day=1) - timedelta(days=1)
                else:
                    end = start.replace(month=start.month+1, day=1) - timedelta(days=1)
        elif period.value == "previous_month":
            try:
                start = (reference_date.replace(day=1) - relativedelta(months=1)).replace(hour=0, minute=0, second=0, microsecond=0)
            except:
                # Fallback calculation
                if reference_date.month == 1:
                    start = reference_date.replace(year=reference_date.year-1, month=12, day=1, hour=0, minute=0, second=0, microsecond=0)
                else:
                    start = reference_date.replace(month=reference_date.month-1, day=1, hour=0, minute=0, second=0, microsecond=0)
            end = reference_date.replace(day=1) - timedelta(days=1)
        elif period.value == "current_quarter":
            quarter_start_month = ((reference_date.month - 1) // 3) * 3 + 1
            start = reference_date.replace(month=quarter_start_month, day=1, hour=0, minute=0, second=0, microsecond=0)
            try:
                end = start + relativedelta(months=3) - timedelta(days=1)
            except:
                # Fallback calculation
                end_month = quarter_start_month + 2
                if end_month > 12:
                    end = start.replace(year=start.year+1, month=end_month-12, day=1) - timedelta(days=1)
                else:
                    end = start.replace(month=end_month+1, day=1) - timedelta(days=1)
        elif period.value == "previous_quarter":
            current_quarter_start = ((reference_date.month - 1) // 3) * 3 + 1
            try:
                start = (reference_date.replace(month=current_quarter_start, day=1) - relativedelta(months=3)).replace(hour=0, minute=0, second=0, microsecond=0)
            except:
                # Fallback calculation
                prev_quarter_start = current_quarter_start - 3
                if prev_quarter_start <= 0:
                    start = reference_date.replace(year=reference_date.year-1, month=prev_quarter_start+12, day=1, hour=0, minute=0, second=0, microsecond=0)
                else:
                    start = reference_date.replace(month=prev_quarter_start, day=1, hour=0, minute=0, second=0, microsecond=0)
            end = reference_date.replace(month=current_quarter_start, day=1) - timedelta(days=1)
        elif period.value == "current_year":
            start = reference_date.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
            end = reference_date.replace(month=12, day=31, hour=23, minute=59, second=59, microsecond=999999)
        elif period.value == "previous_year":
            start = reference_date.replace(year=reference_date.year-1, month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
            end = reference_date.replace(year=reference_date.year-1, month=12, day=31, hour=23, minute=59, second=59, microsecond=999999)
        elif period.value == "last_30_days":
            end = reference_date
            start = reference_date - timedelta(days=30)
        elif period.value == "last_7_days":
            end = reference_date
            start = reference_date - timedelta(days=7)
        elif period.value == "same_period_last_year":
            start = reference_date.replace(year=reference_date.year-1) - timedelta(days=30)
            end = reference_date.replace(year=reference_date.year-1)
        else:
            # Default to last 30 days
            end = reference_date
            start = reference_date - timedelta(days=30)
        
        return start, end

    async def get_dashboard_analysis(self, dashboard_id: str, use_cache: bool, security_ctx: SecurityContext) -> Optional[Dict[str, Any]]:
        """Get intelligent analysis of dashboard data with human-readable insights"""
        try:
            # Get the raw dashboard data first
            dashboard_data = await self.get_dashboard_data(dashboard_id, use_cache, security_ctx)
            if not dashboard_data:
                return None
            
            # Analyze each tile and generate insights
            tile_analyses = []
            performance_summary = {
                "excellent": 0,
                "good": 0,
                "concerning": 0,
                "critical": 0,
                "no_data": 0
            }
            
            # Track date information across all tiles
            tile_dates = []
            current_time = datetime.now()
            
            for tile in dashboard_data["tiles"]:
                tile_analysis = self._analyze_tile_performance(tile)
                tile_analyses.append(tile_analysis)
                
                # Update performance summary
                performance_summary[tile_analysis["performance_category"]] += 1
                
                # Collect date information
                if tile.get("last_updated"):
                    try:
                        tile_date = datetime.fromisoformat(tile["last_updated"].replace('Z', '+00:00'))
                        tile_dates.append({
                            "tile_name": tile["name"],
                            "date": tile_date,
                            "date_str": tile["last_updated"]
                        })
                    except:
                        pass
            
            # Generate overall dashboard insights
            total_tiles = len(dashboard_data["tiles"])
            health_score = self._calculate_dashboard_health_score(tile_analyses)
            
            # Analyze date freshness
            date_analysis = self._analyze_data_freshness(tile_dates, current_time)
            
            # Create human-readable summary
            summary_insights = self._generate_dashboard_summary_insights(
                dashboard_data, tile_analyses, performance_summary, health_score, date_analysis
            )
            
            # Identify key trends and alerts
            key_insights = self._identify_key_insights(tile_analyses, date_analysis)
            
            analysis = {
                "dashboard_id": dashboard_id,
                "name": dashboard_data["name"],
                "description": dashboard_data["description"],
                "analysis_timestamp": datetime.now().isoformat(),
                "health_score": health_score,
                "performance_summary": performance_summary,
                "data_freshness": date_analysis,
                "summary_insights": summary_insights,
                "key_insights": key_insights,
                "tile_analyses": tile_analyses,
                "recommendations": self._generate_recommendations(tile_analyses, health_score, date_analysis)
            }
            
            return analysis
            
        except Exception as e:
            logger.error(f"❌ MCPContext: Error analyzing dashboard {dashboard_id}: {e}")
            logger.error(f"❌ MCPContext: Error type: {type(e).__name__}")
            import traceback
            logger.error(f"❌ MCPContext: Dashboard analysis traceback: {traceback.format_exc()}")
            return None
    
    def _analyze_data_freshness(self, tile_dates: List[Dict[str, Any]], current_time: datetime) -> Dict[str, Any]:
        """Analyze the freshness of tile data dates"""
        if not tile_dates:
            return {
                "overall_freshness": "no_data",
                "freshness_summary": "No data timestamps available",
                "stale_tiles": [],
                "fresh_tiles": [],
                "total_tiles_with_dates": 0
            }
        
        # Sort by date to find latest and oldest
        sorted_dates = sorted(tile_dates, key=lambda x: x["date"])
        latest_date = sorted_dates[-1]["date"]
        oldest_date = sorted_dates[0]["date"]
        
        # Ensure consistent timezone handling
        from datetime import timezone
        
        # Make current_time timezone-aware if it isn't already
        if current_time.tzinfo is None:
            current_time = current_time.replace(tzinfo=timezone.utc)
        
        # Convert tile dates to timezone-aware if they aren't already
        def make_timezone_aware(dt):
            if dt.tzinfo is None:
                return dt.replace(tzinfo=timezone.utc)
            return dt
        
        latest_date = make_timezone_aware(latest_date)
        oldest_date = make_timezone_aware(oldest_date)
        
        # Calculate freshness
        latest_age_days = (current_time - latest_date).days
        oldest_age_days = (current_time - oldest_date).days
        date_range_days = (latest_date - oldest_date).days
        
        # Categorize tiles by freshness
        fresh_tiles = []
        stale_tiles = []
        
        for tile_date in tile_dates:
            tile_dt = make_timezone_aware(tile_date["date"])
            age_days = (current_time - tile_dt).days
            if age_days <= 1:
                fresh_tiles.append({
                    "name": tile_date["tile_name"],
                    "date": tile_date["date_str"],
                    "age_days": age_days
                })
            elif age_days > 7:
                stale_tiles.append({
                    "name": tile_date["tile_name"],
                    "date": tile_date["date_str"],
                    "age_days": age_days
                })
        
        # Determine overall freshness
        if latest_age_days <= 1:
            overall_freshness = "very_fresh"
        elif latest_age_days <= 3:
            overall_freshness = "fresh"
        elif latest_age_days <= 7:
            overall_freshness = "moderate"
        elif latest_age_days <= 30:
            overall_freshness = "stale"
        else:
            overall_freshness = "very_stale"
        
        # Generate summary
        if latest_age_days == 0:
            freshness_summary = f"Data is current as of today ({latest_date.strftime('%Y-%m-%d')})"
        elif latest_age_days == 1:
            freshness_summary = f"Data is from yesterday ({latest_date.strftime('%Y-%m-%d')})"
        elif latest_age_days <= 7:
            freshness_summary = f"Data is {latest_age_days} days old (latest: {latest_date.strftime('%Y-%m-%d')})"
        else:
            freshness_summary = f"Data is {latest_age_days} days old (latest: {latest_date.strftime('%Y-%m-%d')})"
        
        if date_range_days > 0:
            freshness_summary += f". Data spans {date_range_days} days (oldest: {oldest_date.strftime('%Y-%m-%d')})"
        
        return {
            "overall_freshness": overall_freshness,
            "latest_data_date": latest_date.strftime('%Y-%m-%d'),
            "oldest_data_date": oldest_date.strftime('%Y-%m-%d'),
            "latest_age_days": latest_age_days,
            "oldest_age_days": oldest_age_days,
            "freshness_summary": freshness_summary,
            "stale_tiles": stale_tiles,
            "fresh_tiles": fresh_tiles,
            "date_range_days": date_range_days,
            "total_tiles_with_dates": len(tile_dates)
        }
    
    def _analyze_tile_performance(self, tile: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze individual tile performance against reference metrics"""
        current_value = tile.get("current_value")
        reference_metrics = tile.get("reference_metrics", {})
        quality_score = tile.get("quality_score")
        error = tile.get("error")
        last_updated = tile.get("last_updated")
        
        analysis = {
            "tile_id": tile["tile_id"],
            "name": tile["name"],
            "current_value": current_value,
            "quality_score": quality_score,
            "error": error,
            "last_updated": last_updated,
            "performance_category": "no_data",
            "insights": [],
            "alerts": [],
            "reference_comparisons": []
        }
        
        # Add date-specific insights
        if last_updated:
            try:
                tile_date = datetime.fromisoformat(last_updated.replace('Z', '+00:00'))
                current_time = datetime.now()
                age_days = (current_time - tile_date).days
                
                if age_days == 0:
                    analysis["insights"].append(f"📅 Data is current as of today ({tile_date.strftime('%Y-%m-%d')})")
                elif age_days == 1:
                    analysis["insights"].append(f"📅 Data is from yesterday ({tile_date.strftime('%Y-%m-%d')})")
                elif age_days <= 7:
                    analysis["insights"].append(f"📅 Data is {age_days} days old (from {tile_date.strftime('%Y-%m-%d')})")
                elif age_days <= 30:
                    analysis["alerts"].append(f"📅 Data is {age_days} days old (from {tile_date.strftime('%Y-%m-%d')}) - may be stale")
                else:
                    analysis["alerts"].append(f"📅 Data is {age_days} days old (from {tile_date.strftime('%Y-%m-%d')}) - significantly stale")
            except:
                analysis["insights"].append(f"📅 Data timestamp: {last_updated}")
        else:
            analysis["alerts"].append("📅 No data timestamp available")
        
        # Check for errors first
        if error:
            analysis["performance_category"] = "critical"
            analysis["alerts"].append(f"Data error: {error}")
            analysis["insights"].append(f"This metric is currently experiencing data issues and needs attention.")
            return analysis
        
        # Check if we have data
        if current_value is None:
            analysis["performance_category"] = "no_data"
            analysis["insights"].append("No current data available for this metric.")
            return analysis
        
        # Analyze quality score
        if quality_score is not None:
            if quality_score < 0.5:
                analysis["alerts"].append(f"Low data quality score: {quality_score:.2f}")
                analysis["insights"].append("Data quality is below acceptable thresholds.")
            elif quality_score > 0.9:
                analysis["insights"].append("Excellent data quality.")
        
        # Analyze against reference metrics
        performance_indicators = []
        
        for ref_name, ref_data in reference_metrics.items():
            ref_value = ref_data.get("value")
            ref_type = ref_data.get("type", "").lower()
            
            if ref_value is not None and isinstance(current_value, (int, float)) and isinstance(ref_value, (int, float)):
                comparison = self._compare_values(current_value, ref_value, ref_type, ref_name)
                analysis["reference_comparisons"].append(comparison)
                performance_indicators.append(comparison["performance_impact"])
        
        # Determine overall performance category
        if performance_indicators:
            if any(p == "critical" for p in performance_indicators):
                analysis["performance_category"] = "critical"
            elif any(p == "concerning" for p in performance_indicators):
                analysis["performance_category"] = "concerning"
            elif any(p == "excellent" for p in performance_indicators):
                analysis["performance_category"] = "excellent"
            else:
                analysis["performance_category"] = "good"
        else:
            # No reference metrics to compare against
            if quality_score and quality_score > 0.8:
                analysis["performance_category"] = "good"
            else:
                analysis["performance_category"] = "concerning"
        
        # Generate insights based on comparisons
        if analysis["reference_comparisons"]:
            for comp in analysis["reference_comparisons"]:
                analysis["insights"].append(comp["insight"])
                if comp["alert"]:
                    analysis["alerts"].append(comp["alert"])
        
        return analysis
    
    def _compare_values(self, current: float, reference: float, ref_type: str, ref_name: str) -> Dict[str, Any]:
        """Compare current value against a reference value"""
        difference = current - reference
        percent_diff = (difference / reference * 100) if reference != 0 else 0
        
        comparison = {
            "reference_name": ref_name,
            "current_value": current,
            "reference_value": reference,
            "difference": difference,
            "percent_difference": percent_diff,
            "performance_impact": "good",
            "insight": "",
            "alert": None
        }
        
        # Determine if this is good or bad based on reference type and metric context
        is_positive_change = difference > 0
        
        # For cost, accident, error metrics - lower is better
        if any(keyword in ref_name.lower() for keyword in ["cost", "accident", "error", "incident", "failure", "downtime"]):
            if is_positive_change:
                if abs(percent_diff) > 20:
                    comparison["performance_impact"] = "critical"
                    comparison["alert"] = f"{ref_name} increased by {percent_diff:.1f}% - significant concern"
                    comparison["insight"] = f"Current {ref_name.lower()} of {current} is {percent_diff:.1f}% higher than the reference value of {reference}, indicating a concerning trend."
                elif abs(percent_diff) > 10:
                    comparison["performance_impact"] = "concerning"
                    comparison["insight"] = f"Current {ref_name.lower()} of {current} is {percent_diff:.1f}% above the reference value of {reference}."
                else:
                    comparison["insight"] = f"Current {ref_name.lower()} of {current} is slightly above the reference value of {reference}."
            else:
                if abs(percent_diff) > 10:
                    comparison["performance_impact"] = "excellent"
                    comparison["insight"] = f"Excellent: Current {ref_name.lower()} of {current} is {abs(percent_diff):.1f}% lower than the reference value of {reference}."
                else:
                    comparison["insight"] = f"Current {ref_name.lower()} of {current} is performing well compared to the reference value of {reference}."
        
        # For productivity, efficiency, output metrics - higher is better
        elif any(keyword in ref_name.lower() for keyword in ["productivity", "efficiency", "output", "revenue", "profit", "completion", "availability"]):
            if is_positive_change:
                if abs(percent_diff) > 10:
                    comparison["performance_impact"] = "excellent"
                    comparison["insight"] = f"Excellent: Current {ref_name.lower()} of {current} is {percent_diff:.1f}% higher than the reference value of {reference}."
                else:
                    comparison["insight"] = f"Current {ref_name.lower()} of {current} is performing well above the reference value of {reference}."
            else:
                if abs(percent_diff) > 20:
                    comparison["performance_impact"] = "critical"
                    comparison["alert"] = f"{ref_name} decreased by {abs(percent_diff):.1f}% - requires attention"
                    comparison["insight"] = f"Current {ref_name.lower()} of {current} is {abs(percent_diff):.1f}% lower than the reference value of {reference}, indicating underperformance."
                elif abs(percent_diff) > 10:
                    comparison["performance_impact"] = "concerning"
                    comparison["insight"] = f"Current {ref_name.lower()} of {current} is {abs(percent_diff):.1f}% below the reference value of {reference}."
                else:
                    comparison["insight"] = f"Current {ref_name.lower()} of {current} is slightly below the reference value of {reference}."
        
        # For neutral metrics or unknown types
        else:
            if abs(percent_diff) > 20:
                comparison["performance_impact"] = "concerning"
                comparison["insight"] = f"Current {ref_name.lower()} of {current} differs significantly ({percent_diff:.1f}%) from the reference value of {reference}."
            elif abs(percent_diff) > 10:
                comparison["insight"] = f"Current {ref_name.lower()} of {current} differs moderately ({percent_diff:.1f}%) from the reference value of {reference}."
            else:
                comparison["insight"] = f"Current {ref_name.lower()} of {current} is close to the reference value of {reference}."
        
        return comparison
    
    def _calculate_dashboard_health_score(self, tile_analyses: List[Dict[str, Any]]) -> float:
        """Calculate overall dashboard health score (0-100)"""
        if not tile_analyses:
            return 0.0
        
        score_map = {
            "excellent": 100,
            "good": 80,
            "concerning": 40,
            "critical": 10,
            "no_data": 0
        }
        
        total_score = sum(score_map.get(analysis["performance_category"], 0) for analysis in tile_analyses)
        return total_score / len(tile_analyses)
    
    def _generate_dashboard_summary_insights(self, dashboard_data: Dict[str, Any], tile_analyses: List[Dict[str, Any]], 
                                           performance_summary: Dict[str, int], health_score: float, date_analysis: Dict[str, Any]) -> List[str]:
        """Generate human-readable summary insights"""
        insights = []
        total_tiles = len(dashboard_data["tiles"])
        
        # Overall health assessment
        if health_score >= 80:
            insights.append(f"🟢 Dashboard is performing excellently with a health score of {health_score:.1f}/100.")
        elif health_score >= 60:
            insights.append(f"🟡 Dashboard is performing adequately with a health score of {health_score:.1f}/100.")
        elif health_score >= 40:
            insights.append(f"🟠 Dashboard shows concerning performance with a health score of {health_score:.1f}/100.")
        else:
            insights.append(f"🔴 Dashboard requires immediate attention with a health score of {health_score:.1f}/100.")
        
        # Performance breakdown
        if performance_summary["excellent"] > 0:
            insights.append(f"✨ {performance_summary['excellent']} metrics are performing excellently.")
        
        if performance_summary["critical"] > 0:
            insights.append(f"🚨 {performance_summary['critical']} metrics require immediate attention.")
        
        if performance_summary["concerning"] > 0:
            insights.append(f"⚠️ {performance_summary['concerning']} metrics show concerning trends.")
        
        if performance_summary["no_data"] > 0:
            insights.append(f"📊 {performance_summary['no_data']} metrics have no current data available.")
        
        # Data coverage
        data_coverage = ((total_tiles - performance_summary["no_data"]) / total_tiles * 100) if total_tiles > 0 else 0
        if data_coverage < 80:
            insights.append(f"📉 Data coverage is {data_coverage:.1f}% - consider investigating missing data sources.")
        
        # Date freshness
        insights.append(f"📅 Date freshness analysis: {date_analysis['freshness_summary']}")
        
        return insights
    
    def _identify_key_insights(self, tile_analyses: List[Dict[str, Any]], date_analysis: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Identify the most important insights and trends"""
        key_insights = []
        
        # Find tiles with critical issues
        critical_tiles = [analysis for analysis in tile_analyses if analysis["performance_category"] == "critical"]
        for tile in critical_tiles:
            key_insights.append({
                "type": "critical_alert",
                "tile_name": tile["name"],
                "message": f"Critical issue with {tile['name']}: {'; '.join(tile['alerts'])}",
                "priority": "high"
            })
        
        # Find excellent performers
        excellent_tiles = [analysis for analysis in tile_analyses if analysis["performance_category"] == "excellent"]
        if excellent_tiles:
            best_performer = max(excellent_tiles, key=lambda x: len([c for c in x["reference_comparisons"] if c["performance_impact"] == "excellent"]))
            key_insights.append({
                "type": "positive_highlight",
                "tile_name": best_performer["name"],
                "message": f"{best_performer['name']} is performing exceptionally well.",
                "priority": "medium"
            })
        
        # Find significant changes
        for analysis in tile_analyses:
            for comparison in analysis["reference_comparisons"]:
                if abs(comparison["percent_difference"]) > 25:
                    key_insights.append({
                        "type": "significant_change",
                        "tile_name": analysis["name"],
                        "message": f"{analysis['name']}: {comparison['insight']}",
                        "priority": "high" if comparison["performance_impact"] in ["critical", "concerning"] else "medium"
                    })
        
        # Sort by priority
        priority_order = {"high": 0, "medium": 1, "low": 2}
        key_insights.sort(key=lambda x: priority_order.get(x["priority"], 2))
        
        return key_insights[:10]  # Return top 10 insights
    
    def _generate_recommendations(self, tile_analyses: List[Dict[str, Any]], health_score: float, date_analysis: Dict[str, Any]) -> List[str]:
        """Generate actionable recommendations"""
        recommendations = []
        
        # Critical issues first
        critical_count = sum(1 for analysis in tile_analyses if analysis["performance_category"] == "critical")
        if critical_count > 0:
            recommendations.append(f"🚨 Immediate action required: Address {critical_count} critical metric(s) showing errors or severe underperformance.")
        
        # Data quality issues
        low_quality_tiles = [analysis for analysis in tile_analyses if analysis.get("quality_score", 1) < 0.7]
        if low_quality_tiles:
            recommendations.append(f"🔧 Improve data quality for {len(low_quality_tiles)} metric(s) with quality scores below 70%.")
        
        # Missing data
        no_data_count = sum(1 for analysis in tile_analyses if analysis["performance_category"] == "no_data")
        if no_data_count > 0:
            recommendations.append(f"📊 Investigate and restore data for {no_data_count} metric(s) with missing values.")
        
        # Performance optimization
        concerning_count = sum(1 for analysis in tile_analyses if analysis["performance_category"] == "concerning")
        if concerning_count > 0:
            recommendations.append(f"📈 Monitor and optimize {concerning_count} metric(s) showing concerning trends.")
        
        # Overall health
        if health_score < 60:
            recommendations.append("🎯 Consider a comprehensive review of dashboard metrics and data sources to improve overall performance.")
        
        # Date-specific recommendations
        if date_analysis["stale_tiles"]:
            recommendations.append(f"🔧 Consider updating data for {len(date_analysis['stale_tiles'])} tile(s) with stale data.")
        
        return recommendations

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