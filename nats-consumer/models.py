"""
Data models for NATS Broker

This module imports shared NATS models and can define any consumer-specific models.
"""

from typing import Any, Optional

from pydantic import BaseModel

try:
    from foundation.models.dataproductentitywithowner import DataProductEntityWithOwner
except ImportError:
    # Fallback for when foundation models are not available
    DataProductEntityWithOwner = Any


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
    error_message: Optional[str] = None  # Error message if status is error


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
    data: Optional[list[DataProductEntityWithOwner]] = None  # Products data
    error_message: Optional[str] = None  # Error message if status is error
