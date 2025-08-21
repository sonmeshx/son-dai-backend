import asyncio
import logging
from async_mongo_client import engine
from models.dashboard_models import Dashboard, Tile

logger = logging.getLogger(__name__)


async def create_text_indexes():
    """
    Create text indexes on the Dashboard and Tile collections to support text search
    These should be run when the application starts
    """
    logger.info("Setting up MongoDB text indexes for search...")

    try:
        # Create text index for Dashboard collection
        dashboard_collection = engine.get_collection(Dashboard)
        await dashboard_collection.create_index(
            [
                ("name", "text"),
                ("description", "text"),
                ("tags", "text"),
                ("metadata", "text"),
            ],
            name="dashboard_text_search",
        )
        logger.info("Created text index for Dashboard collection")

        # Create text index for Tile collection
        tile_collection = engine.get_collection(Tile)
        await tile_collection.create_index(
            [
                ("name", "text"),
                ("description", "text"),
                ("product_name", "text"),
                ("tags", "text"),
            ],
            name="tile_text_search",
        )
        logger.info("Created text index for Tile collection")

        logger.info("MongoDB text indexes setup complete")
    except Exception as e:
        logger.error(f"Error setting up MongoDB text indexes: {e}")
        raise


async def main():
    await create_text_indexes()


if __name__ == "__main__":
    asyncio.run(main())
