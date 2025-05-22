from typing import List, Optional, Dict, Any
from odmantic import Model, Field
from datetime import datetime, UTC
from enum import Enum


class MessageRole(str, Enum):
    """Role of a message in a conversation"""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"


class FeedbackType(str, Enum):
    """Type of feedback given by a user"""
    POSITIVE = "positive"
    NEGATIVE = "negative"


class Message(Model):
    """Message in a user conversation"""
    conversation_id: str  # ID of the conversation this message belongs to
    user_id: str  # ID of the user who owns this conversation
    role: MessageRole  # Role of the message
    content: str  # Message content
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    
    # Metadata for assistant messages
    tokens_used: Optional[int] = None  # Number of tokens used for this message
    sql_generated: Optional[str] = None  # SQL query generated (if applicable)
    execution_success: Optional[bool] = None  # Whether SQL execution was successful
    processing_time: Optional[float] = None  # Time taken to process the query in seconds
    retries: Optional[int] = None  # Number of retries needed to fix the query
    execution_result: Optional[Dict[str, Any]] = None  # Complete execution result from Trino
    
    # Additional fields for tool messages
    tool_name: Optional[str] = None  # Name of the tool used (for tool messages)
    tool_input: Optional[Dict[str, Any]] = None  # Input parameters for the tool
    tool_output: Optional[Dict[str, Any]] = None  # Output from the tool
    
    # Additional fields for system messages
    schema_id: Optional[str] = None  # Schema ID for system messages
    schema_description: Optional[str] = None  # Schema description for system messages
    
    model_config = {
        "collection": "messages",
        "parse_doc_with_default_factories": True
    }


class Conversation(Model):
    """User conversation with the system"""
    user_id: str  # ID of the user who owns this conversation
    title: Optional[str] = None  # Title/summary of the conversation
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    dashboard_id: Optional[str] = None  # Associated dashboard ID (if any)
    is_active: bool = True  # Whether this conversation is still active
    
    model_config = {
        "collection": "conversations",
        "parse_doc_with_default_factories": True
    }


class UserFeedback(Model):
    """User feedback for assistant responses"""
    conversation_id: str  # ID of the conversation
    message_id: str  # ID of the specific message being rated
    user_id: str  # ID of the user giving feedback
    feedback_type: FeedbackType  # Type of feedback (positive/negative)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    comment: Optional[str] = None  # Optional comment explaining the feedback
    
    model_config = {
        "collection": "user_feedback",
        "parse_doc_with_default_factories": True
    }


class UserActivityStat(Model):
    """Daily statistics for user activity"""
    user_id: str  # ID of the user
    date: datetime  # Date of the statistics (normalized to day)
    total_conversations: int = 0  # Total conversations for the day
    total_messages: int = 0  # Total messages sent for the day
    total_tokens: int = 0  # Total tokens used for the day
    total_sql_queries: int = 0  # Total SQL queries generated for the day
    successful_queries: int = 0  # Number of successful SQL queries
    failed_queries: int = 0  # Number of failed SQL queries
    total_feedback: int = 0  # Total feedback provided
    positive_feedback: int = 0  # Positive feedback count
    negative_feedback: int = 0  # Negative feedback count
    total_retries: int = 0  # Total number of query retries
    total_processing_time: float = 0  # Total time spent processing queries in seconds
    avg_processing_time: float = 0  # Average time per query in seconds
    
    model_config = {
        "collection": "user_activity_stats",
        "parse_doc_with_default_factories": True
    } 