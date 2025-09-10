import logging
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .config import config
from .db.database import create_db_and_tables_async
from .routes.dashboards import router as dashboard_router
from .routes.data import router as data_router
from .routes.me import router as me_router
from .routes.metrics import router as metrics_router
from .routes.organizations import router as organization_router
from .routes.products import router as products_router
from .routes.tiles import router as tiles_router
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
    servers=[{"url": "http://localhost:8000"}],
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

# Include additional routers as needed
# app.include_router(dashboard_router)
# app.include_router(text2sql_router)
# app.include_router(llm_conversation_router)
# app.include_router(mcp_text2sql_router)

app.include_router(me_router)
app.include_router(organization_router)
app.include_router(dashboard_router)
app.include_router(metrics_router)
app.include_router(products_router)
app.include_router(tiles_router)
app.include_router(data_router)
# Semantic search functionality can be added here when needed
# semantic_router = APIRouter()

# @semantic_router.get("/search")
# async def unified_semantic_search(
#     query: str = Query(..., description="Natural language search query"),
#     entity_type: Optional[str] = Query(None, description="Optional filter by entity type (dashboard, tile, product)")
# ):
#     """
#     Unified semantic search across all entities.
#     Authentication is handled at the router level.
#     """
#     try:
#         llm_service = get_llm_query_service()
#         results = {}

#         # Search based on entity type filter
#         if entity_type:
#             if entity_type.lower() == "dashboard":
#                 results["dashboards"] = await llm_service.search_dashboards(query)
#             elif entity_type.lower() == "tile":
#                 results["tiles"] = await llm_service.search_tiles(query)
#             elif entity_type.lower() == "product":
#                 results["products"] = await llm_service.search_data_products(query)
#             else:
#                 raise HTTPException(
#                     status_code=400, detail=f"Invalid entity_type: {entity_type}"
#                 )
#         else:
#             # Search all entity types
#             results = {}
#             if query:
#                 results["dashboards"] = await llm_service.search_dashboards(query)
#                 results["tiles"] = await llm_service.search_tiles(query)
#                 results["products"] = await llm_service.search_data_products(query)
#         return results
#     except Exception as e:
#         logger.error(f"Error performing unified search: {e}")
#         raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")

# # Include the semantic router with JWT authentication
# app.include_router(
#     semantic_router,
#     prefix="/api/v1/semantic",
#     tags=["semantic-search"],
#     dependencies=[Depends(get_current_user)]
# )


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
