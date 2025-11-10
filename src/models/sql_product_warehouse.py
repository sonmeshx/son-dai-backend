"""
Product Data Warehouse Models

Persistent storage for products, metadata, and quality scores from NATS/Foundation.
This is NOT a cache - it's the source of truth for product data in the application.

Data is synced from NATS periodically via background jobs.
API requests ONLY query this warehouse (never NATS directly).
"""

from datetime import datetime
from typing import Any, Optional

from sqlmodel import JSON, Column, Field, SQLModel

from src.models.common import TimestampMixin


class ProductWarehouse(SQLModel, TimestampMixin, table=True):
    """
    Product warehouse - persistent storage for all products

    This is the single source of truth for product data.
    All API requests query this table, never NATS.
    Background sync job updates this from NATS periodically.
    """

    __tablename__ = "product_warehouse"

    id: Optional[int] = Field(default=None, primary_key=True)

    # Product identification
    product_uuid: str = Field(
        unique=True, index=True, description="Product UUID (from Foundation)"
    )
    organization_id: str = Field(index=True, description="Foundation organization ID")

    # Core product data (from Foundation DataProductEntityWithOwner)
    product_data: Any = Field(
        sa_column=Column(JSON), description="Full product entity data as JSON"
    )

    # Metadata fields for quick access (denormalized)
    name: Optional[str] = Field(default=None, index=True, description="Product name")
    sanitized_name: Optional[str] = Field(default=None, description="Sanitized product name")
    urn: Optional[str] = Field(default=None, index=True, description="Product URN")
    description: Optional[str] = Field(default=None, description="Product description")
    owner: Optional[str] = Field(default=None, description="Product owner")
    is_active: bool = Field(default=True, index=True, description="Product active status")

    # Sync metadata
    last_synced_at: datetime = Field(
        default_factory=datetime.now,
        index=True,
        description="When this product was last synced from NATS",
    )
    sync_status: str = Field(
        default="pending",
        index=True,
        description="Sync status: pending, synced, error",
    )
    sync_error: Optional[str] = Field(
        default=None, description="Error message if sync failed"
    )


class ProductMetadataWarehouse(SQLModel, TimestampMixin, table=True):
    """
    Product metadata warehouse - persistent storage for product metadata

    Enriched product data including schema, quality, lineage, etc.
    """

    __tablename__ = "product_metadata_warehouse"

    id: Optional[int] = Field(default=None, primary_key=True)

    # Product identification
    product_uuid: str = Field(
        unique=True, index=True, description="Product UUID (from Foundation)"
    )
    organization_id: str = Field(index=True, description="Foundation organization ID")

    # Full metadata (from Foundation DPMetadataViewData)
    metadata_data: Any = Field(
        sa_column=Column(JSON), description="Full product metadata as JSON"
    )

    # Denormalized fields for quick access
    schema_data: Any = Field(
        sa_column=Column(JSON), default=None, description="Product schema"
    )
    quality: Optional[str] = Field(default=None, description="Quality level")
    rows: Optional[int] = Field(default=None, description="Number of rows")
    columns: Optional[int] = Field(default=None, description="Number of columns")
    update_frequency: Optional[str] = Field(
        default=None, description="Data update frequency"
    )

    # Sync metadata
    last_synced_at: datetime = Field(
        default_factory=datetime.now,
        index=True,
        description="When this metadata was last synced from NATS",
    )
    sync_status: str = Field(
        default="pending",
        index=True,
        description="Sync status: pending, synced, error",
    )
    sync_error: Optional[str] = Field(
        default=None, description="Error message if sync failed"
    )


class ProductQualityScoreWarehouse(SQLModel, TimestampMixin, table=True):
    """
    Product quality score warehouse - persistent storage for quality scores

    Quality scores and data quality metrics.
    """

    __tablename__ = "product_quality_score_warehouse"

    id: Optional[int] = Field(default=None, primary_key=True)

    # Product identification
    product_uuid: str = Field(
        unique=True, index=True, description="Product UUID (from Foundation)"
    )
    organization_id: str = Field(index=True, description="Foundation organization ID")

    # Quality score data
    quality_score: float = Field(description="Quality score value (0-100)")
    quality_score_percentage: Optional[float] = Field(
        default=None, description="Quality score as percentage"
    )

    # Detailed quality data
    quality_data: Any = Field(
        sa_column=Column(JSON),
        default=None,
        description="Full quality/validation data as JSON",
    )
    data_quality_scores_by_dimension: Any = Field(
        sa_column=Column(JSON),
        default=None,
        description="Quality scores broken down by dimension",
    )

    # Sync metadata
    last_synced_at: datetime = Field(
        default_factory=datetime.now,
        index=True,
        description="When this quality score was last synced from NATS",
    )
    sync_status: str = Field(
        default="pending",
        index=True,
        description="Sync status: pending, synced, error",
    )
    sync_error: Optional[str] = Field(
        default=None, description="Error message if sync failed"
    )


class ProductSyncLog(SQLModel, TimestampMixin, table=True):
    """
    Sync log - tracks all sync operations from NATS to warehouse

    Keeps history of syncs for debugging and monitoring.
    """

    __tablename__ = "product_sync_log"

    id: Optional[int] = Field(default=None, primary_key=True)

    # Sync operation details
    sync_type: str = Field(
        index=True,
        description="Type of sync: full, incremental, product, metadata, quality",
    )
    organization_id: str = Field(index=True, description="Organization synced")

    # Results
    started_at: datetime = Field(description="When sync started")
    completed_at: Optional[datetime] = Field(
        default=None, description="When sync completed"
    )
    status: str = Field(
        index=True, description="Sync status: running, success, error"
    )

    # Statistics
    products_total: int = Field(default=0, description="Total products found")
    products_created: int = Field(default=0, description="New products created")
    products_updated: int = Field(default=0, description="Existing products updated")
    products_deleted: int = Field(default=0, description="Products deleted/deactivated")
    products_failed: int = Field(default=0, description="Products that failed to sync")

    # Errors
    error_message: Optional[str] = Field(
        default=None, description="Error message if sync failed"
    )
    error_details: Any = Field(
        sa_column=Column(JSON), default=None, description="Detailed error information"
    )

    # Duration
    duration_seconds: Optional[float] = Field(
        default=None, description="How long the sync took"
    )
