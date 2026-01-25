"""TTYD Audit Logger - Tracks requests for monitoring and debugging"""
import logging
import time
from typing import Optional, List
from contextlib import asynccontextmanager

from src.ttyd.database.repository import TTYDRepository
from src.ttyd.database.models import TTYDAuditLog
from src.db.database import get_async_session_context

logger = logging.getLogger(__name__)


class TTYDAuditLogger:
    """Audit logger for TTYD requests.

    Tracks the full lifecycle of a TTYD request including:
    - Intent classification
    - Schema retrieval
    - SQL generation and validation
    - Execution and answer generation
    - Timing metrics for each phase
    """

    def __init__(self, request_id: str):
        self.request_id = request_id
        self._start_time = time.time()
        self._phase_start: Optional[float] = None
        self._timings: dict = {}

    def start_phase(self, phase: str):
        """Start timing a phase"""
        self._phase_start = time.time()
        self._current_phase = phase

    def end_phase(self, phase: str) -> int:
        """End timing a phase and return duration in ms"""
        if self._phase_start is None:
            return 0
        duration_ms = int((time.time() - self._phase_start) * 1000)
        self._timings[phase] = duration_ms
        self._phase_start = None
        return duration_ms

    def get_total_duration_ms(self) -> int:
        """Get total duration from start"""
        return int((time.time() - self._start_time) * 1000)

    async def create(
        self,
        user_id: int,
        organization: str,
        question: str,
        thread_id: Optional[int] = None,
        dashboard_id: Optional[int] = None,
        tile_id: Optional[int] = None,
        scope: Optional[str] = None,
    ) -> Optional[TTYDAuditLog]:
        """Create initial audit log entry"""
        try:
            async with get_async_session_context() as session:
                repository = TTYDRepository(session)
                return await repository.create_audit_log(
                    request_id=self.request_id,
                    user_id=user_id,
                    organization=organization,
                    question=question,
                    thread_id=thread_id,
                    dashboard_id=dashboard_id,
                    tile_id=tile_id,
                    scope=scope,
                )
        except Exception as e:
            logger.warning(f"Failed to create audit log: {e}")
            return None

    async def update(self, **kwargs) -> Optional[TTYDAuditLog]:
        """Update audit log with new values"""
        try:
            async with get_async_session_context() as session:
                repository = TTYDRepository(session)
                return await repository.update_audit_log(self.request_id, **kwargs)
        except Exception as e:
            logger.warning(f"Failed to update audit log: {e}")
            return None

    async def log_intent(
        self,
        intent: str,
        rephrased_question: Optional[str] = None,
        duration_ms: Optional[int] = None,
    ):
        """Log intent classification result"""
        await self.update(
            intent=intent,
            rephrased_question=rephrased_question,
            duration_intent_ms=duration_ms or self._timings.get("intent"),
        )

    async def log_schema_retrieval(
        self,
        retrieved_tables: List[str],
        required_tables: Optional[List[str]] = None,
        duration_ms: Optional[int] = None,
    ):
        """Log schema retrieval result"""
        await self.update(
            retrieved_tables=retrieved_tables,
            required_tables=required_tables,
            duration_schema_ms=duration_ms or self._timings.get("schema"),
        )

    async def log_reasoning(
        self,
        reasoning: str,
        duration_ms: Optional[int] = None,
    ):
        """Log reasoning/plan generation"""
        await self.update(
            reasoning=reasoning,
            duration_reasoning_ms=duration_ms or self._timings.get("reasoning"),
        )

    async def log_sql_generation(
        self,
        generated_sql: str,
        duration_ms: Optional[int] = None,
    ):
        """Log SQL generation result"""
        await self.update(
            generated_sql=generated_sql,
            duration_sql_gen_ms=duration_ms or self._timings.get("sql_gen"),
        )

    async def log_validation(
        self,
        status: str,
        error: Optional[str] = None,
        corrected_sql: Optional[str] = None,
        duration_ms: Optional[int] = None,
    ):
        """Log SQL validation result"""
        await self.update(
            validation_status=status,
            validation_error=error,
            corrected_sql=corrected_sql,
            duration_validation_ms=duration_ms or self._timings.get("validation"),
        )

    async def log_execution(
        self,
        task_id: str,
        status: str,
        error: Optional[str] = None,
        row_count: Optional[int] = None,
        duration_ms: Optional[int] = None,
    ):
        """Log SQL execution result"""
        await self.update(
            execution_task_id=task_id,
            execution_status=status,
            execution_error=error,
            row_count=row_count,
            duration_execution_ms=duration_ms or self._timings.get("execution"),
        )

    async def log_answer(
        self,
        generated: bool,
        duration_ms: Optional[int] = None,
    ):
        """Log answer generation"""
        await self.update(
            answer_generated=generated,
            duration_answer_ms=duration_ms or self._timings.get("answer"),
        )

    async def complete(
        self,
        status: str,
        error_message: Optional[str] = None,
    ):
        """Mark request as complete with final status"""
        await self.update(
            final_status=status,
            error_message=error_message,
            duration_total_ms=self.get_total_duration_ms(),
        )

    async def success(self):
        """Mark request as successful"""
        await self.complete("success")

    async def error(self, message: str):
        """Mark request as failed with error"""
        await self.complete("error", error_message=message)

    async def timeout(self):
        """Mark request as timed out"""
        await self.complete("timeout")


@asynccontextmanager
async def audit_phase(audit: TTYDAuditLogger, phase: str):
    """Context manager for timing a phase"""
    audit.start_phase(phase)
    try:
        yield
    finally:
        audit.end_phase(phase)
