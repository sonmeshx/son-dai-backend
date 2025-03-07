from motor.motor_asyncio import AsyncIOMotorClient
from odmantic import AIOEngine
from config import config

mongo_uri = config.mongo_uri

client = AsyncIOMotorClient(mongo_uri)

engine = AIOEngine(client=client, database=config.mongo_database)
