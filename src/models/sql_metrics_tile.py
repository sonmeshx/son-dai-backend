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

    metric: "Metric" = Relationship(back_populates="tiles")
    tile: "Tile" = Relationship(back_populates="metrics")


class TileWithMetricsResponse(TileResponse):
    """Model for tile response with associated metrics details"""

    metrics: List[MetricResponse]
