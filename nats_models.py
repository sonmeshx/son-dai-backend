"""
Shared NATS Models

This module defines the request and response models used for
NATS-based communication between services.
"""

from typing import Any, Optional

from foundation.models.dataproductentitywithowner import DataProductEntityWithOwner
from foundation.models.dpmetadataviewdata import DPMetadataViewData
from pydantic import BaseModel
from typing_extensions import List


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


class ProductMetadataResponse(BaseModel):
    """Response model for product metadata retrieval results"""

    task_id: str
    user_id: int
    status: str  # "success" or "error"
    data: Optional[DPMetadataViewData] = None  # Product metadata data
    error_message: Optional[str] = None  # Error message if status is "error"
