from motor.motor_asyncio import AsyncIOMotorClient
import os
from dotenv import load_dotenv
from odmantic import AIOEngine

load_dotenv()

mongo_uri = os.getenv("MONGO_URI")

client = AsyncIOMotorClient(mongo_uri)

engine = AIOEngine(client=client, database="db2")
