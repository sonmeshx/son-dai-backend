"""
Unit tests for TTYD Response Models.

These tests verify that the Pydantic response models correctly validate,
serialize, and handle the expected data structures for OpenAPI schema generation.
"""
from datetime import datetime, UTC
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from src.ttyd.models.responses import (
    ThreadResponse,
    ThreadListResponse,
    ThreadDetailResponse,
    MessageResponse,
    MessageListResponse,
    CreateMessageResponse,
    PreviewDataResponse,
    NativeSqlResponse,
    SuggestedQuestionsResponse,
    RecommendationsResponse,
)


class TestThreadResponse:
    """Tests for ThreadResponse model"""

    def test_valid_thread_response(self):
        """Should create ThreadResponse with all required fields"""
        now = datetime.now(UTC)
        response = ThreadResponse(
            id=1,
            user_id=123,
            organization="test-org",
            title="Test Thread",
            summary="Test summary",
            created_at=now,
            updated_at=now,
        )

        assert response.id == 1
        assert response.user_id == 123
        assert response.organization == "test-org"
        assert response.title == "Test Thread"
        assert response.summary == "Test summary"
        assert response.created_at == now
        assert response.updated_at == now

    def test_thread_response_optional_fields(self):
        """Should allow optional title and summary to be None"""
        now = datetime.now(UTC)
        response = ThreadResponse(
            id=1,
            user_id=123,
            organization="test-org",
            title=None,
            summary=None,
            created_at=now,
            updated_at=now,
        )

        assert response.title is None
        assert response.summary is None

    def test_thread_response_from_orm(self):
        """Should create ThreadResponse from ORM object using model_validate"""
        now = datetime.now(UTC)
        mock_thread = MagicMock()
        mock_thread.id = 1
        mock_thread.user_id = 123
        mock_thread.organization = "test-org"
        mock_thread.title = "Test Thread"
        mock_thread.summary = "Test summary"
        mock_thread.created_at = now
        mock_thread.updated_at = now

        response = ThreadResponse.model_validate(mock_thread)

        assert response.id == 1
        assert response.user_id == 123
        assert response.organization == "test-org"

    def test_thread_response_serialization(self):
        """Should serialize to dict correctly"""
        now = datetime.now(UTC)
        response = ThreadResponse(
            id=1,
            user_id=123,
            organization="test-org",
            title="Test",
            summary=None,
            created_at=now,
            updated_at=now,
        )

        data = response.model_dump()
        assert data["id"] == 1
        assert data["user_id"] == 123
        assert data["title"] == "Test"
        assert data["summary"] is None

    def test_thread_response_missing_required_field(self):
        """Should raise ValidationError for missing required fields"""
        with pytest.raises(ValidationError):
            ThreadResponse(
                id=1,
                # Missing user_id, organization, created_at, updated_at
            )


class TestThreadListResponse:
    """Tests for ThreadListResponse model"""

    def test_valid_thread_list_response(self):
        """Should create ThreadListResponse with list of threads"""
        now = datetime.now(UTC)
        threads = [
            ThreadResponse(
                id=1, user_id=123, organization="test-org",
                title="Thread 1", summary=None, created_at=now, updated_at=now,
            ),
            ThreadResponse(
                id=2, user_id=123, organization="test-org",
                title="Thread 2", summary=None, created_at=now, updated_at=now,
            ),
        ]

        response = ThreadListResponse(threads=threads)

        assert len(response.threads) == 2
        assert response.threads[0].id == 1
        assert response.threads[1].id == 2

    def test_empty_thread_list_response(self):
        """Should allow empty threads list"""
        response = ThreadListResponse(threads=[])
        assert response.threads == []

    def test_thread_list_serialization(self):
        """Should serialize to dict with threads array"""
        now = datetime.now(UTC)
        threads = [
            ThreadResponse(
                id=1, user_id=123, organization="test-org",
                title="Thread 1", summary=None, created_at=now, updated_at=now,
            ),
        ]

        response = ThreadListResponse(threads=threads)
        data = response.model_dump()

        assert "threads" in data
        assert len(data["threads"]) == 1


