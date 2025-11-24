import logging
from contextlib import asynccontextmanager

import colorlog
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .config import config
from .db.database import create_db_and_tables_async
from .routes.admin_warehouse import router as admin_warehouse_router
from .routes.conversations import router as conversation_router
from .routes.dashboards import router as dashboard_router
from .routes.data import router as data_router
from .routes.me import router as me_router
from .routes.metrics import router as metrics_router
from .routes.organizations import router as organization_router
from .routes.products import router as products_router
from .routes.shared_dashboards import router as shared_dashboard_router
from .routes.tiles import router as tiles_router
from .ttyd.routes import router as ttyd_router
from .utils.auth import public_endpoint

load_dotenv()

# Configure colorful logging with enhanced visibility
handler = colorlog.StreamHandler()
handler.setFormatter(
    colorlog.ColoredFormatter(
        "%(log_color)s%(levelname)-8s%(reset)s│ %(cyan)s%(asctime)s%(reset)s │ %(purple)s%(name)s%(reset)s │ %(message)s",
        datefmt="%H:%M:%S",
        reset=True,
        log_colors={
            "DEBUG": "cyan",
            "INFO": "green",
            "WARNING": "yellow",
            "ERROR": "red",
            "CRITICAL": "white,bg_red",
        },
        style="%",
        no_color=False,
        force_color=False,
    )
)

# Configure root logger
logging.basicConfig(level=logging.INFO, handlers=[handler])

# Disable colored exceptions in traceback - use plain formatting
import sys
sys.excepthook = sys.__excepthook__

# Disable SQLAlchemy engine logging
logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
logging.getLogger("sqlalchemy.dialects").setLevel(logging.WARNING)
logging.getLogger("sqlalchemy.pool").setLevel(logging.WARNING)

# Disable httpcore verbose DEBUG logs
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("httpcore.connection").setLevel(logging.WARNING)
logging.getLogger("httpcore.http11").setLevel(logging.WARNING)

# Disable asyncpg verbose DEBUG logs
logging.getLogger("asyncpg").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan setup and teardown"""
    logger.info("Starting application...")

    # Initialize PostgreSQL
    try:
        await create_db_and_tables_async()
        logger.info("PostgreSQL tables created/verified")
    except Exception as e:
        logger.error(f"PostgreSQL initialization failed: {e}")

    # Initialize NATS connection early
    nats_client = None
    try:
        from .sources.nats.singleton import get_nats_client
        nats_client = await get_nats_client()
        logger.info("NATS client initialized and connected")
    except Exception as e:
        logger.error(f"NATS initialization failed: {e}")
        logger.warning("Application will attempt to connect to NATS on first use")

    # Note: Warehouse sync is handled by cron job (scripts/sync_warehouse.py)
    # API will automatically fall back to NATS if warehouse is empty
    logger.info("WAREHOUSE: Sync is managed by cron job during non-peak hours")

    yield

    # Cleanup on shutdown
    logger.info("Shutting down application...")
    if nats_client:
        try:
            from .sources.nats.singleton import close_nats_client
            await close_nats_client()
            logger.info("NATS client disconnected gracefully")
        except Exception as e:
            logger.error(f"Error closing NATS connection: {e}")


docs_config = {
    "docs_url": "/docs",
    "redoc_url": "/redoc",
    "openapi_url": "/openapi.json",
}


app = FastAPI(
    root_path="",
    title="DAI API",
    version="2.0",
    lifespan=lifespan,
    **docs_config,
    # Add global dependencies for authentication
    # dependencies=[Depends(get_current_user)],
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # TODO: change to config.cors_origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(me_router)
app.include_router(organization_router)
app.include_router(dashboard_router)
app.include_router(shared_dashboard_router)
app.include_router(metrics_router)
app.include_router(products_router)
app.include_router(tiles_router)
app.include_router(data_router)
app.include_router(conversation_router)
app.include_router(admin_warehouse_router)
app.include_router(ttyd_router)


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time communication"""
    await websocket.accept()
    try:
        while True:
            # Receive message from client
            data = await websocket.receive_text()
            logger.info(f"Received message: {data}")

            # # Echo the message back to the client
            # await websocket.send_text(f"Message received: {data}")

    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        await websocket.close()


@app.get("/health")
@public_endpoint()
async def health_check():
    """Public health check endpoint"""
    return {
        "status": "healthy",
        "environment": getattr(config, "env", "unknown"),
        "debug": getattr(config, "debug", False),
        "docs_enabled": app.docs_url is not None,
        "docs_url": app.docs_url,
        "redoc_url": app.redoc_url,
        "openapi_url": app.openapi_url,
    }
