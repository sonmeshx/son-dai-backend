from odmantic import AIOEngine
from motor.motor_asyncio import AsyncIOMotorClient
from async_mongo_client import engine
async def get_engine() -> AIOEngine:
    return engine