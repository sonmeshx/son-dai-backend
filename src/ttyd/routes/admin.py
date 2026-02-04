"""TTYD Admin API Endpoints for Feedback and Reporting (DAI-736, DAI-741)"""
import csv
import io
import logging
from datetime import datetime, timedelta, UTC
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.database import get_async_session
from src.models.sql_users import AuthenticatedUser
from src.utils.auth import get_current_user
from src.ttyd.database.repository import TTYDRepository
from src.ttyd.models.responses import (
    FeedbackSummaryItem,
    FeedbackSummaryResponse,
    FeedbackStats,
    ConversationExportItem,
    ConversationExportResponse,
    WeeklyReportResponse,
)

router = APIRouter(prefix="/ttyd/admin", tags=["ttyd-admin"])
logger = logging.getLogger(__name__)


async def require_admin(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> AuthenticatedUser:
    """
    Dependency that requires user to be an admin.
    For now, all authenticated users can access admin endpoints.
    TODO: Implement proper role check when OrganizationRole is integrated.
    """
    return current_user


# =============================================================================
# Feedback Summary Endpoints (DAI-736)
# =============================================================================


@router.get("/feedback/summary", response_model=FeedbackSummaryResponse)
async def get_feedback_summary(
    organization: Optional[str] = Query(None, description="Filter by organization"),
    start_date: Optional[datetime] = Query(None, description="Start date (ISO format)"),
    end_date: Optional[datetime] = Query(None, description="End date (ISO format)"),
    rating: Optional[str] = Query(None, description="Filter by rating: thumbs_up or thumbs_down"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=100, description="Items per page"),
    current_user: AuthenticatedUser = Depends(require_admin),
    session: AsyncSession = Depends(get_async_session),
) -> FeedbackSummaryResponse:
    """
    Get feedback summary with filters for admin review.

    Supports pagination and filtering by organization, date range, and rating.
    """
    try:
        repository = TTYDRepository(session)
        offset = (page - 1) * page_size

        items, total = await repository.get_feedback_summary(
            organization=organization,
            start_date=start_date,
            end_date=end_date,
            rating=rating,
            limit=page_size,
            offset=offset,
        )

        stats_dict = await repository.get_feedback_stats(
            organization=organization,
            start_date=start_date,
            end_date=end_date,
        )

        return FeedbackSummaryResponse(
            items=[FeedbackSummaryItem.model_validate(item) for item in items],
            total=total,
            page=page,
            page_size=page_size,
            stats=FeedbackStats(**stats_dict),
        )

    except Exception as e:
        logger.error(f"Error getting feedback summary: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error getting feedback summary: {str(e)}",
        )


@router.get("/feedback/export")
async def export_feedback_csv(
    organization: Optional[str] = Query(None),
    start_date: Optional[datetime] = Query(None),
    end_date: Optional[datetime] = Query(None),
    current_user: AuthenticatedUser = Depends(require_admin),
    session: AsyncSession = Depends(get_async_session),
):
    """Export feedback data as CSV."""
    try:
        repository = TTYDRepository(session)
        items, _ = await repository.get_feedback_summary(
            organization=organization,
            start_date=start_date,
            end_date=end_date,
            limit=10000,
            offset=0,
        )

        # Generate CSV
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=[
            'id', 'message_id', 'user_id', 'organization', 'rating',
            'remarks', 'question_snapshot', 'response_snapshot',
            'sql_snapshot', 'created_at'
        ])
        writer.writeheader()

        for item in items:
            writer.writerow({
                'id': item.id,
                'message_id': item.message_id,
                'user_id': item.user_id,
                'organization': item.organization,
                'rating': item.rating,
                'remarks': item.remarks or '',
                'question_snapshot': item.question_snapshot,
                'response_snapshot': item.response_snapshot or '',
                'sql_snapshot': item.sql_snapshot or '',
                'created_at': item.created_at.isoformat(),
            })

        output.seek(0)
        filename = f"feedback_export_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}.csv"

        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )

    except Exception as e:
        logger.error(f"Error exporting feedback: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error exporting feedback: {str(e)}",
        )


# =============================================================================
# Conversation Export Endpoints (DAI-741)
# =============================================================================


