from pymongo import MongoClient
import os
from dotenv import load_dotenv

# Load environment variables from .env
load_dotenv()

# Get the MongoDB connection string from the environment variable
mongo_uri = os.getenv("MONGO_URI")

# Create the MongoDB client
client = MongoClient(mongo_uri)

# Access the database
db = client["mydatabase"] 