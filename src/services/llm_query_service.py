import logging
from typing import List, Dict, Any, Optional, Union
import json
from datetime import datetime
from pydantic import BaseModel
from services.dashboard_service import DashboardService
from services.data_product_service import DataProductService
from models.dashboard_models import Dashboard, Tile, PopulatedDashboard
from models.data import Product
from bson import ObjectId

logger = logging.getLogger(__name__)

class LLMQueryService:
    """Service for performing semantic searches over dashboards, tiles, and data products with LLM"""
    
    def __init__(self, dashboard_service: DashboardService, data_product_service: DataProductService):
        self.dashboard_service = dashboard_service
        self.data_product_service = data_product_service
    
    async def _format_tile_data(self, tile: Tile) -> Dict[str, Any]:
        """
        Format a tile object into a dictionary for response
        
        Args:
            tile: The tile object to format
            
        Returns:
            Dictionary with formatted tile data
        """
        return {
            "id": str(tile.id),
            "name": tile.name,
            "description": tile.description,
            "product_name": tile.product_name,
            "tags": tile.tags or [],
            "organization_id": tile.organization_id,
            "config": {
                k: v for k, v in tile.config.items() 
                if k in ["table_name", "catalog", "db_schema", "time_resolution", "unit"]
            } if hasattr(tile, "config") else {}
        }
    
    async def _format_dashboard_data(self, dashboard: Dashboard) -> Dict[str, Any]:
        """
        Format a dashboard object into a dictionary for response
        
        Args:
            dashboard: The dashboard object to format
            
        Returns:
            Dictionary with formatted dashboard data
        """
        # Get tiles for this dashboard
        tiles = []
        for tile_id in dashboard.tile_ids:
            tile = await self.dashboard_service.get_tile(tile_id)
            if tile:
                tiles.append(await self._format_tile_data(tile))
        
        return {
            "id": str(dashboard.id),
            "name": dashboard.name,
            "description": dashboard.description,
            "tags": dashboard.tags or [],
            "created_at": dashboard.created_at.isoformat() if dashboard.created_at else None,
            "tiles": tiles,
            "metadata": dashboard.metadata,
            "organization_id": dashboard.organization_id
        }
    
    async def search_dashboards(self, query: str, organization_ids: Optional[List[str]] = None) -> List[Dict[str, Any]]:
        """
        Search dashboards based on a natural language query using MongoDB text search
        
        Args:
            query: Natural language query
            organization_ids: Optional list of organization IDs to filter by
            
        Returns:
            List of matching dashboard summaries
        """
        try:
            # Special case: "*" or "all" query returns all dashboards
            if query.strip() in ["*", "all", ""]:
                dashboards = await self.dashboard_service.get_all_dashboards(organization_ids)
                # Format results
                dashboard_data = [await self._format_dashboard_data(dashboard) for dashboard in dashboards]
                return sorted(dashboard_data, key=lambda d: d["name"])
            
            # Use MongoDB text search
            search_results = await self.dashboard_service.text_search_dashboards(query, organization_ids)
            
            # Format results
            dashboard_data = [await self._format_dashboard_data(dashboard) for dashboard in search_results]
            
            return dashboard_data
        
        except Exception as e:
            logger.error(f"Error searching dashboards: {e}")
            return []
    
    async def search_tiles(self, query: str, organization_ids: Optional[List [str]] = None) -> List[Dict[str, Any]]:
        """
        Search tiles based on a natural language query using MongoDB text search
        
        Args:
            query: Natural language query
            organization_ids: Optional list of organization IDs to filter by
            
        Returns:
            List of matching tile summaries
        """
        try:
            # Special case: "*" or "all" query returns all tiles
            if query.strip() in ["*", "all", ""]:
                tiles = await self.dashboard_service.get_all_tiles(organization_ids=organization_ids)
                # Format results
                tile_data = []
                for tile in tiles:
                    # Get dashboard IDs for this tile
                    dashboards = await self.dashboard_service.get_dashboards_for_tile(str(tile.id))
                    dashboard_ids = [str(dashboard.id) for dashboard in dashboards]
                    
                    tile_data.append({
                        **await self._format_tile_data(tile),
                        "dashboard_ids": dashboard_ids
                    })
                return sorted(tile_data, key=lambda t: t["name"])
            
            # Use MongoDB text search
            search_results = await self.dashboard_service.text_search_tiles(query, organization_ids)
            
            # Format results
            tile_data = []
            for tile in search_results:
                # Get dashboard IDs for this tile
                dashboards = await self.dashboard_service.get_dashboards_for_tile(str(tile.id))
                dashboard_ids = [str(dashboard.id) for dashboard in dashboards]
                
                tile_data.append({
                    **await self._format_tile_data(tile),
                    "dashboard_ids": dashboard_ids
                })
            
            return tile_data
        
        except Exception as e:
            logger.error(f"Error searching tiles: {e}")
            return []
    
    async def search_data_products(self, query: str, organization_ids: Optional[List[str]] = None) -> List[Dict[str, Any]]:
        """
        Search data products based on a natural language query using MongoDB text search
        
        Args:
            query: Natural language query
            organization_ids: Optional list of organization IDs to filter by
            
        Returns:
            List of matching data product summaries
        """
        try:
            # Special case: "*" or "all" query returns all products
            if query.strip() in ["*", "all", ""]:
                products = await self.data_product_service.get_all_products()
                
                # Filter by organization_ids if implemented for products
                if organization_ids and hasattr(Product, 'organization_id'):
                    products = [p for p in products if not p.organization_id or p.organization_id in organization_ids]
                
                # Format results
                product_data = []
                for product in products:
                    product_data.append({
                        "name": product.name,
                        "description": product.description,
                        "table_name": product.table_name,
                        "tags": product.tags or [],
                        "schema": [field.model_dump() for field in product.data_schema] if hasattr(product, "data_schema") else [],
                        "organization_id": product.organization_id if hasattr(product, "organization_id") else None
                    })
                return sorted(product_data, key=lambda p: p["name"])
            
            # Use MongoDB text search
            search_results = await self.data_product_service.text_search_products(query, organization_ids)
            
            # Format results
            product_data = []
            for product in search_results:
                product_data.append({
                    "name": product.name,
                    "description": product.description,
                    "table_name": product.table_name,
                    "tags": product.tags or [],
                    "schema": [field.model_dump() for field in product.data_schema] if hasattr(product, "data_schema") else [],
                    "organization_id": product.organization_id if hasattr(product, "organization_id") else None
                })
            
            return product_data
        
        except Exception as e:
            logger.error(f"Error searching data products: {e}")
            return [] 