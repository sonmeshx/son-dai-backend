"""Dashboard/Tile Retriever Service - Semantic search for dashboard and tile metadata"""
import logging
from dataclasses import dataclass
from typing import List, Optional, Dict, Any

from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchValue
from openai import AsyncOpenAI

from src.config import config
from src.ttyd.services.dashboard_tile_indexer import DASHBOARD_TILE_COLLECTION

logger = logging.getLogger(__name__)


@dataclass
class DashboardMatch:
    """A matched dashboard from semantic search"""
    dashboard_id: int
    dashboard_name: str
    tile_count: int
    products: List[str]
    score: float
    content: str


@dataclass
class TileMatch:
    """A matched tile from semantic search"""
    tile_id: int
    tile_name: str
    dashboard_id: int
    dashboard_name: str
    product_id: str
    product_name: str
    tags: List[str]
    score: float
    content: str


@dataclass
class ContextSearchResult:
    """Result of a context-aware search"""
    dashboards: List[DashboardMatch]
    tiles: List[TileMatch]
    query: str
    has_results: bool

    @property
    def best_dashboard(self) -> Optional[DashboardMatch]:
        """Get the highest-scoring dashboard match"""
        return self.dashboards[0] if self.dashboards else None

    @property
    def best_tile(self) -> Optional[TileMatch]:
        """Get the highest-scoring tile match"""
        return self.tiles[0] if self.tiles else None

    def to_context_string(self) -> str:
        """Convert search results to context string for LLM prompts"""
        parts = []

        if self.dashboards:
            parts.append("Relevant Dashboards:")
            for d in self.dashboards[:3]:
                parts.append(f"  - {d.dashboard_name} ({d.tile_count} tiles)")
                if d.products:
                    parts.append(f"    Products: {', '.join(d.products[:5])}")

        if self.tiles:
            parts.append("\nRelevant Tiles:")
            for t in self.tiles[:5]:
                parts.append(f"  - {t.tile_name} (in {t.dashboard_name})")
                parts.append(f"    Data Product: {t.product_name}")
                if t.tags:
                    parts.append(f"    Tags: {', '.join(t.tags[:5])}")

        return "\n".join(parts) if parts else "No relevant dashboards or tiles found."