@router.get("/conversations/export", response_model=ConversationExportResponse)
async def get_conversation_export(
    organization: Optional[str] = Query(None),
    start_date: Optional[datetime] = Query(None),
    end_date: Optional[datetime] = Query(None),
    user_id: Optional[int] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=500),
    current_user: AuthenticatedUser = Depends(require_admin),
    session: AsyncSession = Depends(get_async_session),
) -> ConversationExportResponse:
    """
    Get conversation data for admin reporting (DAI-741).

    Returns detailed conversation data including prompts, responses,
    context, SQL, execution metrics, and feedback.
    """
    try:
        repository = TTYDRepository(session)
        offset = (page - 1) * page_size

        items = await repository.get_conversation_export_data(
            organization=organization,
            start_date=start_date,
            end_date=end_date,
            user_id=user_id,
            limit=page_size,
            offset=offset,
        )

        metrics_dict = await repository.get_weekly_report_metrics(
            organization=organization,
            start_date=start_date,
            end_date=end_date,
        )

        return ConversationExportResponse(
            items=[ConversationExportItem(**item) for item in items],
            total=len(items),
            metrics=WeeklyReportResponse(
                period_start=start_date or datetime.min,
                period_end=end_date or datetime.now(UTC),
                total_prompts=metrics_dict["total_prompts"],
                unique_users=metrics_dict["unique_users"],
                error_count=metrics_dict["error_count"],
                error_rate=metrics_dict["error_rate"],
                feedback=FeedbackStats(**metrics_dict["feedback"]),
            ),
        )

    except Exception as e:
        logger.error(f"Error getting conversation export: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error getting conversation export: {str(e)}",
        )


@router.get("/conversations/export/csv")
async def export_conversations_csv(
    organization: Optional[str] = Query(None),
    start_date: Optional[datetime] = Query(None),
    end_date: Optional[datetime] = Query(None),
    current_user: AuthenticatedUser = Depends(require_admin),
    session: AsyncSession = Depends(get_async_session),
):
    """Export conversation data as CSV for weekly reports."""
    try:
        repository = TTYDRepository(session)

        items = await repository.get_conversation_export_data(
            organization=organization,
            start_date=start_date,
            end_date=end_date,
            limit=10000,
            offset=0,
        )

        # Generate CSV
        output = io.StringIO()
        fieldnames = [
            'timestamp', 'user_id', 'organization', 'conversation_id',
            'message_id', 'user_prompt', 'ai_response', 'context',
            'dashboard_id', 'tile_id', 'sql_generated', 'error_status',
            'intent', 'feedback_rating', 'feedback_remarks'
        ]
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()

        for item in items:
            writer.writerow(item)

        output.seek(0)
        filename = f"conversations_export_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}.csv"

        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )

    except Exception as e:
        logger.error(f"Error exporting conversations: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error exporting conversations: {str(e)}",
        )


# =============================================================================
# Weekly Report Endpoint (DAI-741)
# =============================================================================


@router.get("/weekly-report", response_model=WeeklyReportResponse)
async def get_weekly_report(
    organization: Optional[str] = Query(None),
    weeks_ago: int = Query(0, ge=0, le=52, description="Number of weeks ago (0 = current week)"),
    current_user: AuthenticatedUser = Depends(require_admin),
    session: AsyncSession = Depends(get_async_session),
) -> WeeklyReportResponse:
    """
    Get weekly summary report with key metrics.

    Returns aggregated metrics for the specified week including:
    - Total prompts
    - Unique users
    - Feedback breakdown
    - Error rate
    """
    try:
        repository = TTYDRepository(session)

        # Calculate week boundaries (Monday to Sunday)
        today = datetime.now(UTC).date()
        days_since_monday = today.weekday()
        week_start = datetime.combine(
            today - timedelta(days=days_since_monday + (weeks_ago * 7)),
            datetime.min.time()
        )
        week_end = week_start + timedelta(days=7)

        metrics_dict = await repository.get_weekly_report_metrics(
            organization=organization,
            start_date=week_start,
            end_date=week_end,
        )

        return WeeklyReportResponse(
            period_start=week_start,
            period_end=week_end,
            total_prompts=metrics_dict["total_prompts"],
            unique_users=metrics_dict["unique_users"],
            error_count=metrics_dict["error_count"],
            error_rate=metrics_dict["error_rate"],
            feedback=FeedbackStats(**metrics_dict["feedback"]),
        )

    except Exception as e:
        logger.error(f"Error getting weekly report: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error getting weekly report: {str(e)}",
        )
