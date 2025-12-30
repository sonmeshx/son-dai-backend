"""Dashboard/Tile Indexer Service - Index dashboard and tile metadata into Qdrant for RAG"""
import logging
from typing import List, Dict, Any
from uuid import uuid4

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    PointStruct,
    Filter,
    FieldCondition,
    MatchValue,
)
from openai import AsyncOpenAI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.models.sql_dashboards import Dashboard
from src.models.sql_dashboards_tiles import DashboardTile
from src.models.sql_tiles import Tile
from src.models.sql_metrics_tile import MetricTile
from src.models.sql_metrics import Metric
from src.models.sql_organisations import Organization
from src.config import config

logger = logging.getLogger(__name__)

# Separate collection for dashboard/tile metadata
DASHBOARD_TILE_COLLECTION = "dashboard_tiles"


class DashboardTileIndexer:
    """Index dashboard and tile metadata into Qdrant for semantic search"""

    def __init__(
        self,
        session: AsyncSession,
        qdrant_client: QdrantClient,
        openai_client: AsyncOpenAI,
    ):
        self.session = session
        self.qdrant = qdrant_client
        self.openai = openai_client
        self.collection_name = DASHBOARD_TILE_COLLECTION

    async def index_organization(self, organization: str):
        """Index all dashboards and tiles for an organization"""
        logger.info(f"Starting dashboard/tile indexing for organization: {organization}")

        # Ensure collection exists
        self._ensure_collection()

        # Clear existing data for organization
        self._clear_organization_data(organization)

        # Fetch all dashboards with tiles
        dashboards = await self._fetch_dashboards(organization)
        logger.info(f"Found {len(dashboards)} dashboards to index")

        # Generate chunks for dashboards and tiles
        chunks = []
        for dashboard in dashboards:
            dashboard_chunks = self._chunk_dashboard(dashboard, organization)
            chunks.extend(dashboard_chunks)

        logger.info(f"Generated {len(chunks)} chunks from dashboards/tiles")

        # Embed and index in batches
        batch_size = 10
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i : i + batch_size]
            await self._index_batch(batch)

        logger.info(f"Successfully indexed {len(chunks)} dashboard/tile chunks")

    def _ensure_collection(self):
        """Create Qdrant collection if it doesn't exist"""
        collections = self.qdrant.get_collections().collections
        collection_names = [c.name for c in collections]

        if self.collection_name not in collection_names:
            logger.info(f"Creating Qdrant collection: {self.collection_name}")
            self.qdrant.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(size=3072, distance=Distance.COSINE),
            )

    def _clear_organization_data(self, organization: str):
        """Delete existing vectors for organization"""
        try:
            self.qdrant.delete(
                collection_name=self.collection_name,
                points_selector=Filter(
                    must=[
                        FieldCondition(
                            key="organization", match=MatchValue(value=organization)
                        )
                    ]
                ),
            )
            logger.info(f"Cleared existing dashboard/tile data for organization: {organization}")
        except Exception as e:
            logger.warning(f"Could not clear existing data: {e}")

    async def _fetch_dashboards(self, organization: str) -> List[Dashboard]:
        """Fetch all dashboards with tiles for organization"""
        # Look up organization by name to get its ID
        org_stmt = select(Organization).where(Organization.name == organization)
        org_result = await self.session.execute(org_stmt)
        org = org_result.scalar_one_or_none()

        if not org:
            logger.warning(f"Organization '{organization}' not found")
            return []

        stmt = (
            select(Dashboard)
            .where(Dashboard.organization_id == org.id)
            .options(
                selectinload(Dashboard.tiles)
                .selectinload(DashboardTile.tile)
                .selectinload(Tile.metrics)
                .selectinload(MetricTile.metric)
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    def _chunk_dashboard(
        self, dashboard: Dashboard, organization: str
    ) -> List[Dict[str, Any]]:
        """Generate indexable chunks for a dashboard, tiles, and metrics"""
        chunks = []

        # Collect tile info for dashboard description
        tile_names = []
        tile_products = set()
        all_metrics = []

        for dashboard_tile in dashboard.tiles:
            tile = dashboard_tile.tile
            if tile:
                tile_names.append(tile.name)
                if tile.product_name:
                    tile_products.add(tile.product_name)

                # Collect metrics from this tile
                if hasattr(tile, 'metrics') and tile.metrics:
                    for metric_tile in tile.metrics:
                        if hasattr(metric_tile, 'metric') and metric_tile.metric:
                            all_metrics.append((metric_tile.metric, tile))

        # Chunk 1: Dashboard overview
        dashboard_content = self._build_dashboard_content(
            dashboard, tile_names, list(tile_products)
        )
        chunks.append({
            "content": dashboard_content,
            "metadata": {
                "type": "DASHBOARD",
                "organization": organization,
                "dashboard_id": dashboard.id,
                "dashboard_name": dashboard.name,
                "tile_count": len(tile_names),
                "products": list(tile_products),
            },
        })

        # Chunk 2+: Individual tiles with their metrics
        for dashboard_tile in dashboard.tiles:
            tile = dashboard_tile.tile
            if tile:
                # Get metric names for this tile
                metric_names = []
                if hasattr(tile, 'metrics') and tile.metrics:
                    for metric_tile in tile.metrics:
                        if hasattr(metric_tile, 'metric') and metric_tile.metric:
                            metric_names.append(metric_tile.metric.name)

                tile_content = self._build_tile_content(tile, dashboard.name, metric_names)
                chunks.append({
                    "content": tile_content,
                    "metadata": {
                        "type": "TILE",
                        "organization": organization,
                        "tile_id": tile.id,
                        "tile_name": tile.name,
                        "dashboard_id": dashboard.id,
                        "dashboard_name": dashboard.name,
                        "product_id": tile.product_id,
                        "product_name": tile.product_name,
                        "tags": tile.tags or [],
                        "metric_names": metric_names,
                    },
                })

        # Chunk 3+: Individual metrics (for detailed metric questions)
        seen_metrics = set()
        for metric, tile in all_metrics:
            if metric.id in seen_metrics:
                continue
            seen_metrics.add(metric.id)

            metric_content = self._build_metric_content(metric, tile, dashboard.name)
            chunks.append({
                "content": metric_content,
                "metadata": {
                    "type": "METRIC",
                    "organization": organization,
                    "metric_id": metric.id,
                    "metric_name": metric.name,
                    "metric_type": metric.type,
                    "tile_id": tile.id,
                    "tile_name": tile.name,
                    "dashboard_id": dashboard.id,
                    "dashboard_name": dashboard.name,
                    "product_id": tile.product_id,
                    "product_name": tile.product_name,
                    "sql_template": metric.sql_query_template,
                },
            })

        return chunks

    def _build_dashboard_content(
        self,
        dashboard: Dashboard,
        tile_names: List[str],
        products: List[str],
    ) -> str:
        """Build searchable content for a dashboard"""
        parts = [
            f"Dashboard: {dashboard.name}",
        ]

        if dashboard.description:
            parts.append(f"Description: {dashboard.description}")

        if tile_names:
            parts.append(f"Contains tiles: {', '.join(tile_names)}")

        if products:
            parts.append(f"Data products: {', '.join(products)}")

        # Add semantic hints for better search
        parts.append(
            "Can answer questions about: what dashboards exist, "
            "dashboard contents, dashboard overview, which tiles are in this dashboard"
        )

        return "\n".join(parts)

    def _build_tile_content(
        self, tile: Tile, dashboard_name: str, metric_names: List[str] = None
    ) -> str:
        """Build searchable content for a tile"""
        parts = [
            f"Tile: {tile.name}",
            f"Dashboard: {dashboard_name}",
        ]

        if tile.product_name:
            parts.append(f"Data Product: {tile.product_name}")

        if tile.description:
            parts.append(f"Description: {tile.description}")

        if metric_names:
            parts.append(f"Metrics: {', '.join(metric_names)}")

        if tile.tags:
            parts.append(f"Tags: {', '.join(tile.tags)}")

        # Add semantic hints
        parts.append(
            "Can answer questions about: what this tile shows, "
            "tile data, what is displayed on this tile, tile metrics"
        )

        return "\n".join(parts)

    def _build_metric_content(
        self, metric: Metric, tile: Tile, dashboard_name: str
    ) -> str:
        """Build searchable content for a metric"""
        parts = [
            f"Metric: {metric.name}",
            f"Type: {metric.type}",
            f"Tile: {tile.name}",
            f"Dashboard: {dashboard_name}",
        ]

        if tile.product_name:
            parts.append(f"Data Product: {tile.product_name}")

        # Include SQL template info for understanding how metric is calculated
        if metric.sql_query_template:
            parts.append(f"Calculation Method: {metric.sql_query_template}")

        # Include parameter info if available
        if metric.parameters:
            params = metric.parameters
            if params.get("aggregation"):
                parts.append(f"Aggregation: {params.get('aggregation')}")
            if params.get("value_column"):
                parts.append(f"Value Column: {params.get('value_column')}")
            if params.get("table_name"):
                parts.append(f"Source Table: {params.get('table_name')}")

        # Add semantic hints
        parts.append(
            "Can answer questions about: how this metric is calculated, "
            "metric definition, what data this metric uses, metric formula"
        )

        return "\n".join(parts)

    async def _index_batch(self, batch: List[Dict[str, Any]]):
        """Embed and index a batch of chunks"""
        texts = [chunk["content"] for chunk in batch]

        # Use Azure embedding deployment if configured
        embedding_model = (
            config.azure_openai_embedding_deployment_name
            or config.openai_embedding_model
        )

        # Generate embeddings
        response = await self.openai.embeddings.create(
            model=embedding_model, input=texts
        )

        # Build Qdrant points
        points = []
        for i, chunk in enumerate(batch):
            embedding = response.data[i].embedding

            point = PointStruct(
                id=str(uuid4()),
                vector=embedding,
                payload={"content": chunk["content"], **chunk["metadata"]},
            )
            points.append(point)

        # Upload to Qdrant
        self.qdrant.upsert(collection_name=self.collection_name, points=points)

    async def index_single_dashboard(self, dashboard_id: int, organization: str):
        """Index or re-index a single dashboard"""
        # Fetch the dashboard
        stmt = (
            select(Dashboard)
            .where(Dashboard.id == dashboard_id)
            .options(
                selectinload(Dashboard.tiles).selectinload(DashboardTile.tile)
            )
        )
        result = await self.session.execute(stmt)
        dashboard = result.scalar_one_or_none()

        if not dashboard:
            logger.warning(f"Dashboard {dashboard_id} not found")
            return

        # Delete existing chunks for this dashboard
        try:
            self.qdrant.delete(
                collection_name=self.collection_name,
                points_selector=Filter(
                    must=[
                        FieldCondition(
                            key="dashboard_id", match=MatchValue(value=dashboard_id)
                        )
                    ]
                ),
            )
        except Exception as e:
            logger.warning(f"Could not delete existing dashboard chunks: {e}")

        # Re-index
        chunks = self._chunk_dashboard(dashboard, organization)
        if chunks:
            await self._index_batch(chunks)
            logger.info(f"Re-indexed dashboard {dashboard_id} with {len(chunks)} chunks")