class DashboardTileRetriever:
    """Retrieve dashboard and tile metadata using semantic search"""

    def __init__(self, qdrant_client: QdrantClient, openai_client: AsyncOpenAI):
        self.qdrant = qdrant_client
        self.openai = openai_client
        self.collection_name = DASHBOARD_TILE_COLLECTION

    async def search(
        self,
        query: str,
        organization: str,
        search_type: Optional[str] = None,
        limit: int = 5,
        score_threshold: float = 0.3,
    ) -> ContextSearchResult:
        """
        Search for relevant dashboards and tiles.

        Args:
            query: The user's question or search query
            organization: Organization to search within
            search_type: Optional filter - "DASHBOARD", "TILE", or None for both
            limit: Maximum results per type
            score_threshold: Minimum similarity score

        Returns:
            ContextSearchResult with matched dashboards and tiles
        """
        # Check if collection exists
        if not self._collection_exists():
            logger.warning(f"Collection {self.collection_name} does not exist")
            return ContextSearchResult(
                dashboards=[], tiles=[], query=query, has_results=False
            )

        # Embed query
        query_vector = await self._embed_query(query)

        # Build filter
        filter_conditions = [
            FieldCondition(key="organization", match=MatchValue(value=organization))
        ]
        if search_type:
            filter_conditions.append(
                FieldCondition(key="type", match=MatchValue(value=search_type))
            )

        # Search
        results = self.qdrant.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            query_filter=Filter(must=filter_conditions),
            limit=limit * 2,  # Fetch extra to split between types
            score_threshold=score_threshold,
        ).points

        # Parse results
        dashboards = []
        tiles = []

        for result in results:
            payload = result.payload
            result_type = payload.get("type")

            if result_type == "DASHBOARD":
                dashboards.append(DashboardMatch(
                    dashboard_id=payload.get("dashboard_id"),
                    dashboard_name=payload.get("dashboard_name", ""),
                    tile_count=payload.get("tile_count", 0),
                    products=payload.get("products", []),
                    score=result.score,
                    content=payload.get("content", ""),
                ))
            elif result_type == "TILE":
                tiles.append(TileMatch(
                    tile_id=payload.get("tile_id"),
                    tile_name=payload.get("tile_name", ""),
                    dashboard_id=payload.get("dashboard_id"),
                    dashboard_name=payload.get("dashboard_name", ""),
                    product_id=payload.get("product_id", ""),
                    product_name=payload.get("product_name", ""),
                    tags=payload.get("tags", []),
                    score=result.score,
                    content=payload.get("content", ""),
                ))

        # Limit to requested amount
        dashboards = dashboards[:limit]
        tiles = tiles[:limit]

        logger.info(
            f"Dashboard/tile search: query='{query[:50]}...', "
            f"found {len(dashboards)} dashboards, {len(tiles)} tiles"
        )

        return ContextSearchResult(
            dashboards=dashboards,
            tiles=tiles,
            query=query,
            has_results=bool(dashboards or tiles),
        )

    async def find_dashboard_by_name(
        self, name: str, organization: str
    ) -> Optional[DashboardMatch]:
        """Find a dashboard by name (semantic match)"""
        result = await self.search(
            query=f"dashboard {name}",
            organization=organization,
            search_type="DASHBOARD",
            limit=1,
            score_threshold=0.5,
        )
        return result.best_dashboard

    async def find_tile_by_name(
        self, name: str, organization: str
    ) -> Optional[TileMatch]:
        """Find a tile by name (semantic match)"""
        result = await self.search(
            query=f"tile {name}",
            organization=organization,
            search_type="TILE",
            limit=1,
            score_threshold=0.5,
        )
        return result.best_tile

    async def find_tiles_by_product(
        self, product_name: str, organization: str, limit: int = 10
    ) -> List[TileMatch]:
        """Find all tiles using a specific product"""
        result = await self.search(
            query=f"tiles using {product_name} data product",
            organization=organization,
            search_type="TILE",
            limit=limit,
            score_threshold=0.3,
        )
        # Filter to only tiles with matching product
        return [
            t for t in result.tiles
            if product_name.lower() in t.product_name.lower()
        ]

    async def find_dashboards_with_metrics(
        self, metric_keywords: List[str], organization: str, limit: int = 5
    ) -> List[DashboardMatch]:
        """Find dashboards containing specific metrics"""
        query = f"dashboards with metrics: {', '.join(metric_keywords)}"
        result = await self.search(
            query=query,
            organization=organization,
            search_type="DASHBOARD",
            limit=limit,
            score_threshold=0.25,
        )
        return result.dashboards

    async def get_dashboard_tiles(
        self, dashboard_id: int, organization: str
    ) -> List[TileMatch]:
        """Get all tiles for a specific dashboard"""
        # Direct filter without vector search
        if not self._collection_exists():
            return []

        results = self.qdrant.scroll(
            collection_name=self.collection_name,
            scroll_filter=Filter(
                must=[
                    FieldCondition(
                        key="organization", match=MatchValue(value=organization)
                    ),
                    FieldCondition(key="type", match=MatchValue(value="TILE")),
                    FieldCondition(
                        key="dashboard_id", match=MatchValue(value=dashboard_id)
                    ),
                ]
            ),
            limit=100,
        )[0]

        return [
            TileMatch(
                tile_id=r.payload.get("tile_id"),
                tile_name=r.payload.get("tile_name", ""),
                dashboard_id=r.payload.get("dashboard_id"),
                dashboard_name=r.payload.get("dashboard_name", ""),
                product_id=r.payload.get("product_id", ""),
                product_name=r.payload.get("product_name", ""),
                tags=r.payload.get("tags", []),
                score=1.0,
                content=r.payload.get("content", ""),
            )
            for r in results
        ]

    async def list_all_dashboards(
        self, organization: str, limit: int = 50
    ) -> List[DashboardMatch]:
        """
        List all dashboards for an organization (no semantic search).

        Use this for general "what dashboards do we have?" questions.
        """
        if not self._collection_exists():
            return []

        results = self.qdrant.scroll(
            collection_name=self.collection_name,
            scroll_filter=Filter(
                must=[
                    FieldCondition(
                        key="organization", match=MatchValue(value=organization)
                    ),
                    FieldCondition(key="type", match=MatchValue(value="DASHBOARD")),
                ]
            ),
            limit=limit,
        )[0]

        dashboards = [
            DashboardMatch(
                dashboard_id=r.payload.get("dashboard_id"),
                dashboard_name=r.payload.get("dashboard_name", ""),
                tile_count=r.payload.get("tile_count", 0),
                products=r.payload.get("products", []),
                score=1.0,
                content=r.payload.get("content", ""),
            )
            for r in results
        ]

        logger.info(f"Listed {len(dashboards)} dashboards for organization {organization}")
        return dashboards

    def _collection_exists(self) -> bool:
        """Check if the dashboard_tiles collection exists"""
        try:
            collections = self.qdrant.get_collections().collections
            return any(c.name == self.collection_name for c in collections)
        except Exception:
            return False

    async def _embed_query(self, text: str) -> List[float]:
        """Generate embedding for query text"""
        embedding_model = (
            config.azure_openai_embedding_deployment_name
            or config.openai_embedding_model
        )

        response = await self.openai.embeddings.create(
            model=embedding_model, input=text
        )
        return response.data[0].embedding
