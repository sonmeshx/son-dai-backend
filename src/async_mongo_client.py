from motor.motor_asyncio import AsyncIOMotorClient
import os
from dotenv import load_dotenv
from models.schemas import Organization
from odmantic import AIOEngine
# Load environment variables from .env
load_dotenv()

# Get the MongoDB connection string from the environment variable
mongo_uri = os.getenv("MONGO_URI")

# Create the asynchronous MongoDB client
client = AsyncIOMotorClient(mongo_uri)

engine = AIOEngine(client=client, database="db2")

# Access the database
# db = client["mydatabase"] 