class TestMessageResponse:
    """Tests for MessageResponse model"""

    def test_valid_message_response_user(self):
        """Should create MessageResponse for user message"""
        now = datetime.now(UTC)
        response = MessageResponse(
            id=1,
            thread_id=100,
            role="user",
            question="What is the total revenue?",
            created_at=now,
        )

        assert response.id == 1
        assert response.thread_id == 100
        assert response.role == "user"
        assert response.question == "What is the total revenue?"
        assert response.sql is None
        assert response.reasoning is None

    def test_valid_message_response_assistant(self):
        """Should create MessageResponse for assistant message with all fields"""
        now = datetime.now(UTC)
        response = MessageResponse(
            id=2,
            thread_id=100,
            role="assistant",
            question="What is the total revenue?",
            sql="SELECT SUM(revenue) FROM sales",
            reasoning="I need to sum the revenue column from the sales table",
            data={"columns": ["sum"], "rows": [{"sum": 50000}]},
            retrieved_tables=["sales"],
            error=None,
            answer_content="The total revenue is $50,000.",
            answer_status="FINISHED",
            result_summary="Total revenue calculated from sales table",
            intent="TEXT_TO_SQL",
            created_at=now,
        )

        assert response.id == 2
        assert response.role == "assistant"
        assert response.sql == "SELECT SUM(revenue) FROM sales"
        assert response.reasoning is not None
        assert response.data == {"columns": ["sum"], "rows": [{"sum": 50000}]}
        assert response.retrieved_tables == ["sales"]
        assert response.answer_content == "The total revenue is $50,000."
        assert response.answer_status == "FINISHED"
        assert response.intent == "TEXT_TO_SQL"

    def test_message_response_from_orm(self):
        """Should create MessageResponse from ORM object using model_validate"""
        now = datetime.now(UTC)
        mock_message = MagicMock()
        mock_message.id = 1
        mock_message.thread_id = 100
        mock_message.role = "user"
        mock_message.question = "Test question"
        mock_message.sql = None
        mock_message.reasoning = None
        mock_message.data = None
        mock_message.retrieved_tables = None
        mock_message.error = None
        mock_message.answer_content = None
        mock_message.answer_status = None
        mock_message.result_summary = None
        mock_message.intent = None
        mock_message.dashboard_id = None
        mock_message.tile_id = None
        mock_message.scope = None
        mock_message.created_at = now

        response = MessageResponse.model_validate(mock_message)

        assert response.id == 1
        assert response.role == "user"


class TestMessageListResponse:
    """Tests for MessageListResponse model"""

    def test_valid_message_list_response(self):
        """Should create MessageListResponse with list of messages"""
        now = datetime.now(UTC)
        messages = [
            MessageResponse(id=1, thread_id=100, role="user", question="Q1", created_at=now),
            MessageResponse(id=2, thread_id=100, role="assistant", question="Q1", sql="SELECT 1", created_at=now),
        ]

        response = MessageListResponse(messages=messages)

        assert len(response.messages) == 2
        assert response.messages[0].role == "user"
        assert response.messages[1].role == "assistant"

    def test_empty_message_list(self):
        """Should allow empty messages list"""
        response = MessageListResponse(messages=[])
        assert response.messages == []


class TestCreateMessageResponse:
    """Tests for CreateMessageResponse model"""

    def test_create_message_user_only(self):
        """Should create response with user message only"""
        now = datetime.now(UTC)
        user_msg = MessageResponse(
            id=1, thread_id=100, role="user", question="Test", created_at=now
        )

        response = CreateMessageResponse(user_message=user_msg)

        assert response.user_message.id == 1
        assert response.assistant_message is None

    def test_create_message_with_assistant(self):
        """Should create response with both user and assistant messages"""
        now = datetime.now(UTC)
        user_msg = MessageResponse(
            id=1, thread_id=100, role="user", question="Test", created_at=now
        )
        assistant_msg = MessageResponse(
            id=2, thread_id=100, role="assistant", question="Test",
            sql="SELECT 1", answer_content="Result", created_at=now
        )

        response = CreateMessageResponse(
            user_message=user_msg,
            assistant_message=assistant_msg,
        )

        assert response.user_message.id == 1
        assert response.assistant_message.id == 2
        assert response.assistant_message.sql == "SELECT 1"


