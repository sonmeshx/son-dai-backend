"""
Admin Warehouse Management Routes

Endpoints for managing the product warehouse:
- Trigger manual sync
- View sync history
- Warehouse statistics
"""

import asyncio
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel

from src.config import config
from src.db.database import DbSessionDep, get_async_session_context
from src.models.sql_users import AuthenticatedUser
from src.services.service_product_warehouse import ProductWarehouseService
from src.tasks.product_warehouse_sync import run_full_warehouse_sync
from src.utils.auth import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/admin/warehouse", tags=["admin", "warehouse"])


class WarehouseSyncResponse(BaseModel):
    """Response from warehouse sync operation"""

    status: str
    message: str
    details: dict | None = None


async def _run_warehouse_sync_background(organization_id: str, user: AuthenticatedUser):
    """Background task to run warehouse sync"""
    try:
        logger.info(f"SYNC: Background task started for org '{organization_id}'")

        # Create a new session for the background task
        async with get_async_session_context() as session:
            results = await run_full_warehouse_sync(
                session=session,
                organization_id=organization_id,
                user=user,
            )

        logger.info(f"SYNC: Background task completed for org '{organization_id}': {results}")
    except Exception as e:
        logger.error(f"SYNC: Background task failed for org '{organization_id}': {e}", exc_info=True)


@router.post("/sync", response_model=WarehouseSyncResponse)
async def trigger_warehouse_sync(
    background_tasks: BackgroundTasks,
    user: AuthenticatedUser = Depends(get_current_user),
    organization_id: str = Query(
        None, description="Organization ID (default: foundation_organization)"
    ),
) -> WarehouseSyncResponse:
    """
    Trigger manual warehouse sync

    Runs the sync in the background. The sync fetches all products
    from NATS and updates the warehouse.
    """
    try:
        org_id = organization_id or config.foundation_organization
        logger.info(f"ADMIN: Warehouse sync triggered by user_id={user.id} for org='{org_id}'")

        # Add sync task to background tasks
        background_tasks.add_task(_run_warehouse_sync_background, org_id, user)

        logger.info(f"ADMIN: Warehouse sync queued for org '{org_id}'")

        return WarehouseSyncResponse(
            status="started",
            message=f"Warehouse sync started in background for org '{org_id}'. "
            "Check /api/v1/admin/warehouse/sync-history for status.",
            details={
                "organization_id": org_id,
            },
        )

    except Exception as e:
        logger.error(f"ADMIN: Error triggering warehouse sync: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to trigger warehouse sync: {str(e)}",
        )


@router.get("/stats", response_model=dict)
async def get_warehouse_stats(
    session: DbSessionDep,
    user: AuthenticatedUser = Depends(get_current_user),
    organization_id: str = Query(
        None, description="Organization ID (default: foundation_organization)"
    ),
) -> dict:
    """
    Get warehouse statistics for an organization

    Returns counts of products, sync status, etc.
    """
    try:
        org_id = organization_id or config.foundation_organization
        warehouse_service = ProductWarehouseService(session)

        stats = await warehouse_service.get_warehouse_stats(org_id)

        return stats

    except Exception as e:
        logger.error(f"ADMIN: Error getting warehouse stats: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get warehouse stats: {str(e)}",
        )


@router.get("/sync-history", response_model=list)
async def get_sync_history(
    session: DbSessionDep,
    user: AuthenticatedUser = Depends(get_current_user),
    limit: int = Query(10, ge=1, le=100, description="Number of recent syncs to return"),
) -> list:
    """
    Get recent sync history

    Returns list of recent sync operations with statistics
    """
    try:
        warehouse_service = ProductWarehouseService(session)

        sync_logs = await warehouse_service.get_recent_sync_logs(limit=limit)

        return [
            {
                "id": log.id,
                "sync_type": log.sync_type,
                "organization_id": log.organization_id,
                "started_at": log.started_at.isoformat() if log.started_at else None,
                "completed_at": log.completed_at.isoformat()
                if log.completed_at
                else None,
                "status": log.status,
                "products_total": log.products_total,
                "products_created": log.products_created,
                "products_updated": log.products_updated,
                "products_failed": log.products_failed,
                "duration_seconds": log.duration_seconds,
                "error_message": log.error_message,
            }
            for log in sync_logs
        ]

    except Exception as e:
        logger.error(f"ADMIN: Error getting sync history: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get sync history: {str(e)}",
        )
