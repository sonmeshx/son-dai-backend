"""
Quality Score Handler for NATS

This module handles quality score retrieval via NATS.
"""

import asyncio
import logging
from typing import TYPE_CHECKING

from nats_models import QueryResponse
from src.models.sql_users import AuthenticatedUser

if TYPE_CHECKING:
    from .service import NATSService

# Set up logger
logger = logging.getLogger(__name__)


class QualityScoreHandler:
    """Handler for quality score operations via NATS"""

    def __init__(self, nats_service: "NATSService"):
        self.nats_service = nats_service

    async def get_quality_score(
        self,
        user: AuthenticatedUser,
        catalog: str,
        db_schema: str,
        table_name: str,
        quality_table_suffix: str = "_validations",
    ) -> float:
        """Get the quality score for a table via NATS"""
        try:
            # Build the quality query - only use the latest regardless of date
            quality_table = f"_{table_name}{quality_table_suffix}"
            query = f"""
            SELECT CAST(success_percent AS DOUBLE) as quality_score
            FROM {catalog}.{db_schema}.{quality_table}
            WHERE created_at = (
                SELECT MAX(created_at)
                FROM {catalog}.{db_schema}.{quality_table}
            )
            """

            # Create a callback to parse the quality score from the response
            def parse_quality_score_callback(response: QueryResponse) -> float:
                """Parse the query response and extract the quality score"""
                logger.info(
                    f"Received quality score response for {table_name}: "
                    f"{response.status}"
                )
                logger.info(f"Response data: {response.data}")

                if response.status != "success":
                    raise ValueError(
                        f"Quality score query failed for {table_name}: "
                        f"{response.error_message}"
                    )

                if not response.data:
                    raise ValueError(f"No quality score data returned for {table_name}")

                # Extract the quality score from the query result
                if not isinstance(response.data, list) or len(response.data) == 0:
                    raise ValueError(
                        f"Invalid quality score data format for {table_name}: "
                        f"{response.data}"
                    )

                first_row = response.data[0]
                if not isinstance(first_row, dict) or "quality_score" not in first_row:
                    raise ValueError(
                        f"Quality score not found in result for {table_name}: "
                        f"{first_row}"
                    )

                quality_score = first_row["quality_score"]
                if quality_score is None:
                    raise ValueError(f"Quality score is None for {table_name}")

                logger.info(
                    f"Successfully parsed quality score {quality_score} "
                    f"for {table_name}"
                )
                return float(quality_score)

            # Execute the query task and wait for completion
            task_response = await self.nats_service.query_handler.execute_query_task(
                user, query, parse_quality_score_callback
            )

            # For now, we need to poll for the result since this is async
            # In a real implementation, you might want to implement a
            # synchronous wait mechanism
            if not self.nats_service.tasks_service:
                raise ValueError("Tasks service not available for quality score query")

            max_wait_time = 30  # 30 seconds timeout
            poll_interval = 1  # 1 second polling interval

            for _ in range(max_wait_time):
                result = await self.nats_service.tasks_service.get_task_result(
                    user, task_response.task_id
                )
                if result and hasattr(result, "data") and result.data is not None:
                    # The callback should have already parsed the data into a float
                    return result.data
                await asyncio.sleep(poll_interval)

            raise TimeoutError(f"Quality score query timed out for {table_name}")
        except Exception as e:
            logger.error(f"Error getting quality score for {table_name}: {e}")
            raise
