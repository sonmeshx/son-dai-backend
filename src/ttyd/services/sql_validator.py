"""SQL Validator Service - Validate and correct SQL"""
import logging
import asyncio
import re
from typing import Tuple, Optional, List, Dict
from dataclasses import dataclass

from openai import AsyncOpenAI
import sqlglot

from src.models.sql_users import AuthenticatedUser
from src.models.sql_task_registry import TaskStatus, TaskResponse
from src.models.sql_metric_value import MetricValue
from src.sources.nats import NATSService
from src.services.service_tasks import TasksService
from src.db.database import get_async_session, get_async_session_context
from src.ttyd.prompts.sql_correction import SQLCorrectionPrompts
from src.ttyd.services.sql_generator import SQLGenerator
from src.ttyd.services.local_trino_validator import LocalTrinoValidator
from src.config import config

logger = logging.getLogger(__name__)


@dataclass
class SimpleTaskResult:
    """Simple wrapper for completed task"""
    status: TaskStatus
    error_message: Optional[str] = None


class SQLValidator:
    """Validate and correct SQL queries"""

    def __init__(self, nats_service: NATSService, openai_client: AsyncOpenAI, local_trino_validator: Optional[LocalTrinoValidator] = None):
        self.nats_service = nats_service
        self.openai = openai_client
        self.local_trino_validator = local_trino_validator

    async def validate_sql(
        self, user: AuthenticatedUser, sql: str
    ) -> Tuple[bool, Optional[str], Optional[str]]:
        """
        Validate SQL via local Trino (if available) then NATS execution.

        Returns: (is_valid, error_message, task_id)

        The task_id is returned when validation succeeds so the caller can
        reuse the task result instead of executing the query again.
        """
        try:
            # Sanitize SQL: Remove all semicolons (Trino doesn't need them and they can cause errors)
            sanitized_sql = sql.replace(';', '').strip()

            # Step 1: Trino syntax validation using sqlglot
            syntax_valid, syntax_error = self._validate_trino_syntax(sanitized_sql)
            if not syntax_valid:
                logger.warning(f"Trino syntax validation failed: {syntax_error}")
                return False, f"SQL syntax error: {syntax_error}", None

            # Step 2: Local Trino validation (if available)
            # This catches column/table errors with detailed error messages
            if self.local_trino_validator:
                logger.info("Validating SQL against local Trino schema")
                local_valid, local_error = self.local_trino_validator.validate_sql(sanitized_sql)
                if not local_valid:
                    logger.warning(f"Local Trino validation failed: {local_error}")
                    return False, local_error or "SQL validation failed against schema", None
                logger.info("Local Trino validation passed")

            # Step 3: Prepare for execution validation
            validation_sql = sanitized_sql

            def parse_callback(response):
                return response.data

            task = await self.nats_service.execute_query_task(
                user=user, sql_query=validation_sql, callback=parse_callback
            )

            # Wait for result
            result = await self._wait_for_task_completion(user, task.task_id, timeout=60)

            if result and result.status == TaskStatus.COMPLETED:
                # Return task_id so caller can reuse the result
                return True, None, task.task_id
            elif result:
                return False, result.error_message or "Validation failed", None
            else:
                return False, "Validation timeout", None

        except Exception as e:
            error_msg = str(e)
            logger.error(f"SQL validation error: {error_msg}", exc_info=True)

            # Check if it's a connection error
            if "connection closed" in error_msg.lower() or "nats" in error_msg.lower():
                logger.warning("NATS connection error during validation, skipping remote validation")
                # If local validation passed, consider it valid (fall back to local validation only)
                if self.local_trino_validator:
                    logger.info("Using local validation result only due to NATS connection issue")
                    return True, None, None  # Local validation already passed, no task_id
                else:
                    return False, "Unable to validate SQL: NATS connection unavailable", None

            return False, error_msg, None

    async def correct_sql(
        self,
        question: str,
        failed_sql: str,
        error_message: str,
        ddls: List[str],
        relationships: List[str],
    ) -> Tuple[str, str]:
        """
        Attempt to correct SQL using error feedback

        Returns: (corrected_sql, reasoning)
        """
        logger.info(f"Attempting to correct SQL: {error_message}")

        system_prompt = SQLCorrectionPrompts.SYSTEM_PROMPT
        user_prompt = SQLCorrectionPrompts.build_correction_prompt(
            question=question,
            failed_sql=failed_sql,
            error_message=error_message,
            ddls=ddls,
            relationships=relationships,
        )

        response = await self.openai.chat.completions.create(
            model=config.openai_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0,
            max_tokens=4096,
        )

        content = response.choices[0].message.content

        logger.debug(f"SQL correction LLM response: {content[:500]}...")

        # Use same parsing logic as SQL generator
        generator = SQLGenerator(self.openai)
        sql = generator._parse_sql_response(content)

        if not sql or len(sql.strip()) == 0:
            logger.error(f"Failed to extract SQL from correction response. Full content: {content}")
            raise ValueError("SQL correction failed: No valid SQL extracted from LLM response")

        logger.info(f"Corrected SQL extracted ({len(sql)} chars)")
        return sql, "SQL corrected based on error message"

    async def _wait_for_task_completion(
        self, user: AuthenticatedUser, task_id: str, timeout: int = 30
    ):
        """Poll for task completion using short-lived sessions per poll iteration.

        IMPORTANT: Uses a fresh session for each poll to avoid holding DB connections
        during the sleep intervals. This prevents connection pool exhaustion when
        multiple streaming requests are running concurrently.
        """
        logger.debug(f"Waiting for task {task_id} completion (timeout: {timeout}s)")

        for iteration in range(timeout):
            # Create a short-lived session for each poll - don't hold connection during sleep
            async with get_async_session_context() as session:
                tasks_service = TasksService(session)
                result = await tasks_service.get_task_result(user, task_id)

            # Session is now closed - safe to sleep without holding connection

            if result:
                # MetricValue means task completed successfully
                if isinstance(result, MetricValue):
                    logger.info(f"Task {task_id} completed successfully (returned MetricValue) after {iteration} polls")
                    return SimpleTaskResult(status=TaskStatus.COMPLETED, error_message=None)

                # TaskResponse means we can check status
                elif isinstance(result, TaskResponse):
                    logger.debug(
                        f"Task {task_id} poll #{iteration}: status={result.status}, "
                        f"type={type(result.status)}"
                    )

                    if result.status in [TaskStatus.COMPLETED, TaskStatus.FAILED]:
                        logger.info(f"Task {task_id} finished with status {result.status} after {iteration} polls")
                        return result
            else:
                logger.debug(f"Task {task_id} poll #{iteration}: No result yet")

            await asyncio.sleep(1)

        logger.warning(f"Task {task_id} timed out after {timeout} seconds")
        return None

    def _validate_trino_syntax(self, sql: str) -> Tuple[bool, Optional[str]]:
        """
        Validate SQL syntax for Trino dialect using sqlglot

        Returns: (is_valid, error_message)
        """
        try:
            # Parse SQL with Trino dialect
            parsed = sqlglot.parse_one(sql, read="trino")

            # Check for common Trino-incompatible patterns
            errors = []

            # Check for INTERVAL with non-DAY units (WEEK, MONTH, YEAR not supported)
            sql_upper = sql.upper()
            if "INTERVAL" in sql_upper:
                # Check for unsupported interval units
                invalid_units = ["WEEK", "MONTH", "YEAR"]
                for unit in invalid_units:
                    if re.search(rf"\bINTERVAL\s+['\"]?\d+['\"]?\s+{unit}\b", sql, re.IGNORECASE):
                        errors.append(f"Trino does not support INTERVAL '{unit}'. Use DAY instead (e.g., 7 DAY for 1 week, 30 DAY for 1 month)")

            if errors:
                return False, "; ".join(errors)

            return True, None

        except Exception as e:
            # sqlglot parsing error
            error_msg = str(e)
            logger.debug(f"SQL parsing error: {error_msg}")
            return False, f"SQL parsing failed: {error_msg}"
