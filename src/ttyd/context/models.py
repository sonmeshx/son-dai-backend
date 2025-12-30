"""TTYD Context Models - Rich context for TTYD requests."""

from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Any, Dict, List, Optional

if TYPE_CHECKING:
    from src.models.sql_users import AuthenticatedUser


class TTYDScope(str, Enum):
    """Scope of the TTYD query - determines which data products are relevant."""

    TILE = "tile"  # Limit to single tile's product
    DASHBOARD = "dashboard"  # Limit to all tiles in dashboard
    ORGANIZATION = "organization"  # All products in organization (default)
    GLOBAL = "global"  # Cross-organization (admin only)


@dataclass
class ProductContext:
    """Context about a data product relevant to the query."""

    product_id: str  # Foundation product UUID
    product_name: str
    table_name: Optional[str] = None  # Sanitized table name in MDL
    relevance_score: float = 1.0  # Higher = more relevant to query
    source: str = "explicit"  # How this product was added: explicit, tile, dashboard


@dataclass
class TileContext:
    """Context about a tile the user is viewing."""

    tile_id: int
    tile_name: str
    product_id: str
    product_name: str
    metrics: List[str] = field(default_factory=list)  # Metric names on this tile
    tags: List[str] = field(default_factory=list)


@dataclass
class DashboardContext:
    """Context about a dashboard the user is viewing."""

    dashboard_id: int
    dashboard_name: str
    tiles: List[TileContext] = field(default_factory=list)

    @property
    def product_ids(self) -> List[str]:
        """Get all unique product IDs from dashboard tiles."""
        return list(set(tile.product_id for tile in self.tiles))


@dataclass
class ConversationContext:
    """Context from conversation history."""

    thread_id: Optional[int] = None
    messages: List[Dict[str, Any]] = field(default_factory=list)
    last_sql: Optional[str] = None
    last_tables: List[str] = field(default_factory=list)


@dataclass
class UserPreferences:
    """User-specific preferences for TTYD behavior."""

    preferred_time_range: Optional[str] = None  # "last_7_days", "last_month", etc.
    preferred_aggregation: Optional[str] = None  # "daily", "weekly", "monthly"
    favorite_metrics: List[str] = field(default_factory=list)
    custom_glossary: Dict[str, str] = field(default_factory=dict)
    access_token: Optional[str] = None  # For authenticated API calls


@dataclass
class TTYDContext:
    """
    Rich context for TTYD requests.

    This context object carries all relevant information about:
    - Who is asking (user, organization)
    - Where they're asking from (dashboard, tile)
    - What they've asked before (conversation history)
    - What data is relevant (products, tables)
    - How they prefer results (preferences)

    The ContextProvider enriches this from the database based on
    the initial request parameters.
    """

    # User context (required)
    user_id: int
    organization: str
    user: Optional["AuthenticatedUser"] = None  # Full authenticated user for API calls

    # Location context (optional - where user is asking from)
    dashboard: Optional[DashboardContext] = None
    tile: Optional[TileContext] = None

    # Derived context (populated by ContextProvider)
    relevant_products: List[ProductContext] = field(default_factory=list)

    # Conversation context
    conversation: ConversationContext = field(default_factory=ConversationContext)

    # User preferences
    preferences: UserPreferences = field(default_factory=UserPreferences)

    # Scope determines how broadly to search for relevant data
    scope: TTYDScope = TTYDScope.ORGANIZATION

    # Original request metadata
    request_id: Optional[str] = None

    @property
    def has_location_context(self) -> bool:
        """Check if user has tile or dashboard context."""
        return self.tile is not None or self.dashboard is not None

    @property
    def relevant_product_ids(self) -> List[str]:
        """Get all relevant product IDs for schema retrieval."""
        return [p.product_id for p in self.relevant_products]

    @property
    def primary_product_id(self) -> Optional[str]:
        """Get the most relevant product ID (from tile if available)."""
        if self.tile:
            return self.tile.product_id
        if self.relevant_products:
            # Sort by relevance and return highest
            sorted_products = sorted(
                self.relevant_products,
                key=lambda p: p.relevance_score,
                reverse=True
            )
            return sorted_products[0].product_id
        return None

    def get_boost_product_ids(self) -> List[str]:
        """
        Get product IDs that should be boosted in schema retrieval.

        Products from the current tile/dashboard should rank higher
        in vector search results.
        """
        boost_ids = []

        # Tile product gets highest boost
        if self.tile:
            boost_ids.append(self.tile.product_id)

        # Dashboard products get secondary boost
        if self.dashboard:
            for tile in self.dashboard.tiles:
                if tile.product_id not in boost_ids:
                    boost_ids.append(tile.product_id)

        return boost_ids

    def to_prompt_context(self) -> str:
        """
        Generate context string to include in LLM prompts.

        This helps the LLM understand what the user is looking at.
        """
        parts = []

        if self.tile:
            parts.append(f"User is viewing tile '{self.tile.tile_name}' "
                        f"showing data from '{self.tile.product_name}'.")
            if self.tile.metrics:
                parts.append(f"Tile displays metrics: {', '.join(self.tile.metrics)}.")

        if self.dashboard and not self.tile:
            parts.append(f"User is viewing dashboard '{self.dashboard.dashboard_name}' "
                        f"with {len(self.dashboard.tiles)} tiles.")
            product_names = [t.product_name for t in self.dashboard.tiles[:5]]
            if product_names:
                parts.append(f"Dashboard includes data from: {', '.join(product_names)}.")

        if self.conversation.last_tables:
            parts.append(f"Previous query used tables: {', '.join(self.conversation.last_tables)}.")

        return " ".join(parts) if parts else ""
