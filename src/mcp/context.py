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
    
    def get_entity_type(self) -> EntityType:
        return EntityType.DASHBOARD
    
    async def get_entities(self, security_ctx: SecurityContext, filters: Dict[str, Any] = None) -> List[EntityMetadata]:
        """Get dashboards accessible to the user"""
        try:
            logger.info(f"🔍 DashboardProvider: Getting entities for user {security_ctx.user_id}")
            logger.info(f"🔍 DashboardProvider: User organizations: {security_ctx.organization_ids}")
            
            # Build query for user's organizations
            query = None
            for org_id in security_ctx.organization_ids:
                if query is None:
                    query = (Dashboard.organization_id == org_id)
                else:
                    query = query | (Dashboard.organization_id == org_id)
            
            # Add public dashboards
            if query is not None:
                query = query | (Dashboard.is_public == True)
            else:
                query = (Dashboard.is_public == True)
            
            logger.info(f"🔍 DashboardProvider: Executing MongoDB query...")
            dashboards = await engine.find(Dashboard, query)
            logger.info(f"🔍 DashboardProvider: Found {len(dashboards)} dashboards from MongoDB")
            
            entities = []
            for dashboard in dashboards:
                logger.info(f"🔍 DashboardProvider: Processing dashboard {dashboard.name} (org: {dashboard.organization_id}, public: {getattr(dashboard, 'is_public', False)})")
                
                # Check if user has access
                has_access = (
                    getattr(dashboard, 'is_public', False) or 
                    dashboard.organization_id in security_ctx.organization_ids
                )
                
                logger.info(f"🔍 DashboardProvider: Access check for {dashboard.name}: {has_access}")
                
                if has_access:
                    permissions = [PermissionLevel.READ]
                    if dashboard.organization_id in security_ctx.organization_ids:
                        permissions.append(PermissionLevel.WRITE)
                    
                    entities.append(EntityMetadata(
                        id=str(dashboard.id),
                        name=dashboard.name,
                        entity_type=EntityType.DASHBOARD,
                        description=dashboard.description,
                        organization_id=dashboard.organization_id,
                        tags=dashboard.tags or [],
                        created_at=dashboard.created_at,
                        updated_at=dashboard.updated_at,
                        permissions=permissions
                    ))
            
            logger.info(f"✅ DashboardProvider: Returning {len(entities)} accessible entities")
            return entities
        except Exception as e:
            logger.error(f"❌ DashboardProvider: Error getting dashboards: {e}")
            logger.error(f"❌ DashboardProvider: Error type: {type(e).__name__}")
            import traceback
            logger.error(f"❌ DashboardProvider: Full traceback: {traceback.format_exc()}")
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
    
    def get_entity_type(self) -> EntityType:
        return EntityType.TILE
    
    async def get_entities(self, security_ctx: SecurityContext, filters: Dict[str, Any] = None) -> List[EntityMetadata]:
        """Get tiles accessible to the user"""
        try:
            # Build query for user's organizations
            query = None
            for org_id in security_ctx.organization_ids:
                if query is None:
                    query = (Tile.organization_id == org_id)
                else:
                    query = query | (Tile.organization_id == org_id)
            
            # Also include tiles without organization_id (legacy/public tiles)
            if query is not None:
                query = query | (Tile.organization_id == None)
            else:
                query = (Tile.organization_id == None)
            
            tiles = await engine.find(Tile, query)
            
            entities = []
            for tile in tiles:
                # Check if user has access
                has_access = (
                    tile.organization_id is None or 
                    tile.organization_id in security_ctx.organization_ids
                )
                
                if has_access:
                    permissions = [PermissionLevel.READ]
                    if tile.organization_id in security_ctx.organization_ids:
                        permissions.append(PermissionLevel.WRITE)
                    
                    entities.append(EntityMetadata(
                        id=str(tile.id),
                        name=tile.name,
                        entity_type=EntityType.TILE,
                        description=tile.description,
                        organization_id=tile.organization_id,
                        tags=tile.tags or [],
                        created_at=tile.created_at,
                        updated_at=tile.updated_at,
                        permissions=permissions
                    ))
            
            return entities
        except Exception as e:
            logger.error(f"❌ TileProvider: Error getting tiles: {e}")
            logger.error(f"❌ TileProvider: Error type: {type(e).__name__}")
            import traceback
            logger.error(f"❌ TileProvider: Tiles retrieval traceback: {traceback.format_exc()}")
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
            raise
        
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
        """Search for entities across all providers"""
        logger.info(f"🔍 MCPContext: search_entities called with types={entity_types}, query='{query}'")
        
        if entity_types is None:
            entity_types = list(EntityType)
        
        logger.info(f"🔍 MCPContext: Searching entity types: {[et.value for et in entity_types]}")
        
        all_entities = []
        for entity_type in entity_types:
            if entity_type in self.providers:
                logger.info(f"🔍 MCPContext: Getting entities from {entity_type.value} provider...")
                entities = await self.providers[entity_type].get_entities(security_ctx, filters)
                logger.info(f"🔍 MCPContext: Got {len(entities)} entities from {entity_type.value} provider")
                
                # Apply text search if query provided
                if query:
                    query_lower = query.lower()
                    logger.info(f"🔍 MCPContext: Applying text filter with query '{query_lower}'")
                    original_count = len(entities)
                    entities = [
                        e for e in entities 
                        if (query_lower in e.name.lower() or 
                            (e.description and query_lower in e.description.lower()) or
                            any(query_lower in tag.lower() for tag in e.tags))
                    ]
                    logger.info(f"🔍 MCPContext: Text filter reduced {original_count} to {len(entities)} entities")
                
                all_entities.extend(entities)
            else:
                logger.warning(f"⚠️ MCPContext: No provider found for entity type {entity_type.value}")
        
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
    
    async def get_context_summary(self, security_ctx: SecurityContext) -> Dict[str, Any]:
        """Get a summary of available context for the user"""
        summary = {
            "user_id": security_ctx.user_id,
            "organization_count": len(security_ctx.organization_ids),
            "entity_counts": {},
            "available_entities": []
        }
        
        for entity_type in EntityType:
            if entity_type in self.providers:
                entities = await self.providers[entity_type].get_entities(security_ctx)
                summary["entity_counts"][entity_type.value] = len(entities)
                
                # Add sample entities for context
                sample_entities = entities[:5]  # First 5 entities
                for entity in sample_entities:
                    summary["available_entities"].append({
                        "id": entity.id,
                        "name": entity.name,
                        "type": entity.entity_type.value,
                        "description": entity.description
                    })
        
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
                    "tile_id": str(tile_data.tile.id),
                    "name": tile_data.tile.name,
                    "description": tile_data.tile.description,
                    "current_value": tile_data.current_value,
                    "quality_score": tile_data.quality_score,
                    "error": tile_data.error,
                    "last_updated": tile_data.last_updated.isoformat() if tile_data.last_updated else None,
                    "reference_metrics": {}
                }
                
                # Add reference metrics if available
                if hasattr(tile_data, 'reference_metrics') and tile_data.reference_metrics:
                    for metric_name, metric_value in tile_data.reference_metrics.items():
                        if hasattr(metric_value, 'value'):
                            tile_info["reference_metrics"][metric_name] = {
                                "value": metric_value.value,
                                "change_direction": metric_value.change_direction.value if hasattr(metric_value, 'change_direction') else None,
                                "percentage_change": getattr(metric_value, 'percentage_change', None)
                            }
                        else:
                            tile_info["reference_metrics"][metric_name] = metric_value
                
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
                "current_value": tile_data.current_value,
                "quality_score": tile_data.quality_score,
                "error": tile_data.error,
                "last_updated": tile_data.last_updated.isoformat() if tile_data.last_updated else None,
                "reference_metrics": {}
            }
            
            # Add reference metrics if available
            if hasattr(tile_data, 'reference_metrics') and tile_data.reference_metrics:
                for metric_name, metric_value in tile_data.reference_metrics.items():
                    if hasattr(metric_value, 'value'):
                        result["reference_metrics"][metric_name] = {
                            "value": metric_value.value,
                            "change_direction": metric_value.change_direction.value if hasattr(metric_value, 'change_direction') else None,
                            "percentage_change": getattr(metric_value, 'percentage_change', None)
                        }
                    else:
                        result["reference_metrics"][metric_name] = metric_value
            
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