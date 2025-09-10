import sys

import pytest
from httpx import AsyncClient

from src.main import app

sys.dont_write_bytecode = True
sys.path.append("../src")
sys.path.append("src")


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="session")
async def client():
    async with AsyncClient(app=app, base_url="http://test") as client:
        # print("Client is ready")  # Commented out debug print
        yield client
