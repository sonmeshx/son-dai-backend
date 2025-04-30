from motor.motor_asyncio import AsyncIOMotorClient
from odmantic import AIOEngine
from config import config
import logging
from bson.codec_options import UuidRepresentation

logger = logging.getLogger(__name__)

mongo_uri = config.mongo_uri

# Create a new client and engine
def create_client_and_engine():
    client = AsyncIOMotorClient(mongo_uri, uuidRepresentation='standard')
    engine = AIOEngine(client=client, database=config.mongo_database)
    return client, engine


# Initialize the client and engine
client, engine = create_client_and_engine()

# Function to recreate the client and engine
async def recreate_client():
    global client, engine
    try:
        # Create new client and engine
        new_client, new_engine = create_client_and_engine()
        
        # Only close old client if it exists and is different from the new one
        if client and client != new_client:
            await client.close()
        
        # Update global variables
        client = new_client
        engine = new_engine
        return engine
    except Exception as e:
        # If something goes wrong, try to create a fresh client
        client, engine = create_client_and_engine()
        return engine