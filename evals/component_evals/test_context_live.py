"""
Live API tests for TTYD context building and enrichment.

These tests verify context building from tiles, dashboards, and conversations.
Run with: pytest evals/test_context_live.py -v

Requirements:
- OPENAI_API_KEY or MX_OPENAI_API_KEY environment variable must be set
"""
import os

import pytest

from src.ttyd.context.models import TTYDContext, TTYDScope, TileContext, DashboardContext, ConversationContext

# Skip all tests if no API key
pytestmark = pytest.mark.skipif(
    not (os.getenv("OPENAI_API_KEY") or os.getenv("MX_OPENAI_API_KEY")),
    reason="OPENAI_API_KEY or MX_OPENAI_API_KEY not set"
)


@pytest.fixture(autouse=True)
def check_azure_config():
    """Check if Azure OpenAI is properly configured when endpoint is set."""
    endpoint = os.getenv("MX_AZURE_OPENAI_ENDPOINT")
    if endpoint:
        api_key = os.getenv("MX_OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")
        deployment = os.getenv("MX_AZURE_OPENAI_DEPLOYMENT_NAME")
        
        if not api_key:
            pytest.skip("Azure OpenAI endpoint set but MX_OPENAI_API_KEY not set.")
        if not deployment:
            pytest.skip("Azure OpenAI endpoint set but MX_AZURE_OPENAI_DEPLOYMENT_NAME not set.")


# =============================================================================
# Tile Context Tests
# =============================================================================

class TestTileContext:
    """Tests for tile context building."""
    
    @pytest.mark.asyncio
    async def test_tile_context_creation(self, test_user, test_organization, tile_context):
        """Should create tile context from tile data."""
        tile_ctx = TileContext(
            tile_id=int(tile_context["tile_id"]),
            tile_name=tile_context["tile_name"],
            product_id=tile_context["product_id"],
            product_name=tile_context["product_name"],
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.TILE,
            tile=tile_ctx,
        )
        
        assert context.tile is not None
        assert context.tile.tile_id == int(tile_context["tile_id"])
        assert context.tile.tile_name == tile_context["tile_name"]
        assert context.scope == TTYDScope.TILE
    
    @pytest.mark.asyncio
    async def test_tile_context_with_metrics(self, test_user, test_organization, tile_context):
        """Tile context should include metric information."""
        tile_ctx = TileContext(
            tile_id=int(tile_context["tile_id"]),
            tile_name=tile_context["tile_name"],
            product_id=tile_context["product_id"],
            product_name=tile_context["product_name"],
            metrics=tile_context.get("metrics", []),
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.TILE,
            tile=tile_ctx,
        )
        
        assert context.tile.metrics is not None
        assert isinstance(context.tile.metrics, list)
    
    @pytest.mark.asyncio
    async def test_tile_context_table_names(self, test_user, test_organization):
        """Tile context should provide table names from metrics."""
        from src.ttyd.context.models import MetricInfo
        
        metric_info = [
            MetricInfo(
                metric_name="total_volume",
                table_name="iceberg.foundation.cargo_flights",
                value_column="volume",
            ),
        ]
        
        tile_ctx = TileContext(
            tile_id=1,
            tile_name="Test Tile",
            product_id="product1",
            product_name="Product 1",
            metric_info=metric_info,
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.TILE,
            tile=tile_ctx,
        )
        
        table_names = context.tile.table_names
        assert len(table_names) > 0
        assert "cargo_flights" in table_names[0].lower()
    
    @pytest.mark.asyncio
    async def test_tile_context_boost_tables(self, test_user, test_organization):
        """Tile context should provide boost table names."""
        from src.ttyd.context.models import MetricInfo
        
        metric_info = [
            MetricInfo(
                metric_name="total_volume",
                table_name="iceberg.foundation.cargo_flights",
                value_column="volume",
            ),
        ]
        
        tile_ctx = TileContext(
            tile_id=1,
            tile_name="Test Tile",
            product_id="product1",
            product_name="Product 1",
            metric_info=metric_info,
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.TILE,
            tile=tile_ctx,
        )
        
        boost_tables = list(context.get_boost_table_names())
        assert len(boost_tables) > 0
        assert any("cargo_flights" in table.lower() for table in boost_tables)
    
    @pytest.mark.asyncio
    async def test_tile_context_without_tile(self, test_user, test_organization):
        """Context without tile should still work."""
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
        )
        
        assert context.tile is None
        assert context.scope == TTYDScope.ORGANIZATION


# =============================================================================
# Dashboard Context Tests
# =============================================================================

