import sys

sys.dont_write_bytecode = True
sys.path.append("../src")
sys.path.append("src")

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient
import os
from odmantic import AIOEngine

import pytest
from main import app
from httpx import AsyncClient


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="session")
async def client():
    async with AsyncClient(app=app, base_url="http://test") as client:
        print("Client is ready")
        yield client
