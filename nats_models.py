"""
Shared NATS Models

This module defines the request and response models used for
NATS-based communication between services following foundation schema.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from foundation.models.dataproductentitywithowner import DataProductEntityWithOwner
from foundation.models.dpmetadataviewdata import DPMetadataViewData
from foundation.types import UNSET
from pydantic import BaseModel, ConfigDict, Field
from typing_extensions import NotRequired, TypedDict


class FieldDataTypePayload(TypedDict):
    meta: dict[str, str]
    column_type: str


class FieldDefinitionPayload(TypedDict):
    name: str
    description: NotRequired[str | None]
    primary: bool
    optional: bool
    data_type: FieldDataTypePayload
    classification: NotRequired[str | int | None]
    sensitivities: NotRequired[list[str | int] | None]
    tags: list[str]


class SchemaPayload(TypedDict):
    fields: list[FieldDefinitionPayload]
    iceberg_table_properties: NotRequired[dict | None]


class BaseBrokerRequest(BaseModel):
    """Base broker request fields common to all messages."""

    request_id: str
    access_token: str | None = None
    callback_topic: str | None = None
    organization: str | None = None


class BaseBrokerResponse(BaseModel):
    """Base broker response shape for all handlers."""

    request_id: str
    status: str  # "success" or "error"
    data: dict[str, Any] | None = None
    error_message: str | None = None

    @classmethod
    def success(
        cls,
        request_id: str,
        data: dict[str, Any] | None = None,
    ) -> BaseBrokerResponse:
        return cls(request_id=request_id, status="success", data=data or {})

    @classmethod
    def error(cls, request_id: str, error_message: str) -> BaseBrokerResponse:
        return cls(request_id=request_id, status="error", error_message=error_message)


class QueryRequest(BaseBrokerRequest):
    """Request model for SQL query execution via NATS"""

    sql_query: str
    user_id: str  # Auth0 subject ID


class QueryResponse(BaseBrokerResponse):
    """Response model for SQL query execution results"""

    user_id: Optional[int] = None  # Keep for backward compatibility

    @classmethod
    def success(
        cls,
        request_id: str,
        user_id: Optional[int] = None,
        data: dict[str, Any] | None = None,
    ) -> QueryResponse:
        return cls(request_id=request_id, user_id=user_id, status="success", data=data or {})

    @classmethod
    def error(cls, request_id: str, user_id: Optional[int] = None, error_message: str = None) -> QueryResponse:
        return cls(request_id=request_id, user_id=user_id, status="error", error_message=error_message)


class ProductsRequest(BaseBrokerRequest):
    """Request model for products retrieval via NATS"""

    user_id: str  # Auth0 subject ID


class ProductsResponse(BaseBrokerResponse):
    """Response model for products retrieval results"""

    user_id: Optional[int] = None  # Keep for backward compatibility

    @classmethod
    def success(
        cls,
        request_id: str,
        user_id: Optional[int] = None,
        data: List[DataProductEntityWithOwner] | None = None,
    ) -> ProductsResponse:
        # Convert list to dict format for transport
        data_dict = {"products": data} if data else {}
        return cls(request_id=request_id, user_id=user_id, status="success", data=data_dict)

    @classmethod
    def error(cls, request_id: str, user_id: Optional[int] = None, error_message: str = None) -> ProductsResponse:
        return cls(request_id=request_id, user_id=user_id, status="error", error_message=error_message)


class ProductMetadataRequest(BaseBrokerRequest):
    """Request model for product metadata retrieval via NATS"""

    identifier: UUID
    user_id: str  # Auth0 subject ID


class ProductMetadata(BaseModel):
    """Product metadata interface based on DPMetadataViewData"""

    model_config = ConfigDict(
        json_encoders={datetime: lambda v: v.isoformat()},
        ser_json_timedelta='iso8601',
        populate_by_name=True,  # Allow both 'schema' and 'schema_' when parsing
    )

    # Required fields (matching Foundation's response)
    identifier: str = ""
    sanitized_name: str = ""
    created: str = ""  # ISO datetime string from Foundation
    is_active: bool = True
    tags: List[Any] = Field(default_factory=list)

    # Optional fields (matching Foundation's response)
    name: Optional[str] = None
    description: Optional[str] = None
    owner: Optional[str] = None
    last_updated: Optional[str] = None  # ISO datetime string from Foundation
    update_frequency: Optional[str] = None
    quality: Optional[str] = None
    schema: Optional[List[Dict[str, Any]]] = Field(default=None)  # Schema data (Foundation uses 'schema', not 'schema_data')
    relates_to: Optional[List[Any]] = None
    lineage: Optional[Dict[str, Any]] = None
    rows: Optional[int] = None
    columns: Optional[int] = None
    urn: Optional[str] = None
    data_profiling: Optional[Dict[str, Any]] = None
    data_quality: Optional[List[Dict[str, Any]]] = None
    data_quality_score: Optional[float] = None
    data_quality_score_percentage: Optional[float] = None  # Foundation adds this
    data_quality_scores_by_dimension: Optional[Dict[str, Any]] = None  # Contains dict objects with 'success_expectations' and 'score'
    consumers: Optional[List[Dict[str, Any]]] = None
    label: Optional[str] = None
    state: Optional[str] = None
    host_mesh_id: Optional[int] = None
    classification: Optional[str] = None  # Foundation adds this
    sensitivities: Optional[List[Any]] = None  # Foundation adds this

    # Legacy field for backward compatibility
    schema_data: Optional[List[Dict[str, Any]]] = None  # Deprecated: use 'schema' instead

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


class ProductMetadataResponse(BaseBrokerResponse):
    """Response model for product metadata retrieval results"""

    user_id: Optional[int] = None  # Keep for backward compatibility

    @classmethod
    def success(
        cls,
        request_id: str,
        user_id: Optional[int] = None,
        data: ProductMetadata | dict | None = None,
    ) -> ProductMetadataResponse:
        # Convert ProductMetadata to dict format for transport
        if data is None:
            data_dict = {}
        elif isinstance(data, dict):
            data_dict = data
        else:
            data_dict = data.model_dump()
        return cls(request_id=request_id, user_id=user_id, status="success", data=data_dict)

    @classmethod
    def error(cls, request_id: str, user_id: Optional[int] = None, error_message: str = None) -> ProductMetadataResponse:
        return cls(request_id=request_id, user_id=user_id, status="error", error_message=error_message)


class ProductDataQualityRequest(BaseBrokerRequest):
    """Request model for product data quality retrieval via NATS"""

    product_uuid: str
    user_id: str  # Auth0 subject ID


class ProductDataQualityResponse(BaseBrokerResponse):
    """Response model for product data quality retrieval results"""

    user_id: Optional[int] = None  # Keep for backward compatibility

    @classmethod
    def success(
        cls,
        request_id: str,
        user_id: Optional[int] = None,
        data: Any | None = None,
    ) -> ProductDataQualityResponse:
        # Ensure data is in dict format for transport
        data_dict = data if isinstance(data, dict) else {"quality_data": data} if data else {}
        return cls(request_id=request_id, user_id=user_id, status="success", data=data_dict)

    @classmethod
    def error(cls, request_id: str, user_id: Optional[int] = None, error_message: str = None) -> ProductDataQualityResponse:
        return cls(request_id=request_id, user_id=user_id, status="error", error_message=error_message)


class DataProductSchemaRequest(BaseBrokerRequest):
    """Data product schema request message."""

    identifier: UUID  # Data product identifier (UUID)
    user_id: str | None = None  # Auth0 subject ID for authorization


class DataProductSchemaResponse(BaseBrokerResponse):
    """Data product schema response message."""

    # Narrow the base type to a structured dict for this response
    data: SchemaPayload | None = None

    @classmethod
    def success(
        cls,
        request_id: str,
        data: Any | dict[str, Any] | None = None,
    ) -> DataProductSchemaResponse:
        # Normalize pydantic Schema to dict for transport and tests
        if hasattr(data, "model_dump"):
            data = data.model_dump(mode="json")
        return cls(request_id=request_id, status="success", data=data or {})

    @classmethod
    def error(cls, request_id: str, error_message: str) -> DataProductSchemaResponse:
        return cls(request_id=request_id, status="error", error_message=error_message)
