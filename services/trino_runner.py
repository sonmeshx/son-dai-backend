import asyncio
import logging

logger = logging.getLogger(__name__)

class TrinoRunner:
    def __init__(self):
        self._conn = None  # Assuming a connection attribute

    def __del__(self):
        """
        Destructor to ensure connection is closed when object is garbage collected.
        """
        # Create a task to close the connection if it exists
        if self._conn:
            try:
                # Try to get the current running loop
                try:
                    loop = asyncio.get_running_loop()
                    if loop.is_running():
                        loop.create_task(self.close())
                        logger.info("Created task to close Trino connection during cleanup")
                    else:
                        logger.warning("Cannot close Trino connection during cleanup - event loop not running")
                except RuntimeError:
                    # No running event loop
                    logger.warning("Cannot close Trino connection during cleanup - no running event loop")
            except Exception as e:
                logger.error(f"Error creating close task during cleanup: {str(e)}") 