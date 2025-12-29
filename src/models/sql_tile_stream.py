"""Response models for tile streaming SSE events"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class TileStreamEvent(BaseModel):
    """Base SSE event for tile streaming"""
    type: str


class TileInfoEvent(TileStreamEvent):
    """Event containing tile metadata and product info"""
    type: str = "tile_info"
    tile_id: int
    tile_name: str
    description: Optional[str] = None
    product_name: str
    product_urn: str
    product_metadata: Optional[Dict[str, Any]] = None
    metrics_count: int
    organization_id: int


class MetricResultEvent(TileStreamEvent):
    """Event containing individual metric query results"""
    type: str = "metric_result"
    tile_id: Optional[int] = None  # For batch streaming - identifies which tile this metric belongs to
    metric_id: int
    metric_type: str  # "VALUE", "PREDICTION", "REFERENCE", "PREDICTION_METADATA"
    metric_name: str
    status: str  # "success", "error"
    value: Optional[Any] = None
    error: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None
    # Data status for VALUE metrics (determined by backend)
    # "healthy", "masked", "empty", "outdated", "error"
    data_status: Optional[str] = None
    # Last data date for outdated check
    last_date: Optional[str] = None
    # Display order for metric within tile (from MetricTile.order)
    order: Optional[int] = None


class StreamErrorEvent(TileStreamEvent):
    """Event for stream errors"""
    type: str = "error"
    message: str
    details: Optional[str] = None


class StreamDoneEvent(TileStreamEvent):
    """Event signaling stream completion"""
    type: str = "done"
    total_metrics: int
    successful_metrics: int
    failed_metrics: int
