"""SQL Capability - Handles TEXT_TO_SQL intent."""

import logging
from typing import Any, AsyncIterator, Dict, List, Optional
from uuid import uuid4

from src.models.sql_users import AuthenticatedUser
from src.ttyd.capabilities.base import (
    Capability,
    CapabilityResult,
    IntentType,
)
from src.ttyd.context.models import TTYDContext
from src.ttyd.services.schema_retriever import SchemaRetriever
from src.ttyd.services.sql_generation_reasoning import SQLReasoningGenerator
from src.ttyd.services.sql_generator import SQLGenerator
from src.ttyd.services.sql_validator import SQLValidator
from src.ttyd.services.sql_post_processor import SQLPostProcessor
from src.ttyd.database.repository import TTYDRepository

logger = logging.getLogger(__name__)


class SQLCapability(Capability):
    """
    SQL Generation Capability.

    Handles TEXT_TO_SQL intent by:
    1. Retrieving relevant schema via vector search
    2. Generating reasoning plan
    3. Generating SQL
    4. Validating and correcting SQL
    5. Saving to conversation thread

    This capability is context-aware and will:
    - Boost tables from the current tile/dashboard in search
    - Include dashboard context in prompts for better relevance
    """

    def __init__(
        self,
        schema_retriever: SchemaRetriever,
        sql_reasoning_generator: SQLReasoningGenerator,
        sql_generator: SQLGenerator,
        sql_validator: SQLValidator,
        repository: TTYDRepository,
    ):
        self._schema_retriever = schema_retriever
        self._sql_reasoning_generator = sql_reasoning_generator
        self._sql_generator = sql_generator
        self._sql_validator = sql_validator
        self._repository = repository

    @property
    def name(self) -> str:
        return "sql"

    @property
    def supported_intents(self) -> List[IntentType]:
        return [IntentType.TEXT_TO_SQL]

    async def can_handle(
        self,
        context: TTYDContext,
        intent: IntentType,
        question: str,
    ) -> bool:
        """SQL capability can handle any TEXT_TO_SQL intent."""
        return intent == IntentType.TEXT_TO_SQL

    async def execute(
        self,
        context: TTYDContext,
        question: str,
        intent: IntentType,
    ) -> CapabilityResult:
        """
        Execute SQL generation pipeline with context awareness.

        The context provides:
        - Boost product IDs for schema retrieval
        - Dashboard/tile info for prompts
        - Conversation history for follow-up questions
        """
        task_id = str(uuid4())

        try:
            # Build conversation history from context
            conversation_history = self._build_conversation_history(context)

            # Get boost product IDs from context (for tile/dashboard awareness)
            boost_product_ids = context.get_boost_product_ids()

            # Step 1: Retrieve relevant schema with context boosting
            logger.info(f"Retrieving schema for: {question}")
            if boost_product_ids:
                logger.info(f"Boosting products: {boost_product_ids}")

            # Get table names from tile metrics to ensure they're included
            required_table_names = list(context.get_boost_table_names())

            # Also include tables from previous queries (for follow-up questions)
            if context.conversation.last_tables:
                for table in context.conversation.last_tables:
                    if table not in required_table_names:
                        required_table_names.append(table)
                logger.info(f"Including tables from conversation: {context.conversation.last_tables}")

            if required_table_names:
                logger.info(f"Required tables for schema retrieval: {required_table_names}")

            schema_context = await self._schema_retriever.retrieve_relevant_schema(
                question=question,
                organization=context.organization,
                conversation_history=conversation_history,
                max_tables=10,
                boost_product_ids=boost_product_ids,
                required_table_names=required_table_names,
            )

            # Step 2: Generate reasoning plan
            logger.info(f"Generating reasoning plan")

            # Add dashboard/tile context to reasoning
            prompt_context = context.to_prompt_context()

            reasoning_plan = await self._sql_reasoning_generator.generate_reasoning(
                question=question,
                ddls=schema_context["ddls"],
                relationships=schema_context["relationships"],
                metadata=schema_context["metadata"],
                conversation_history=conversation_history,
                additional_context=prompt_context,
            )

            # Step 3: Generate SQL
            logger.info(f"Generating SQL from reasoning plan")
            sql, reasoning = await self._sql_generator.generate_sql(
                question=question,
                ddls=schema_context["ddls"],
                relationships=schema_context["relationships"],
                metadata=schema_context["metadata"],
                reasoning_plan=reasoning_plan,
                conversation_history=conversation_history,
            )

            # Step 4: Post-process SQL
            sql, fixes_applied = SQLPostProcessor.process_sql(
                sql, ddls=schema_context["ddls"]
            )
            if fixes_applied:
                logger.info(f"Applied fixes: {fixes_applied}")
                reasoning += f"\n\nAutomatic fixes applied: {', '.join(fixes_applied)}"

            # Step 5: Validate SQL
            logger.info(f"Validating SQL")
            is_valid, error_msg = await self._sql_validator.validate_sql(
                user=None,  # Will need to pass user from context
                sql=sql,
            )

            # Step 6: Attempt correction if needed
            if not is_valid and error_msg:
                logger.info(f"Attempting correction for: {error_msg}")
                try:
                    sql, reasoning = await self._sql_validator.correct_sql(
                        question=question,
                        failed_sql=sql,
                        error_message=error_msg,
                        ddls=schema_context["ddls"],
                        relationships=schema_context["relationships"],
                    )
                    is_valid, error_msg = await self._sql_validator.validate_sql(
                        user=None, sql=sql
                    )
                except Exception as e:
                    logger.error(f"Correction failed: {e}")

            # Step 7: Save to conversation thread
            if context.conversation.thread_id:
                await self._repository.add_message(
                    thread_id=context.conversation.thread_id,
                    role="assistant",
                    question=question,
                    sql=sql if is_valid else None,
                    reasoning=reasoning,
                    retrieved_tables=schema_context["tables"],
                    error=error_msg if not is_valid else None,
                )

            return CapabilityResult(
                success=is_valid,
                intent=IntentType.TEXT_TO_SQL,
                sql=sql if is_valid else None,
                reasoning=reasoning,
                retrieved_tables=schema_context["tables"],
                task_id=task_id,
                error=error_msg if not is_valid else None,
            )

        except Exception as e:
            logger.error(f"SQL capability error: {e}", exc_info=True)
            return CapabilityResult(
                success=False,
                intent=IntentType.TEXT_TO_SQL,
                task_id=task_id,
                error=str(e),
            )

    def _build_conversation_history(
        self, context: TTYDContext
    ) -> List[Dict[str, Any]]:
        """Build conversation history in the format expected by services.

        Includes result_summary when available to provide rich context
        for follow-up questions like "what are the reasons behind?"
        """
        history = []

        for msg in context.conversation.messages:
            if msg.get("question"):
                turn = {
                    "question": msg["question"],
                    "sql": msg.get("sql", ""),
                }
                # Include result summary for follow-up context
                if msg.get("result_summary"):
                    turn["result_summary"] = msg["result_summary"]
                history.append(turn)

        return history
