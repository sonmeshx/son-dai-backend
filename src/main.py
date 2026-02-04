import logging
from contextlib import asynccontextmanager

import colorlog
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine, inspect, text

from .config import config
from .db.database import DATABASE_URL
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
from .ttyd.routes import router as ttyd_router, admin_router as ttyd_admin_router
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

# Global scheduler instance
scheduler: AsyncIOScheduler = None


async def scheduled_warehouse_sync():
    """Scheduled task to sync warehouse data from NATS"""
    from .tasks.product_warehouse_sync import run_full_warehouse_sync

    logger.info("SCHEDULER: Starting scheduled warehouse sync...")
    try:
        results = await run_full_warehouse_sync(
            session=None,
            organization_id=config.foundation_organization,
            user=None,
        )

        if "error" in results:
            logger.error(f"SCHEDULER: Warehouse sync failed: {results['error']}")
        else:
            products_sync = results.get("products_sync", {})
            logger.info(
                f"SCHEDULER: Warehouse sync completed - "
                f"total: {products_sync.get('products_total', 0)}, "
                f"created: {products_sync.get('products_created', 0)}, "
                f"updated: {products_sync.get('products_updated', 0)}"
            )
    except Exception as e:
        logger.error(f"SCHEDULER: Warehouse sync error: {e}", exc_info=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan setup and teardown"""
    global scheduler
    logger.info("Starting application...")

    # Verify database migrations are up to date
    try:
        db_engine = create_engine(DATABASE_URL)
        with db_engine.connect() as conn:
            inspector = inspect(conn)
            tables = inspector.get_table_names()

            if not tables:
                raise RuntimeError(
                    "Database is empty. Please run migrations first: uv run alembic upgrade head"
                )

            if "alembic_version" not in tables:
                raise RuntimeError(
                    "Database exists but alembic_version table is missing. "
                    "Please run migrations: uv run alembic upgrade head"
                )

            # Check current migration version
            result = conn.execute(text("SELECT version_num FROM alembic_version"))
            version = result.scalar()
            logger.info(f"PostgreSQL connected (migration: {version})")
    except RuntimeError:
        raise
    except Exception as e:
        logger.error(f"PostgreSQL connection failed: {e}")

    # Initialize NATS connection early
    nats_client = None
    try:
        from .sources.nats.singleton import get_nats_client
        nats_client = await get_nats_client()
        logger.info(f"NATS connected to {nats_client.server_url} (prefix={nats_client.subject_prefix})")
    except Exception as e:
        logger.error(f"NATS initialization failed: {e}")
        logger.warning("Application will attempt to connect to NATS on first use")

    # Initialize scheduler for warehouse sync (every 4 hours)
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        scheduled_warehouse_sync,
        trigger=IntervalTrigger(hours=4),
        id="warehouse_sync",
        name="Warehouse Sync (every 4 hours)",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("SCHEDULER: Warehouse sync scheduled to run every 4 hours")

    yield

    # Cleanup on shutdown
    logger.info("Shutting down application...")

    if scheduler:
        scheduler.shutdown(wait=False)
        logger.info("SCHEDULER: Shutdown complete")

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
app.include_router(ttyd_admin_router)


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