class TestThreadDetailResponse:
    """Tests for ThreadDetailResponse model"""

    def test_valid_thread_detail_response(self):
        """Should create ThreadDetailResponse with messages"""
        now = datetime.now(UTC)
        messages = [
            MessageResponse(id=1, thread_id=100, role="user", question="Q1", created_at=now),
            MessageResponse(id=2, thread_id=100, role="assistant", sql="SELECT 1", created_at=now),
        ]

        response = ThreadDetailResponse(
            id=100,
            title="Test Thread",
            summary="Thread summary",
            created_at=now,
            updated_at=now,
            messages=messages,
        )

        assert response.id == 100
        assert response.title == "Test Thread"
        assert len(response.messages) == 2

    def test_thread_detail_empty_messages(self):
        """Should allow empty messages list"""
        now = datetime.now(UTC)
        response = ThreadDetailResponse(
            id=100,
            title=None,
            summary=None,
            created_at=now,
            updated_at=now,
            messages=[],
        )

        assert response.messages == []


class TestPreviewDataResponse:
    """Tests for PreviewDataResponse model"""

    def test_valid_preview_response(self):
        """Should create PreviewDataResponse with columns and data"""
        response = PreviewDataResponse(
            columns=["id", "name", "value"],
            data=[
                {"id": 1, "name": "Item 1", "value": 100},
                {"id": 2, "name": "Item 2", "value": 200},
            ]
        )

        assert response.columns == ["id", "name", "value"]
        assert len(response.data) == 2
        assert response.data[0]["name"] == "Item 1"

    def test_empty_preview_response(self):
        """Should allow empty columns and data"""
        response = PreviewDataResponse(columns=[], data=[])

        assert response.columns == []
        assert response.data == []

    def test_preview_response_default_values(self):
        """Should use default empty lists"""
        response = PreviewDataResponse()

        assert response.columns == []
        assert response.data == []


class TestNativeSqlResponse:
    """Tests for NativeSqlResponse model"""

    def test_valid_native_sql_response(self):
        """Should create NativeSqlResponse with SQL string"""
        response = NativeSqlResponse(sql="SELECT * FROM users WHERE id = 1")

        assert response.sql == "SELECT * FROM users WHERE id = 1"

    def test_native_sql_serialization(self):
        """Should serialize correctly"""
        response = NativeSqlResponse(sql="SELECT 1")
        data = response.model_dump()

        assert data == {"sql": "SELECT 1"}

    def test_native_sql_missing_field(self):
        """Should require sql field"""
        with pytest.raises(ValidationError):
            NativeSqlResponse()


class TestSuggestedQuestionsResponse:
    """Tests for SuggestedQuestionsResponse model"""

    def test_valid_suggested_questions(self):
        """Should create SuggestedQuestionsResponse with questions list"""
        response = SuggestedQuestionsResponse(
            questions=[
                "What is the total revenue?",
                "Show me top 10 customers",
                "What are the monthly sales trends?",
            ]
        )

        assert len(response.questions) == 3
        assert "total revenue" in response.questions[0]

    def test_empty_suggested_questions(self):
        """Should allow empty questions list"""
        response = SuggestedQuestionsResponse(questions=[])
        assert response.questions == []

    def test_suggested_questions_serialization(self):
        """Should serialize to dict with questions array"""
        response = SuggestedQuestionsResponse(questions=["Q1", "Q2"])
        data = response.model_dump()

        assert data == {"questions": ["Q1", "Q2"]}


class TestRecommendationsResponse:
    """Tests for RecommendationsResponse model"""

    def test_valid_recommendations_response(self):
        """Should create RecommendationsResponse with status and questions"""
        response = RecommendationsResponse(
            status="FINISHED",
            questions=[
                "What are the details by region?",
                "Show the breakdown by category",
            ]
        )

        assert response.status == "FINISHED"
        assert len(response.questions) == 2

    def test_empty_recommendations(self):
        """Should allow empty questions list"""
        response = RecommendationsResponse(status="FINISHED", questions=[])

        assert response.status == "FINISHED"
        assert response.questions == []

    def test_recommendations_serialization(self):
        """Should serialize correctly for API response"""
        response = RecommendationsResponse(status="FINISHED", questions=["Q1"])
        data = response.model_dump()

        assert data == {"status": "FINISHED", "questions": ["Q1"]}

    def test_recommendations_missing_fields(self):
        """Should require both status and questions"""
        with pytest.raises(ValidationError):
            RecommendationsResponse(status="FINISHED")  # Missing questions

        with pytest.raises(ValidationError):
            RecommendationsResponse(questions=["Q1"])  # Missing status
