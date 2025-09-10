"""
Data models for NATS Broker

This module defines the request and response models used for
NATS-based SQL query communication.
"""

from typing import Any, Optional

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
