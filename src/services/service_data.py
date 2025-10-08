import logging

from sqlalchemy.ext.asyncio import AsyncSession

from nats_models import QueryResponse
from src.config import config
from src.models.sql_metric_value import MetricValue
from src.models.sql_task_registry import TaskResponse
from src.models.sql_users import AuthenticatedUser

from ..services.service_cache import CacheService
from ..sources.nats import NATSService

logger = logging.getLogger(__name__)


class DataQueryService:
    """Service for handling data queries and caching"""

    def __init__(
        self,
        session: AsyncSession,
        nats_service: NATSService,
    ):
        self.session = session
        self.nats_service = nats_service
        self.cache_service = CacheService(session)

    async def query(
        self,
        user: AuthenticatedUser,
        sql_query: str,
    ) -> TaskResponse:
        """Query the data"""
        callback = self._create_data_callback(sql_query)
        return await self.nats_service.execute_query_task(
            user,
            sql_query,
            callback,
        )

    def _create_data_callback(self, sql_query: str):
        """Create a callback function to parse query results and extract the value"""

        def parse_value_callback(response: QueryResponse):
            """Parse the query response and extract the value"""
            logger.info(f"Received response for {sql_query}: {response.status}")
            logger.debug(f"Response data: {response.data}")
            return response.data

        return parse_value_callback

    def _create_value_parsing_callback(self, table_name: str):
        """Create a callback function to parse query results and extract the value"""

        def parse_value_callback(response: QueryResponse):
            """Parse the query response and extract the value"""
            logger.info(f"Received response for {table_name}: {response.status}")
            logger.debug(f"Response data: {response.data}")

            if response.status != "success":
                raise ValueError(
                    f"Query failed for {table_name}: {response.error_message}"
                )

            if not response.data:
                raise ValueError(f"No data returned for {table_name}")

            # Extract the value from the query result
            if not isinstance(response.data, dict) or "rows" not in response.data:
                raise ValueError(
                    f"Invalid data format for {table_name}: {response.data}"
                )

            rows = response.data["rows"]
            if not isinstance(rows, list) or len(rows) == 0:
                raise ValueError(f"No rows in result for {table_name}: {rows}")

            first_row = rows[0]
            if not isinstance(first_row, list) or len(first_row) == 0:
                raise ValueError(f"Empty row in result for {table_name}: {first_row}")

            value = first_row[0]

            # Create MetricValue object with the parsed value
            logger.info(f"Successfully parsed value {value} for {table_name}")
            return MetricValue(value=value)

        return parse_value_callback

    async def get_quality_score(
        self,
        user: AuthenticatedUser,
        product_uuid: str,
        organization_id: str | None = None,
    ) -> float:
        """
        Get the quality score for a product using NATS service

        Args:
            user: The authenticated user
            product_uuid: The product UUID
            organization_id: The organization ID (default: from config)

        Returns:
            The quality score as a float between 0 and 100
        """
        if not isinstance(self.nats_service, NATSService):
            raise ValueError("Quality score queries require NATS service")

        return await self.nats_service.get_quality_score(
            user=user,
            product_uuid=product_uuid,
            organization_id=organization_id or config.foundation_organization,
        )
