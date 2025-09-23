"""
Data models for NATS Broker

This module imports shared NATS models following foundation schema.
"""

from __future__ import annotations

from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel
from typing_extensions import NotRequired, TypedDict

try:
    from foundation.models.dataproductentitywithowner import DataProductEntityWithOwner
except ImportError:
    # Fallback for when foundation models are not available
    DataProductEntityWithOwner = Any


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
    user_id: int  # Keep for backward compatibility


class QueryResponse(BaseBrokerResponse):
    """Response model for SQL query execution results"""

    user_id: int  # Keep for backward compatibility


class ProductsRequest(BaseBrokerRequest):
    """Request model for products retrieval via NATS"""

    user_id: int  # Keep for backward compatibility


class ProductsResponse(BaseBrokerResponse):
    """Response model for products retrieval results"""

    user_id: int  # Keep for backward compatibility

    @classmethod
    def success(
        cls,
        request_id: str,
        user_id: int,
        data: list[DataProductEntityWithOwner] | None = None,
    ) -> ProductsResponse:
        # Convert list to dict format for transport
        data_dict = {"products": data} if data else {}
        return cls(request_id=request_id, user_id=user_id, status="success", data=data_dict)

    @classmethod
    def error(cls, request_id: str, user_id: int, error_message: str) -> ProductsResponse:
        return cls(request_id=request_id, user_id=user_id, status="error", error_message=error_message)


class DataProductSchemaRequest(BaseBrokerRequest):
    """Data product schema request message."""

    identifier: UUID  # Data product identifier (UUID)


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
