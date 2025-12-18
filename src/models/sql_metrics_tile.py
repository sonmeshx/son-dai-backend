from typing import TYPE_CHECKING, List

from sqlmodel import Field, Relationship, SQLModel

from src.models.sql_metrics import MetricResponse
from src.models.sql_tiles import TileResponse

if TYPE_CHECKING:
    from src.models.sql_metrics import Metric
    from src.models.sql_tiles import Tile


class MetricTile(SQLModel, table=True):
    """A tile can have multiple metrics.
    A metric can be used in multiple tiles."""

    metric_id: int = Field(foreign_key="metric.id", primary_key=True)
    tile_id: int = Field(foreign_key="tile.id", primary_key=True)

    order: int = Field(default=0)
    metric: "Metric" = Relationship(back_populates="tiles")
    tile: "Tile" = Relationship(back_populates="metrics")


class MetricWithOrderResponse(MetricResponse):
    """Metric response with order field for tile context"""

    order: int


class TileWithMetricsResponse(TileResponse):
    """Model for tile response with associated metrics details"""

    metrics: List[MetricWithOrderResponse]


class MetricOrderUpdate(SQLModel):
    """Model for updating metric order in a tile"""

    metric_id: int
    order: int


class MetricOrderUpdateRequest(SQLModel):
    """Request model for updating multiple metric orders in a tile"""

    metric_orders: List[MetricOrderUpdate]


class MetricOrderResponse(SQLModel):
    """Response model for metric order update"""

    message: str
    ordered_metric_ids: List[int]
