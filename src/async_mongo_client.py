from motor.motor_asyncio import AsyncIOMotorClient
from odmantic import AIOEngine
from config import config
import asyncio
import logging
import threading
import concurrent.futures

logger = logging.getLogger(__name__)

mongo_uri = config.mongo_uri

client = AsyncIOMotorClient(mongo_uri)

engine = AIOEngine(client=client, database=config.mongo_database)

def sync_find_one(model, query=None):
    """
    Synchronous wrapper for engine.find_one() that handles event loop issues
    by using a thread-based approach that doesn't interfere with Streamlit's event loop
    """
    # Define a function that runs in a separate thread with its own event loop
    def thread_task():
        async def _find_one():
            # Create a fresh client connection to avoid potential shared event loop issues
            temp_client = AsyncIOMotorClient(mongo_uri)
            temp_engine = AIOEngine(client=temp_client, database=config.mongo_database)
            
            try:
                # Use the temporary engine to make the query
                result = await temp_engine.find_one(model, query)
                return result
            except Exception as e:
                logger.error(f"Error in sync_find_one: {e}")
                raise
            finally:
                # Ensure we close the temporary client
                temp_client.close()
                
        # Create a new event loop for this thread
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(_find_one())
        finally:
            loop.close()
    
    # Run the thread task in a separate thread
    with concurrent.futures.ThreadPoolExecutor() as executor:
        future = executor.submit(thread_task)
        try:
            return future.result(timeout=30)  # 30 second timeout
        except concurrent.futures.TimeoutError:
            logger.error("MongoDB query timed out after 30 seconds")
            return None
        except Exception as e:
            logger.error(f"Error executing MongoDB query: {e}")
            return None
