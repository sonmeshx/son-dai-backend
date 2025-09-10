"""
NATS Service Base

This module provides the base NATS service for handling asynchronous communication.
"""

import asyncio
import logging
from typing import Any, Callable, Dict, Optional

from foundation.models.dpmetadataviewdata import DPMetadataViewData
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.sql_task_registry import TaskId, TaskResponse
from src.models.sql_users import AuthenticatedUser
from src.services.service_tasks import TasksService

from .client import NATSClient
from .product_metadata_handler import ProductMetadataHandler
from .products_handler import ProductsHandler
from .quality_score_handler import QualityScoreHandler
from .query_handler import QueryHandler

# Set up logger
logger = logging.getLogger(__name__)


class NATSService:
    """Service for interacting with NATS for query execution"""

    def __init__(self, nats_client: NATSClient, session: Optional[AsyncSession] = None):
        self.nats_client = nats_client
        self.session = session
        self.tasks_service = TasksService(session) if session else None
        self._response_handlers: Dict[str, Callable] = {}

        # Initialize handlers
        self.quality_score_handler = QualityScoreHandler(self)
        self.products_handler = ProductsHandler(self)
        self.product_metadata_handler = ProductMetadataHandler(self)
        self.query_handler = QueryHandler(self)

    async def get_query_result(
        self, user: AuthenticatedUser, task_id: TaskId
    ) -> Dict[str, Any]:
        """Get result for a completed query task"""
        try:
            if not self.tasks_service:
                return {"status": "error", "message": "Tasks service not available"}

            result = await self.tasks_service.get_task_result(
                user=user, task_id=task_id
            )
            if not result:
                return {"status": "not_found", "message": f"Task {task_id} not found"}

            # Convert result to dict format
            if hasattr(result, "model_dump"):
                return result.model_dump()
            elif hasattr(result, "dict"):
                return result.dict()
            else:
                # If it's already a dict or other serializable type
                return {"status": "success", "data": result}

        except Exception as e:
            logger.error(f"Error getting query result for task {task_id}: {e}")
            return {"status": "error", "message": str(e)}

    async def cleanup(self) -> None:
        """Clean up resources"""
        try:
            # Clear response handlers
            self._response_handlers.clear()

            # Disconnect from NATS
            await self.nats_client.disconnect()

            logger.info("NATS service cleanup completed")

        except Exception as e:
            logger.error(f"Error during NATS service cleanup: {e}")

    # Delegate methods to handlers
    async def get_quality_score(
        self,
        user: AuthenticatedUser,
        catalog: str,
        db_schema: str,
        table_name: str,
        quality_table_suffix: str = "_validations",
    ) -> float:
        """Get the quality score for a table via NATS"""
        return await self.quality_score_handler.get_quality_score(
            user, catalog, db_schema, table_name, quality_table_suffix
        )

    async def get_products_by_organization(
        self,
        user: AuthenticatedUser,
        organization_id: str = "root",
        timeout: float = 10.0,
    ) -> Any:
        """Get all products for a specific organization via NATS"""
        return await self.products_handler.get_products_by_organization(
            user, organization_id, timeout
        )

    async def get_product_metadata(
        self,
        user: AuthenticatedUser,
        product_uuid: str,
        organization_id: str = "root",
        timeout: float = 10.0,
    ) -> DPMetadataViewData:
        """Get product metadata for a specific product UUID via NATS"""
        return await self.product_metadata_handler.get_product_metadata(
            user=user,
            product_uuid=product_uuid,
            organization_id=organization_id,
            timeout=timeout,
        )

    async def execute_query_task(
        self,
        user: AuthenticatedUser,
        sql_query: str,
        callback: Callable[[Any], Any],
    ) -> TaskResponse:
        """Execute SQL query asynchronously via NATS and return task ID"""
        return await self.query_handler.execute_query_task(user, sql_query, callback)

    async def execute_query(
        self,
        user: AuthenticatedUser,
        sql_query: str,
    ) -> Any:
        """Execute SQL query synchronously via NATS and return results"""

        # Create a simple callback that just returns the data
        def simple_callback(response):
            if response.status == "success":
                return response.data
            else:
                raise ValueError(f"Query failed: {response.error_message}")

        # Execute the query task
        task_response = await self.execute_query_task(user, sql_query, simple_callback)

        # Wait for the result
        if not self.tasks_service:
            raise ValueError("Tasks service not available for synchronous query")

        max_wait_time = 30  # 30 seconds timeout
        poll_interval = 1  # 1 second polling interval

        for _ in range(max_wait_time):
            result = await self.tasks_service.get_task_result(
                user, task_response.task_id
            )
            if result and hasattr(result, "data") and result.data is not None:
                return result.data
            await asyncio.sleep(poll_interval)

        raise TimeoutError("Query execution timed out")


# Factory function for creating NATS service
def create_nats_service(session: Optional[AsyncSession] = None) -> NATSService:
    """Create a NATS service instance"""
    nats_client = NATSClient()
    return NATSService(nats_client, session)
