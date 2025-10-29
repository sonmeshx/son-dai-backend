"""
Fixtures for conversation tests
"""

import pytest
from datetime import datetime, UTC

from src.models.sql_conversations import Conversation, ConversationCreate
from src.models.sql_conversation_messages import (
    ConversationMessage,
    ConversationMessageCreate,
    MessageRole,
)
from src.models.sql_conversation_artifacts import (
    ConversationArtifact,
    ConversationArtifactCreate,
    ArtifactType,
)
from src.models.sql_users import AuthenticatedUser


@pytest.fixture
def authenticated_user():
    """Sample authenticated user for testing"""
    return AuthenticatedUser(
        id=1,
        username="testuser",
        email="test@example.com",
        name="Test User",
        theme="light",
        language="en",
        timezone="UTC",
        picture="https://example.com/avatar.jpg",
        access_token="test-token-123",
    )


@pytest.fixture
def second_user():
    """Second user for testing access control"""
    return AuthenticatedUser(
        id=2,
        username="otheruser",
        email="other@example.com",
        name="Other User",
        theme="dark",
        language="en",
        timezone="UTC",
        access_token="test-token-456",
    )


@pytest.fixture
def conversation_create_data():
    """Sample conversation creation data"""
    return ConversationCreate(
        dashboard_id=1,
        tile_id=1,
        title="Test Conversation",
        wren_thread_id="wren-thread-123",
    )


@pytest.fixture
def conversation_create_data_minimal():
    """Minimal conversation creation data"""
    return ConversationCreate(
        dashboard_id=1,
        tile_id=None,
        title=None,
        wren_thread_id=None,
    )


@pytest.fixture
def sample_conversation(authenticated_user):
    """Sample conversation instance"""
    return Conversation(
        id=1,
        user_id=authenticated_user.id,
        dashboard_id=1,
        tile_id=1,
        title="Test Conversation",
        wren_thread_id="wren-thread-123",
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )


@pytest.fixture
def user_message_create():
    """Sample user message creation data"""
    return ConversationMessageCreate(
        conversation_id=1,
        role=MessageRole.USER,
        content="What is the total revenue for Q1 2024?",
        meta={"context": "dashboard_view"},
    )


@pytest.fixture
def assistant_message_create():
    """Sample assistant message creation data"""
    return ConversationMessageCreate(
        conversation_id=1,
        role=MessageRole.ASSISTANT,
        content="The total revenue for Q1 2024 is $1.5M",
        meta={
            "sql": "SELECT SUM(revenue) FROM sales WHERE quarter = 'Q1' AND year = 2024",
            "reasoning": "Aggregated sales data for Q1 2024",
            "trace_id": "trace-123",
        },
    )


@pytest.fixture
def sample_user_message(sample_conversation):
    """Sample user message instance"""
    return ConversationMessage(
        id=1,
        conversation_id=sample_conversation.id,
        role=MessageRole.USER,
        content="What is the total revenue for Q1 2024?",
        meta={"context": "dashboard_view"},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )


@pytest.fixture
def sample_assistant_message(sample_conversation):
    """Sample assistant message instance"""
    return ConversationMessage(
        id=2,
        conversation_id=sample_conversation.id,
        role=MessageRole.ASSISTANT,
        content="The total revenue for Q1 2024 is $1.5M",
        meta={
            "sql": "SELECT SUM(revenue) FROM sales WHERE quarter = 'Q1' AND year = 2024",
            "reasoning": "Aggregated sales data for Q1 2024",
            "trace_id": "trace-123",
        },
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )


@pytest.fixture
def sql_artifact_create():
    """Sample SQL artifact creation data"""
    return ConversationArtifactCreate(
        conversation_id=1,
        message_id=2,
        artifact_type=ArtifactType.SQL_QUERY,
        title="Q1 2024 Revenue Query",
        content="SELECT SUM(revenue) FROM sales WHERE quarter = 'Q1' AND year = 2024",
        data={"execution_time_ms": 45, "rows_affected": 1},
        meta={"database": "analytics", "optimization_applied": True},
    )


@pytest.fixture
def chart_artifact_create():
    """Sample chart artifact creation data"""
    return ConversationArtifactCreate(
        conversation_id=1,
        message_id=2,
        artifact_type=ArtifactType.CHART,
        title="Revenue Trend Chart",
        content=None,
        data={
            "chart_type": "line",
            "x_axis": "month",
            "y_axis": "revenue",
            "data_points": [
                {"month": "Jan", "revenue": 500000},
                {"month": "Feb", "revenue": 550000},
                {"month": "Mar", "revenue": 450000},
            ],
        },
        meta={"chart_library": "recharts", "theme": "light"},
    )


@pytest.fixture
def sample_sql_artifact(sample_conversation):
    """Sample SQL artifact instance"""
    return ConversationArtifact(
        id=1,
        conversation_id=sample_conversation.id,
        message_id=2,
        artifact_type=ArtifactType.SQL_QUERY,
        title="Q1 2024 Revenue Query",
        content="SELECT SUM(revenue) FROM sales WHERE quarter = 'Q1' AND year = 2024",
        data={"execution_time_ms": 45, "rows_affected": 1},
        meta={"database": "analytics", "optimization_applied": True},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )


@pytest.fixture
def sample_chart_artifact(sample_conversation):
    """Sample chart artifact instance"""
    return ConversationArtifact(
        id=2,
        conversation_id=sample_conversation.id,
        message_id=2,
        artifact_type=ArtifactType.CHART,
        title="Revenue Trend Chart",
        content=None,
        data={
            "chart_type": "line",
            "x_axis": "month",
            "y_axis": "revenue",
            "data_points": [
                {"month": "Jan", "revenue": 500000},
                {"month": "Feb", "revenue": 550000},
                {"month": "Mar", "revenue": 450000},
            ],
        },
        meta={"chart_library": "recharts", "theme": "light"},
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
