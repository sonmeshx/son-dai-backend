from odmantic import AIOEngine
from motor.motor_asyncio import AsyncIOMotorClient

class DatabaseBase:
    client = AsyncIOMotorClient("mongodb://localhost:27017")  # Adjust the connection string as needed
    engine = AIOEngine(client=client, database="your_database_name") 