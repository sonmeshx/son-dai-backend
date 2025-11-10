import logging
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .config import config
from .db.database import create_db_and_tables_async, get_async_session_context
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
from .services.service_product_warehouse import ProductWarehouseService
from .tasks.product_warehouse_sync import run_full_warehouse_sync
from .utils.auth import public_endpoint

load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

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
    try:
        await create_db_and_tables_async()
        logger.info("PostgreSQL tables created/verified")
    except Exception as e:
        logger.error(f"PostgreSQL initialization failed: {e}")

    # Check if warehouse needs initial sync
    try:
        async with get_async_session_context() as session:
            warehouse_service = ProductWarehouseService(session)
            org_id = config.foundation_organization

            # Check if warehouse is empty
            products = await warehouse_service.get_products_by_organization(
                org_id, include_inactive=True
            )

            if not products:
                logger.info("=" * 80)
                logger.info("WAREHOUSE: Empty on startup - triggering initial sync")
                logger.info("=" * 80)

                # Run initial sync (will run in background)
                sync_result = await run_full_warehouse_sync(organization_id=org_id)

                if "error" in sync_result:
                    logger.error(
                        f"WAREHOUSE: Initial sync failed: {sync_result['error']}"
                    )
                else:
                    logger.info(
                        f"WAREHOUSE: Initial sync completed successfully: {sync_result}"
                    )
            else:
                logger.info(
                    f"WAREHOUSE: Found {len(products)} products, skipping initial sync"
                )

    except Exception as e:
        logger.warning(f"WAREHOUSE: Could not check/sync warehouse on startup: {e}")
        logger.warning("WAREHOUSE: API will fall back to NATS until manual sync")

    yield
    logger.info("Shutting down application...")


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
