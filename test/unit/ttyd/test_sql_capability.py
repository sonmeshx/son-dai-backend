"""Unit tests for SQLCapability."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.ttyd.capabilities.base import CapabilityResult, IntentType
from src.ttyd.capabilities.sql_capability import SQLCapability
from src.ttyd.context.models import (
    ConversationContext,
    TTYDContext,
)
from src.ttyd.services.sql_post_processor import SQLPostProcessor


@pytest.fixture
def mock_user():
    user = MagicMock()
    user.id = 1
    user.username = "testuser"
    user.email = "test@example.com"
    user.access_token = "mock-token"
    return user


@pytest.fixture
def schema_context():
    return {
        "tables": ["orders", "customers"],
        "ddls": ["CREATE TABLE orders (id INT)", "CREATE TABLE customers (id INT)"],
        "relationships": ["orders.customer_id = customers.id"],
        "metadata": {"quality_scores": {}},
    }


@pytest.fixture
def mock_schema_retriever(schema_context):
    retriever = MagicMock()
    retriever.retrieve_relevant_schema = AsyncMock(return_value=schema_context)
    return retriever


@pytest.fixture
def mock_reasoning_generator():
    generator = MagicMock()
    generator.generate_reasoning = AsyncMock(return_value="Step 1: Join orders and customers")
    return generator


@pytest.fixture
def mock_sql_generator():
    generator = MagicMock()
    generator.generate_sql = AsyncMock(
        return_value=("SELECT * FROM orders", "Reasoning text")
    )
    return generator


@pytest.fixture
def mock_sql_validator():
    validator = MagicMock()
    validator.validate_sql = AsyncMock(return_value=(True, None, "task-123"))
    validator.correct_sql = AsyncMock(
        return_value=("SELECT id FROM orders", "Corrected reasoning")
    )
    return validator


@pytest.fixture
def mock_repository():
    repo = MagicMock()
    repo.add_message = AsyncMock()
    return repo


@pytest.fixture
def capability(
    mock_schema_retriever,
    mock_reasoning_generator,
    mock_sql_generator,
    mock_sql_validator,
    mock_repository,
):
    return SQLCapability(
        schema_retriever=mock_schema_retriever,
        sql_reasoning_generator=mock_reasoning_generator,
        sql_generator=mock_sql_generator,
        sql_validator=mock_sql_validator,
        repository=mock_repository,
    )


@pytest.fixture
def context(mock_user):
    return TTYDContext(
        user_id=1,
        organization="test-org",
        user=mock_user,
        conversation=ConversationContext(thread_id=1),
    )


class TestSQLCapabilityProperties:
    def test_name(self, capability):
        assert capability.name == "sql"

    def test_supported_intents(self, capability):
        assert capability.supported_intents == [IntentType.TEXT_TO_SQL]


class TestCanHandle:
    @pytest.mark.asyncio
    async def test_handles_text_to_sql(self, capability, context):
        result = await capability.can_handle(context, IntentType.TEXT_TO_SQL, "query")
        assert result is True

    @pytest.mark.asyncio
    async def test_rejects_other_intents(self, capability, context):
        result = await capability.can_handle(context, IntentType.TILE_DATA, "query")
        assert result is False


class TestExecuteSuccess:
    @pytest.mark.asyncio
    async def test_returns_valid_sql(self, capability, context):
        result = await capability.execute(context, "Show all orders", IntentType.TEXT_TO_SQL)

        assert result.success is True
        assert result.sql == "SELECT * FROM orders"
        assert result.reasoning == "Reasoning text"
        assert result.retrieved_tables == ["orders", "customers"]
        assert result.error is None

    @pytest.mark.asyncio
    async def test_passes_user_to_validator(self, capability, context, mock_sql_validator):
        await capability.execute(context, "Show all orders", IntentType.TEXT_TO_SQL)

        mock_sql_validator.validate_sql.assert_called_once_with(
            user=context.user,
            sql="SELECT * FROM orders",
        )

    @pytest.mark.asyncio
    async def test_unpacks_three_values_from_validator(self, capability, context, mock_sql_validator):
        mock_sql_validator.validate_sql = AsyncMock(return_value=(True, None, "task-abc"))

        result = await capability.execute(context, "Show all orders", IntentType.TEXT_TO_SQL)

        assert result.success is True

    @pytest.mark.asyncio
    async def test_process_sql_called_without_ddls(self, capability, context):
        with patch.object(
            SQLPostProcessor, "process_sql", return_value=("SELECT * FROM orders", [])
        ) as mock_process:
            await capability.execute(context, "Show all orders", IntentType.TEXT_TO_SQL)

            mock_process.assert_called_once_with("SELECT * FROM orders")

    @pytest.mark.asyncio
    async def test_saves_message_to_thread(self, capability, context, mock_repository):
        await capability.execute(context, "Show all orders", IntentType.TEXT_TO_SQL)

        mock_repository.add_message.assert_called_once_with(
            thread_id=1,
            role="assistant",
            question="Show all orders",
            sql="SELECT * FROM orders",
            reasoning="Reasoning text",
            retrieved_tables=["orders", "customers"],
            error=None,
        )

    @pytest.mark.asyncio
    async def test_skips_save_without_thread_id(self, capability, mock_user, mock_repository):
        ctx = TTYDContext(
            user_id=1,
            organization="test-org",
            user=mock_user,
            conversation=ConversationContext(thread_id=None),
        )

        await capability.execute(ctx, "Show all orders", IntentType.TEXT_TO_SQL)

        mock_repository.add_message.assert_not_called()


class TestExecutePostProcessing:
    @pytest.mark.asyncio
    async def test_appends_fixes_to_reasoning(self, capability, context):
        with patch.object(
            SQLPostProcessor,
            "process_sql",
            return_value=("SELECT * FROM orders", ["Fixed TIMESTAMPTZ type"]),
        ):
            result = await capability.execute(context, "Show all orders", IntentType.TEXT_TO_SQL)

            assert "Automatic fixes applied: Fixed TIMESTAMPTZ type" in result.reasoning


class TestExecuteValidationFailureAndCorrection:
    @pytest.mark.asyncio
    async def test_attempts_correction_on_failure(
        self, capability, context, mock_sql_validator
    ):
        mock_sql_validator.validate_sql = AsyncMock(
            side_effect=[
                (False, "Syntax error near SELECT", None),
                (True, None, "task-456"),
            ]
        )
        mock_sql_validator.correct_sql = AsyncMock(
            return_value=("SELECT id FROM orders", "Corrected reasoning")
        )

        result = await capability.execute(context, "Show all orders", IntentType.TEXT_TO_SQL)

        assert result.success is True
        assert result.sql == "SELECT id FROM orders"
        assert result.reasoning == "Corrected reasoning"
        mock_sql_validator.correct_sql.assert_called_once()

    @pytest.mark.asyncio
    async def test_passes_user_on_revalidation(
        self, capability, context, mock_sql_validator
    ):
        mock_sql_validator.validate_sql = AsyncMock(
            side_effect=[
                (False, "Syntax error", None),
                (True, None, None),
            ]
        )

        await capability.execute(context, "Show all orders", IntentType.TEXT_TO_SQL)

        assert mock_sql_validator.validate_sql.call_count == 2
        for call in mock_sql_validator.validate_sql.call_args_list:
            assert call.kwargs["user"] is context.user

    @pytest.mark.asyncio
    async def test_returns_error_when_correction_fails(
        self, capability, context, mock_sql_validator
    ):
        mock_sql_validator.validate_sql = AsyncMock(
            side_effect=[
                (False, "Syntax error", None),
                (False, "Still broken", None),
            ]
        )

        result = await capability.execute(context, "Show all orders", IntentType.TEXT_TO_SQL)

        assert result.success is False
        assert result.sql is None
        assert result.error == "Still broken"

    @pytest.mark.asyncio
    async def test_handles_correction_exception(
        self, capability, context, mock_sql_validator
    ):
        mock_sql_validator.validate_sql = AsyncMock(
            return_value=(False, "Syntax error", None)
        )
        mock_sql_validator.correct_sql = AsyncMock(side_effect=RuntimeError("LLM down"))

        result = await capability.execute(context, "Show all orders", IntentType.TEXT_TO_SQL)

        assert result.success is False
        assert result.error == "Syntax error"


class TestExecuteErrorHandling:
    @pytest.mark.asyncio
    async def test_returns_error_result_on_exception(
        self, capability, context, mock_schema_retriever
    ):
        mock_schema_retriever.retrieve_relevant_schema = AsyncMock(
            side_effect=RuntimeError("DB connection failed")
        )

        result = await capability.execute(context, "Show all orders", IntentType.TEXT_TO_SQL)

        assert result.success is False
        assert result.intent == IntentType.TEXT_TO_SQL
        assert result.error == "DB connection failed"
        assert result.sql is None


class TestBuildConversationHistory:
    def test_builds_history_from_messages(self, capability):
        ctx = TTYDContext(
            user_id=1,
            organization="test-org",
            conversation=ConversationContext(
                messages=[
                    {"question": "How many orders?", "sql": "SELECT COUNT(*) FROM orders"},
                    {"question": "By month?", "sql": "SELECT month, COUNT(*) FROM orders GROUP BY month"},
                ]
            ),
        )

        history = capability._build_conversation_history(ctx)

        assert len(history) == 2
        assert history[0]["question"] == "How many orders?"
        assert history[0]["sql"] == "SELECT COUNT(*) FROM orders"

    def test_includes_result_summary(self, capability):
        ctx = TTYDContext(
            user_id=1,
            organization="test-org",
            conversation=ConversationContext(
                messages=[
                    {
                        "question": "Total revenue?",
                        "sql": "SELECT SUM(amount) FROM orders",
                        "result_summary": "Total revenue is $1.2M",
                    },
                ]
            ),
        )

        history = capability._build_conversation_history(ctx)

        assert history[0]["result_summary"] == "Total revenue is $1.2M"

    def test_skips_messages_without_question(self, capability):
        ctx = TTYDContext(
            user_id=1,
            organization="test-org",
            conversation=ConversationContext(
                messages=[
                    {"role": "system", "content": "You are helpful"},
                    {"question": "How many?", "sql": "SELECT COUNT(*) FROM orders"},
                ]
            ),
        )

        history = capability._build_conversation_history(ctx)

        assert len(history) == 1

    def test_empty_messages(self, capability):
        ctx = TTYDContext(
            user_id=1,
            organization="test-org",
            conversation=ConversationContext(messages=[]),
        )

        history = capability._build_conversation_history(ctx)

        assert history == []

    def test_missing_sql_defaults_to_empty_string(self, capability):
        ctx = TTYDContext(
            user_id=1,
            organization="test-org",
            conversation=ConversationContext(
                messages=[{"question": "Hello?"}]
            ),
        )

        history = capability._build_conversation_history(ctx)

        assert history[0]["sql"] == ""
