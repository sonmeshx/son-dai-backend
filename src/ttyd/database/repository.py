"""Repository for TTYD database operations"""
import logging
from datetime import datetime, timezone
from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from sqlmodel import col

from sqlalchemy import func

from src.ttyd.database.models import (
    MDLStorage,
    TTYDConversationThread,
    TTYDConversationMessage,
    TTYDAuditLog,
    TTYDMessageFeedback,
)
from src.ttyd.models.mdl import MDL

logger = logging.getLogger(__name__)


class TTYDRepository:
    """Database operations for TTYD"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_mdl(self, organization: str) -> Optional[MDL]:
        """Get latest MDL for organization"""
        stmt = (
            select(MDLStorage)
            .where(col(MDLStorage.organization) == organization)
            .order_by(desc(MDLStorage.version))
            .limit(1)
        )
        result = await self.session.execute(stmt)
        mdl_storage = result.scalar_one_or_none()

        if mdl_storage:
            return MDL.model_validate(mdl_storage.mdl_json)
        return None

    async def save_mdl(self, organization: str, mdl: MDL) -> MDLStorage:
        """Save MDL to database"""
        # Get current version
        current = await self.get_mdl_storage(organization)
        new_version = (current.version + 1) if current else 1

        mdl_storage = MDLStorage(
            organization=organization,
            mdl_json=mdl.model_dump(by_alias=True, mode="json"),
            version=new_version,
        )

        self.session.add(mdl_storage)
        await self.session.commit()
        await self.session.refresh(mdl_storage)

        logger.info(f"Saved MDL for {organization}, version {new_version}")
        return mdl_storage

    async def get_mdl_storage(self, organization: str) -> Optional[MDLStorage]:
        """Get MDL storage record"""
        stmt = (
            select(MDLStorage)
            .where(col(MDLStorage.organization) == organization)
            .order_by(desc(MDLStorage.version))
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def mark_mdl_indexed(self, organization: str):
        """Mark MDL as indexed to vector database"""
        mdl_storage = await self.get_mdl_storage(organization)
        if mdl_storage:
            mdl_storage.indexed_at = datetime.now(timezone.utc)
            await self.session.commit()

    async def create_thread(
        self, user_id: int, organization: str, title: Optional[str] = None
    ) -> TTYDConversationThread:
        """Create new conversation thread"""
        thread = TTYDConversationThread(
            user_id=user_id,
            organization=organization,
            title=title,
        )
        self.session.add(thread)
        await self.session.commit()
        await self.session.refresh(thread)
        return thread

    async def get_thread(self, thread_id: int) -> Optional[TTYDConversationThread]:
        """Get conversation thread by ID"""
        stmt = select(TTYDConversationThread).where(col(TTYDConversationThread.id) == thread_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_user_threads(
        self, user_id: int, limit: int = 20
    ) -> List[TTYDConversationThread]:
        """Get user's conversation threads"""
        stmt = (
            select(TTYDConversationThread)
            .where(col(TTYDConversationThread.user_id) == user_id)
            .order_by(desc(TTYDConversationThread.updated_at))
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def add_message(
        self,
        thread_id: int,
        role: str,
        question: Optional[str] = None,
        sql: Optional[str] = None,
        reasoning: Optional[str] = None,
        data: Optional[dict] = None,
        retrieved_tables: Optional[List[str]] = None,
        error: Optional[str] = None,
        answer_content: Optional[str] = None,
        answer_status: Optional[str] = None,
        result_summary: Optional[str] = None,
        intent: Optional[str] = None,
        dashboard_id: Optional[int] = None,
        tile_id: Optional[int] = None,
        scope: Optional[str] = None,
    ) -> TTYDConversationMessage:
        """Add message to thread"""
        message = TTYDConversationMessage(
            thread_id=thread_id,
            role=role,
            question=question,
            sql=sql,
            reasoning=reasoning,
            data=data,
            retrieved_tables=retrieved_tables,
            error=error,
            answer_content=answer_content,
            answer_status=answer_status,
            result_summary=result_summary,
            intent=intent,
            dashboard_id=dashboard_id,
            tile_id=tile_id,
            scope=scope,
        )
        self.session.add(message)

        # Update thread timestamp
        thread = await self.get_thread(thread_id)
        if thread:
            thread.updated_at = datetime.now(timezone.utc)

        await self.session.commit()
        await self.session.refresh(message)
        return message

    async def get_thread_messages(
        self, thread_id: int, limit: int = 50
    ) -> List[TTYDConversationMessage]:
        """Get messages for a thread"""
        stmt = (
            select(TTYDConversationMessage)
            .where(col(TTYDConversationMessage.thread_id) == thread_id)
            .order_by(TTYDConversationMessage.created_at)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def find_user_message(
        self, thread_id: int, question: str
    ) -> Optional[TTYDConversationMessage]:
        """Find existing user message with the same question in a thread.

        Used for idempotency - if the same question is submitted again,
        return the existing message instead of creating a duplicate.
        """
        stmt = (
            select(TTYDConversationMessage)
            .where(
                col(TTYDConversationMessage.thread_id) == thread_id,
                col(TTYDConversationMessage.role) == "user",
                col(TTYDConversationMessage.question) == question,
            )
            .order_by(desc(TTYDConversationMessage.created_at))
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_or_create_user_message(
        self,
        thread_id: int,
        question: str,
        dashboard_id: Optional[int] = None,
        tile_id: Optional[int] = None,
        scope: Optional[str] = None,
    ) -> tuple[TTYDConversationMessage, bool]:
        """Find existing user message or create new one (idempotent).

        Returns:
            Tuple of (message, created) where created is True if new message was created
        """
        existing = await self.find_user_message(thread_id, question)
        if existing:
            return existing, False

        message = await self.add_message(
            thread_id=thread_id,
            role="user",
            question=question,
            dashboard_id=dashboard_id,
            tile_id=tile_id,
            scope=scope,
        )
        return message, True

    async def find_assistant_message_for_question(
        self, thread_id: int, question: str
    ) -> Optional[TTYDConversationMessage]:
        """Find assistant message that answers a specific question.

        Returns the most recent assistant message for this question,
        regardless of status (could be STREAMING, FINISHED, or FAILED).
        """
        stmt = (
            select(TTYDConversationMessage)
            .where(
                col(TTYDConversationMessage.thread_id) == thread_id,
                col(TTYDConversationMessage.role) == "assistant",
                col(TTYDConversationMessage.question) == question,
            )
            .order_by(desc(TTYDConversationMessage.created_at))
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def is_question_answered(
        self, thread_id: int, question: str
    ) -> bool:
        """Check if a question has been fully answered (FINISHED status)."""
        stmt = (
            select(TTYDConversationMessage)
            .where(
                col(TTYDConversationMessage.thread_id) == thread_id,
                col(TTYDConversationMessage.role) == "assistant",
                col(TTYDConversationMessage.question) == question,
                col(TTYDConversationMessage.answer_status) == "FINISHED",
            )
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none() is not None

    async def get_conversation_history(
        self, thread_id: int, limit: int = 5
    ) -> List[dict]:
        """Get recent conversation history for context.

        Returns conversation turns with question, sql, and result_summary
        to provide rich context for follow-up questions.
        """
        messages = await self.get_thread_messages(thread_id, limit=limit)

        history = []
        for msg in messages[-limit:]:
            if msg.question:
                turn = {
                    "question": msg.question,
                    "sql": msg.sql or "",
                }
                # Include result summary if available (critical for follow-ups)
                if msg.result_summary:
                    turn["result_summary"] = msg.result_summary
                # Include answer content as fallback context
                elif msg.answer_content:
                    turn["result_summary"] = msg.answer_content
                history.append(turn)

        return history

    async def update_thread(
        self,
        thread_id: int,
        title: Optional[str] = None,
        summary: Optional[str] = None,
    ) -> Optional[TTYDConversationThread]:
        """Update thread title and/or summary"""
        thread = await self.get_thread(thread_id)
        if not thread:
            return None

        if title is not None:
            thread.title = title
        if summary is not None:
            thread.summary = summary
        thread.updated_at = datetime.now(timezone.utc)

        await self.session.commit()
        await self.session.refresh(thread)
        return thread

    async def delete_thread(self, thread_id: int) -> bool:
        """Delete a thread and all its messages"""
        thread = await self.get_thread(thread_id)
        if not thread:
            return False

        # Delete all messages first
        stmt = select(TTYDConversationMessage).where(
            col(TTYDConversationMessage.thread_id) == thread_id
        )
        result = await self.session.execute(stmt)
        messages = result.scalars().all()
        for msg in messages:
            await self.session.delete(msg)

        # Delete the thread
        await self.session.delete(thread)
        await self.session.commit()
        return True

    async def get_message(self, message_id: int) -> Optional[TTYDConversationMessage]:
        """Get a single message by ID"""
        stmt = select(TTYDConversationMessage).where(
            col(TTYDConversationMessage.id) == message_id
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def update_message(self, message_id: int, **kwargs) -> Optional[TTYDConversationMessage]:
        """Update an existing message with provided fields."""
        message = await self.get_message(message_id)
        if not message:
            return None

        for key, value in kwargs.items():
            if hasattr(message, key):
                setattr(message, key, value)

        thread = await self.get_thread(message.thread_id)
        if thread:
            thread.updated_at = datetime.now(timezone.utc)

        await self.session.commit()
        await self.session.refresh(message)
        return message

    # -------------------------------------------------------------------------
    # Audit Log Operations
    # -------------------------------------------------------------------------

    async def create_audit_log(
        self,
        request_id: str,
        user_id: int,
        organization: str,
        question: str,
        thread_id: Optional[int] = None,
        dashboard_id: Optional[int] = None,
        tile_id: Optional[int] = None,
        scope: Optional[str] = None,
    ) -> TTYDAuditLog:
        """Create a new audit log entry at the start of a request"""
        audit_log = TTYDAuditLog(
            request_id=request_id,
            user_id=user_id,
            organization=organization,
            question=question,
            thread_id=thread_id,
            dashboard_id=dashboard_id,
            tile_id=tile_id,
            scope=scope,
            final_status="pending",
        )
        self.session.add(audit_log)
        await self.session.commit()
        await self.session.refresh(audit_log)
        return audit_log

    async def get_audit_log(self, request_id: str) -> Optional[TTYDAuditLog]:
        """Get audit log by request ID"""
        stmt = select(TTYDAuditLog).where(col(TTYDAuditLog.request_id) == request_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def update_audit_log(
        self,
        request_id: str,
        **kwargs,
    ) -> Optional[TTYDAuditLog]:
        """Update audit log with new values"""
        audit_log = await self.get_audit_log(request_id)
        if not audit_log:
            logger.warning(f"Audit log not found for request_id: {request_id}")
            return None

        for key, value in kwargs.items():
            if hasattr(audit_log, key) and value is not None:
                setattr(audit_log, key, value)

        await self.session.commit()
        await self.session.refresh(audit_log)
        return audit_log

    async def get_audit_logs(
        self,
        user_id: Optional[int] = None,
        organization: Optional[str] = None,
        final_status: Optional[str] = None,
        intent: Optional[str] = None,
        limit: int = 100,
    ) -> List[TTYDAuditLog]:
        """Query audit logs with filters"""
        stmt = select(TTYDAuditLog)

        if user_id is not None:
            stmt = stmt.where(col(TTYDAuditLog.user_id) == user_id)
        if organization is not None:
            stmt = stmt.where(col(TTYDAuditLog.organization) == organization)
        if final_status is not None:
            stmt = stmt.where(col(TTYDAuditLog.final_status) == final_status)
        if intent is not None:
            stmt = stmt.where(col(TTYDAuditLog.intent) == intent)

        stmt = stmt.order_by(desc(TTYDAuditLog.created_at)).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    # -------------------------------------------------------------------------
    # Feedback Operations (DAI-736)
    # -------------------------------------------------------------------------

    async def upsert_feedback(
        self,
        message_id: int,
        user_id: int,
        organization: str,
        rating: str,
        remarks: Optional[str],
        question_snapshot: str,
        response_snapshot: Optional[str] = None,
        sql_snapshot: Optional[str] = None,
    ) -> TTYDMessageFeedback:
        """Create or update feedback for a message (one per user per message)."""
        # Check for existing feedback
        stmt = select(TTYDMessageFeedback).where(
            col(TTYDMessageFeedback.message_id) == message_id,
            col(TTYDMessageFeedback.user_id) == user_id,
        )
        result = await self.session.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing:
            # Update existing
            existing.rating = rating
            existing.remarks = remarks
            existing.updated_at = datetime.now(UTC).replace(tzinfo=None)
            await self.session.commit()
            await self.session.refresh(existing)
            return existing

        # Create new
        feedback = TTYDMessageFeedback(
            message_id=message_id,
            user_id=user_id,
            organization=organization,
            rating=rating,
            remarks=remarks,
            question_snapshot=question_snapshot,
            response_snapshot=response_snapshot,
            sql_snapshot=sql_snapshot,
        )
        self.session.add(feedback)
        await self.session.commit()
        await self.session.refresh(feedback)
        return feedback

    async def get_feedback(
        self, message_id: int, user_id: int
    ) -> Optional[TTYDMessageFeedback]:
        """Get user's feedback for a specific message."""
        stmt = select(TTYDMessageFeedback).where(
            col(TTYDMessageFeedback.message_id) == message_id,
            col(TTYDMessageFeedback.user_id) == user_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_feedback_summary(
        self,
        organization: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        rating: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[List[TTYDMessageFeedback], int]:
        """Get feedback with filters for admin reporting. Returns (items, total_count)."""
        stmt = select(TTYDMessageFeedback)
        count_stmt = select(func.count()).select_from(TTYDMessageFeedback)

        if organization:
            stmt = stmt.where(col(TTYDMessageFeedback.organization) == organization)
            count_stmt = count_stmt.where(col(TTYDMessageFeedback.organization) == organization)
        if start_date:
            stmt = stmt.where(col(TTYDMessageFeedback.created_at) >= start_date)
            count_stmt = count_stmt.where(col(TTYDMessageFeedback.created_at) >= start_date)
        if end_date:
            stmt = stmt.where(col(TTYDMessageFeedback.created_at) <= end_date)
            count_stmt = count_stmt.where(col(TTYDMessageFeedback.created_at) <= end_date)
        if rating:
            stmt = stmt.where(col(TTYDMessageFeedback.rating) == rating)
            count_stmt = count_stmt.where(col(TTYDMessageFeedback.rating) == rating)

        # Get total count
        count_result = await self.session.execute(count_stmt)
        total_count = count_result.scalar_one()

        # Get paginated results
        stmt = stmt.order_by(desc(TTYDMessageFeedback.created_at)).offset(offset).limit(limit)
        result = await self.session.execute(stmt)

        return list(result.scalars().all()), total_count

    async def get_feedback_stats(
        self,
        organization: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> dict:
        """Get aggregated feedback statistics."""
        base_filters = []
        if organization:
            base_filters.append(col(TTYDMessageFeedback.organization) == organization)
        if start_date:
            base_filters.append(col(TTYDMessageFeedback.created_at) >= start_date)
        if end_date:
            base_filters.append(col(TTYDMessageFeedback.created_at) <= end_date)

        # Count by rating
        stmt = select(
            TTYDMessageFeedback.rating,
            func.count().label('count')
        ).group_by(TTYDMessageFeedback.rating)

        for f in base_filters:
            stmt = stmt.where(f)

        result = await self.session.execute(stmt)
        rating_counts = {row.rating: row.count for row in result.all()}

        return {
            "thumbs_up": rating_counts.get("thumbs_up", 0),
            "thumbs_down": rating_counts.get("thumbs_down", 0),
            "total": sum(rating_counts.values()),
        }

    # -------------------------------------------------------------------------
    # Conversation Export Operations (DAI-741)
    # -------------------------------------------------------------------------

    async def get_conversation_export_data(
        self,
        organization: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        user_id: Optional[int] = None,
        limit: int = 1000,
        offset: int = 0,
    ) -> List[dict]:
        """Get conversation data for admin export with all required fields."""
        from sqlalchemy.orm import aliased

        # Build query joining messages with threads and feedback
        stmt = (
            select(
                TTYDConversationMessage,
                TTYDConversationThread.user_id.label('thread_user_id'),
                TTYDConversationThread.organization.label('thread_organization'),
                TTYDMessageFeedback.rating.label('feedback_rating'),
                TTYDMessageFeedback.remarks.label('feedback_remarks'),
            )
            .select_from(TTYDConversationMessage)
            .join(
                TTYDConversationThread,
                TTYDConversationMessage.thread_id == TTYDConversationThread.id
            )
            .outerjoin(
                TTYDMessageFeedback,
                TTYDConversationMessage.id == TTYDMessageFeedback.message_id
            )
            .where(TTYDConversationMessage.role == "assistant")
        )

        if organization:
            stmt = stmt.where(TTYDConversationThread.organization == organization)
        if start_date:
            stmt = stmt.where(TTYDConversationMessage.created_at >= start_date)
        if end_date:
            stmt = stmt.where(TTYDConversationMessage.created_at <= end_date)
        if user_id:
            stmt = stmt.where(TTYDConversationThread.user_id == user_id)

        stmt = stmt.order_by(desc(TTYDConversationMessage.created_at)).offset(offset).limit(limit)

        result = await self.session.execute(stmt)
        rows = result.all()

        export_data = []
        for row in rows:
            msg = row[0]
            export_data.append({
                "timestamp": msg.created_at.isoformat() if msg.created_at else None,
                "user_id": row.thread_user_id,
                "organization": row.thread_organization,
                "conversation_id": msg.thread_id,
                "message_id": msg.id,
                "user_prompt": msg.question,
                "ai_response": msg.answer_content,
                "context": msg.scope,
                "dashboard_id": msg.dashboard_id,
                "tile_id": msg.tile_id,
                "sql_generated": msg.sql,
                "error_status": msg.error,
                "intent": msg.intent,
                "feedback_rating": row.feedback_rating,
                "feedback_remarks": row.feedback_remarks,
            })

        return export_data

    async def get_weekly_report_metrics(
        self,
        organization: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> dict:
        """Get aggregated metrics for weekly report."""
        base_filters = []
        if organization:
            base_filters.append(TTYDConversationThread.organization == organization)
        if start_date:
            base_filters.append(TTYDConversationMessage.created_at >= start_date)
        if end_date:
            base_filters.append(TTYDConversationMessage.created_at <= end_date)

        # Total prompts (user messages)
        user_msg_stmt = (
            select(func.count())
            .select_from(TTYDConversationMessage)
            .join(TTYDConversationThread)
            .where(TTYDConversationMessage.role == "user")
        )
        for f in base_filters:
            user_msg_stmt = user_msg_stmt.where(f)

        # Unique users
        unique_users_stmt = (
            select(func.count(func.distinct(TTYDConversationThread.user_id)))
            .select_from(TTYDConversationMessage)
            .join(TTYDConversationThread)
        )
        for f in base_filters:
            unique_users_stmt = unique_users_stmt.where(f)

        # Error count (assistant messages with error field)
        error_stmt = (
            select(func.count())
            .select_from(TTYDConversationMessage)
            .join(TTYDConversationThread)
            .where(TTYDConversationMessage.error.isnot(None))
            .where(TTYDConversationMessage.role == "assistant")
        )
        for f in base_filters:
            error_stmt = error_stmt.where(f)

        # Execute all queries
        total_prompts = (await self.session.execute(user_msg_stmt)).scalar_one()
        unique_users = (await self.session.execute(unique_users_stmt)).scalar_one()
        error_count = (await self.session.execute(error_stmt)).scalar_one()

        # Get feedback stats
        feedback_stats = await self.get_feedback_stats(organization, start_date, end_date)

        return {
            "total_prompts": total_prompts,
            "unique_users": unique_users,
            "error_count": error_count,
            "error_rate": round(error_count / total_prompts * 100, 2) if total_prompts > 0 else 0,
            "feedback": feedback_stats,
        }