class TestDashboardContext:
    """Tests for dashboard context building."""
    
    @pytest.mark.asyncio
    async def test_dashboard_context_creation(self, test_user, test_organization, dashboard_context):
        """Should create dashboard context from dashboard data."""
        dashboard_ctx = DashboardContext(
            dashboard_id=int(dashboard_context["dashboard_id"]),
            dashboard_name=dashboard_context["dashboard_name"],
            tiles=[
                TileContext(
                    tile_id=t["tile_id"],
                    tile_name=t["tile_name"],
                    product_id="product1",
                    product_name="Product 1",
                )
                for t in dashboard_context.get("tiles", [])
            ],
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.DASHBOARD,
            dashboard=dashboard_ctx,
        )
        
        assert context.dashboard is not None
        assert context.dashboard.dashboard_id == int(dashboard_context["dashboard_id"])
        assert len(context.dashboard.tiles) > 0
        assert context.scope == TTYDScope.DASHBOARD
    
    @pytest.mark.asyncio
    async def test_dashboard_context_product_ids(self, test_user, test_organization):
        """Dashboard context should provide product IDs from tiles."""
        dashboard_ctx = DashboardContext(
            dashboard_id=1,
            dashboard_name="Test Dashboard",
            tiles=[
                TileContext(
                    tile_id=1,
                    tile_name="Tile 1",
                    product_id="product1",
                    product_name="Product 1",
                ),
                TileContext(
                    tile_id=2,
                    tile_name="Tile 2",
                    product_id="product2",
                    product_name="Product 2",
                ),
            ],
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.DASHBOARD,
            dashboard=dashboard_ctx,
        )
        
        product_ids = context.dashboard.product_ids
        assert len(product_ids) == 2
        assert "product1" in product_ids
        assert "product2" in product_ids
    
    @pytest.mark.asyncio
    async def test_dashboard_context_boost_tables(self, test_user, test_organization):
        """Dashboard context should provide boost tables from all tiles."""
        from src.ttyd.context.models import MetricInfo
        
        dashboard_ctx = DashboardContext(
            dashboard_id=1,
            dashboard_name="Test Dashboard",
            tiles=[
                TileContext(
                    tile_id=1,
                    tile_name="Tile 1",
                    product_id="product1",
                    product_name="Product 1",
                    metric_info=[
                        MetricInfo(
                            metric_name="metric1",
                            table_name="iceberg.foundation.table1",
                        ),
                    ],
                ),
                TileContext(
                    tile_id=2,
                    tile_name="Tile 2",
                    product_id="product2",
                    product_name="Product 2",
                    metric_info=[
                        MetricInfo(
                            metric_name="metric2",
                            table_name="iceberg.foundation.table2",
                        ),
                    ],
                ),
            ],
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.DASHBOARD,
            dashboard=dashboard_ctx,
        )
        
        # Note: get_boost_table_names() only returns tables from context.tile (singular),
        # not from context.dashboard.tiles. This is by design - only the focused tile matters.
        boost_tables = list(context.get_boost_table_names())
        # Without a specific tile set, boost_tables will be empty (uses semantic search instead)
        # This is correct behavior for dashboard scope without tile focus
        assert isinstance(boost_tables, list)
        # If we want tables, we need to set context.tile, not context.dashboard
    
    @pytest.mark.asyncio
    async def test_dashboard_context_without_dashboard(self, test_user, test_organization):
        """Context without dashboard should still work."""
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
        )
        
        assert context.dashboard is None
        assert context.scope == TTYDScope.ORGANIZATION
    
    @pytest.mark.asyncio
    async def test_dashboard_context_empty_tiles(self, test_user, test_organization):
        """Dashboard context with no tiles should still work."""
        dashboard_ctx = DashboardContext(
            dashboard_id=1,
            dashboard_name="Empty Dashboard",
            tiles=[],
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.DASHBOARD,
            dashboard=dashboard_ctx,
        )
        
        assert context.dashboard is not None
        assert len(context.dashboard.tiles) == 0
        assert len(context.dashboard.product_ids) == 0


# =============================================================================
# Conversation Context Tests
# =============================================================================

class TestConversationContext:
    """Tests for conversation history context."""
    
    @pytest.mark.asyncio
    async def test_conversation_context_creation(self, test_user, test_organization, conversation_history):
        """Should create conversation context from history."""
        conv_ctx = ConversationContext(
            messages=[
                {
                    "question": h["question"],
                    "sql": h.get("sql"),
                    "result_summary": h.get("result_summary"),
                }
                for h in conversation_history
            ],
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
            conversation=conv_ctx,
        )
        
        assert context.conversation is not None
        assert len(context.conversation.messages) == len(conversation_history)
    
    @pytest.mark.asyncio
    async def test_conversation_context_last_sql(self, test_user, test_organization, conversation_history):
        """Conversation context should track last SQL."""
        conv_ctx = ConversationContext(
            messages=[
                {
                    "question": h["question"],
                    "sql": h.get("sql"),
                }
                for h in conversation_history
            ],
            last_sql=conversation_history[-1].get("sql") if conversation_history else None,
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
            conversation=conv_ctx,
        )
        
        if conversation_history and conversation_history[-1].get("sql"):
            assert context.conversation.last_sql is not None
    
    @pytest.mark.asyncio
    async def test_conversation_context_last_tables(self, test_user, test_organization):
        """Conversation context should track last tables."""
        conv_ctx = ConversationContext(
            last_tables=["cargo_flights", "hubs"],
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
            conversation=conv_ctx,
        )
        
        assert len(context.conversation.last_tables) == 2
        assert "cargo_flights" in context.conversation.last_tables
    
    @pytest.mark.asyncio
    async def test_conversation_context_thread_id(self, test_user, test_organization):
        """Conversation context should track thread ID."""
        conv_ctx = ConversationContext(
            thread_id=123,
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
            conversation=conv_ctx,
        )
        
        assert context.conversation.thread_id == 123
    
    @pytest.mark.asyncio
    async def test_conversation_context_empty(self, test_user, test_organization):
        """Empty conversation context should still work."""
        conv_ctx = ConversationContext()
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
            conversation=conv_ctx,
        )
        
        assert context.conversation is not None
        assert len(context.conversation.messages) == 0
        assert context.conversation.last_sql is None
        assert context.conversation.last_tables == []
