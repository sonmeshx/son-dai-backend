"""
Shared NATS Models

This module defines the request and response models used for
NATS-based communication between services.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from foundation.models.dataproductentitywithowner import DataProductEntityWithOwner
from foundation.models.dpmetadataviewdata import DPMetadataViewData
from foundation.types import UNSET
from pydantic import BaseModel


class QueryRequest(BaseModel):
    """Request model for SQL query execution via NATS"""

    task_id: str
    user_id: int
    sql_query: str
    organization_id: str = "root"  # Default organization
    callback_topic: str  # Topic to send response to
    access_token: str  # Access token for Foundation API authentication


class QueryResponse(BaseModel):
    """Response model for SQL query execution results"""

    task_id: str
    user_id: int
    status: str  # "success" or "error"
    data: Optional[Any] = None  # Query result data
    error_message: Optional[str] = None  # Error message if status is "error"


class ProductsRequest(BaseModel):
    """Request model for products retrieval via NATS"""

    task_id: str
    user_id: int
    organization_id: str = "root"  # Default organization
    callback_topic: str  # Topic to send response to
    access_token: str  # Access token for Foundation API authentication


class ProductsResponse(BaseModel):
    """Response model for products retrieval results"""

    task_id: str
    user_id: int
    status: str  # "success" or "error"
    data: Optional[List[DataProductEntityWithOwner]] = None  # Products data
    error_message: Optional[str] = None  # Error message if status is "error"


class ProductMetadataRequest(BaseModel):
    """Request model for product metadata retrieval via NATS"""

    task_id: str
    user_id: int
    product_uuid: str
    organization_id: str = "root"  # Default organization
    callback_topic: str  # Topic to send response to
    access_token: str  # Access token for Foundation API authentication


class ProductMetadata(BaseModel):
    """Product metadata interface based on DPMetadataViewData"""

    identifier: str
    sanitized_name: str
    created: datetime
    last_updated: datetime
    is_active: bool
    tags: List[Any]
    name: Optional[str] = None
    description: Optional[str] = None
    owner: Optional[str] = None
    update_frequency: Optional[str] = None
    quality: Optional[str] = None
    schema_data: Optional[List[Dict[str, Any]]] = None  # Schema data
    relates_to: Optional[List[Any]] = None
    lineage: Optional[Dict[str, Any]] = None
    rows: Optional[int] = None
    columns: Optional[int] = None
    urn: Optional[str] = None
    data_profiling: Optional[Dict[str, Any]] = None
    data_quality: Optional[List[Dict[str, Any]]] = None
    data_quality_score: Optional[float] = None
    data_quality_scores_by_dimension: Optional[Dict[str, float]] = None
    consumers: Optional[List[Dict[str, Any]]] = None
    label: Optional[str] = None
    state: Optional[str] = None
    host_mesh_id: Optional[int] = None

    @classmethod
    def from_dp_metadata_view_data(
        cls, dp_data: DPMetadataViewData
    ) -> "ProductMetadata":
        """Create ProductMetadata from DPMetadataViewData"""

        def get_value_or_none(value):
            """Convert UNSET values to None"""
            return None if value == UNSET else value

        return cls(
            identifier=dp_data.identifier,
            sanitized_name=dp_data.sanitized_name,
            created=dp_data.created,
            last_updated=dp_data.last_updated,
            is_active=dp_data.is_active,
            tags=dp_data.tags,
            name=get_value_or_none(dp_data.name),
            description=get_value_or_none(dp_data.description),
            owner=get_value_or_none(dp_data.owner),
            update_frequency=get_value_or_none(dp_data.update_frequency),
            quality=get_value_or_none(dp_data.quality),
            schema_data=get_value_or_none(dp_data.schema_),
            relates_to=get_value_or_none(dp_data.relates_to),
            lineage=get_value_or_none(dp_data.lineage),
            rows=get_value_or_none(dp_data.rows),
            columns=get_value_or_none(dp_data.columns),
            urn=get_value_or_none(dp_data.urn),
            data_profiling=get_value_or_none(dp_data.data_profiling),
            data_quality=get_value_or_none(dp_data.data_quality),
            data_quality_score=get_value_or_none(dp_data.data_quality_score),
            data_quality_scores_by_dimension=get_value_or_none(
                dp_data.data_quality_scores_by_dimension
            ),
            consumers=get_value_or_none(dp_data.consumers),
            label=get_value_or_none(dp_data.label),
            state=get_value_or_none(dp_data.state),
            host_mesh_id=get_value_or_none(dp_data.host_mesh_id),
        )


class ProductMetadataResponse(BaseModel):
    """Response model for product metadata retrieval results"""

    task_id: str
    user_id: int
    status: str  # "success" or "error"
    data: Optional[ProductMetadata] = None  # Product metadata data
    error_message: Optional[str] = None  # Error message if status is "error"


class ProductDataQualityRequest(BaseModel):
    """Request model for product data quality retrieval via NATS"""

    task_id: str
    user_id: int
    product_uuid: str
    organization_id: str = "root"  # Default organization
    callback_topic: str  # Topic to send response to
    access_token: str  # Access token for Foundation API authentication


class ProductDataQualityResponse(BaseModel):
    """Response model for product data quality retrieval results"""

    task_id: str
    user_id: int
    status: str  # "success" or "error"
    data: Optional[Any] = None  # Validation results data
    error_message: Optional[str] = None  # Error message if status is "error"
