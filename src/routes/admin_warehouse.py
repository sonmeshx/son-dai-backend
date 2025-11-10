"""
Admin Warehouse Management Routes

Endpoints for managing the product warehouse:
- Trigger manual sync
- View sync history
- Warehouse statistics
"""

import logging

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from src.config import config
from src.db.database import DbSessionDep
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


@router.post("/sync", response_model=WarehouseSyncResponse)
async def trigger_warehouse_sync(
    user: AuthenticatedUser = Depends(get_current_user),
    organization_id: str = Query(
        None, description="Organization ID (default: foundation_organization)"
    ),
) -> WarehouseSyncResponse:
    """
    Trigger manual warehouse sync from NATS

    This will:
    1. Fetch all products from NATS
    2. Update warehouse with latest data
    3. Fetch metadata for all products
    4. Return sync statistics
    """
    try:
        logger.info(f"ADMIN: Manual warehouse sync triggered by user_id={user.id}")

        org_id = organization_id or config.foundation_organization

        # Run the sync job with the authenticated user in a new event loop context
        # This prevents async session conflicts
        results = await asyncio.create_task(
            run_full_warehouse_sync(organization_id=org_id, user=user)
        )

        if "error" in results:
            return WarehouseSyncResponse(
                status="error",
                message=f"Warehouse sync failed: {results['error']}",
                details=results,
            )

        return WarehouseSyncResponse(
            status="success",
            message="Warehouse sync completed successfully",
            details=results,
        )

    except Exception as e:
        logger.error(f"ADMIN: Error during manual warehouse sync: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Warehouse sync failed: {str(e)}",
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
