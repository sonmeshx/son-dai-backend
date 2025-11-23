"""API Request Models"""
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    """Request to convert natural language to SQL"""
    question: str = Field(..., description="Natural language question")
    thread_id: Optional[int] = Field(default=None, description="Conversation thread ID")
    conversation_history: Optional[List[Dict[str, str]]] = Field(
        default=None,
        description="Previous questions and SQL for context"
    )
    max_tables: Optional[int] = Field(
        default=10,
        description="Maximum number of tables to retrieve"
    )


class ExecuteRequest(BaseModel):
    """Request to execute SQL query"""
    sql: str = Field(..., description="SQL query to execute")
    limit: Optional[int] = Field(
        default=100,
        description="Maximum number of rows to return"
    )
    response_id: Optional[int] = Field(
        default=None,
        description="Thread response ID for tracking"
    )


class IndexMDLRequest(BaseModel):
    """Request to index MDL into vector database"""
    organization: str = Field(..., description="Organization identifier")
    force_rebuild: bool = Field(
        default=False,
        description="Force rebuild even if MDL exists"
    )


class UploadMDLRequest(BaseModel):
    """Request to upload and index MDL from JSON"""
    organization: str = Field(..., description="Organization identifier")
    mdl_json: Dict[str, Any] = Field(..., description="MDL JSON data")
