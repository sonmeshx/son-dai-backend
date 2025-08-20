import sys

from dotenv import load_dotenv

sys.dont_write_bytecode = True
load_dotenv()

from fastapi import FastAPI, Security
from .auth import VerifyToken

# from routes.dashboard_routes import router as dashboard_router
# from routes.text2sql_routes import router as text2sql_router
# from routes.mcp_text2sql_routes import router as mcp_text2sql_router
# from routes.user_routes import router as user_router
# from routes.auth_routes import router as auth_router
# from routes.llm_conversation import router as llm_conversation_router

# SQLModel routes
# from routes.sql_user_routes import router as sql_user_router

from contextlib import asynccontextmanager  
from fastapi.responses import JSONResponse
import logging
# from tasks.dashboard_cache import start_cache_tasks
from fastapi.middleware.cors import CORSMiddleware
# Database imports are handled in lifespan
# from text2sql.text2sql import cleanup_global_converter
from config import config
from fastapi.routing import APIRouter

# Additional imports can be added as needed



# Configure logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
)
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan setup and teardown"""
    logger.info("Starting application...")
    
    # Initialize PostgreSQL database and create tables
    from db.database import create_db_and_tables_async, check_async_database_connection
    try:
        # Check database connection
        if await check_async_database_connection():
            logger.info("PostgreSQL connection established")
            
            # Create database tables
            await create_db_and_tables_async()
            logger.info("PostgreSQL tables created/verified")
        else:
            logger.error("Failed to connect to PostgreSQL database")
    except Exception as e:
        logger.error(f"PostgreSQL initialization failed: {e}")
    
    # # Start cache tasks if available
    # try:
    #     await start_cache_tasks()
    #     logger.info("Cache tasks started")
    # except Exception as e:
    #     logger.warning(f"Cache tasks failed to start: {e}")
    
    # Application is now running
    yield
    
    
    logger.info("Shutting down application...")

docs_config = {
    "docs_url": "/docs",
    "redoc_url": "/redoc", 
    "openapi_url": "/openapi.json"
}

app = FastAPI(
    root_path="", 
    title="DAI API", 
    version="2.0", 
    lifespan=lifespan,
    servers=[{"url": "http://localhost:8000"}],
    **docs_config
)
auth = VerifyToken() # 👈 Get a new instance

# CORS middleware  
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Update this for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include additional routers as needed
# app.include_router(dashboard_router)
# app.include_router(user_router)
# app.include_router(text2sql_router)
# app.include_router(llm_conversation_router)
# app.include_router(mcp_text2sql_router)

# Include SQLModel routes
# app.include_router(sql_user_router)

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
#                 raise HTTPException(status_code=400, detail=f"Invalid entity_type: {entity_type}")
#         else:
#             # Search all entity types
#             results["dashboards"] = await llm_service.search_dashboards(query)
#             results["tiles"] = await llm_service.search_tiles(query)
#             results["products"] = await llm_service.search_data_products(query)
        
#         return {
#             "query": query,
#             "results": results
#         }
#     except Exception as e:
#         logger.error(f"Error performing unified search: {e}")
#         raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")

# Include the semantic router with JWT authentication
# app.include_router(semantic_router, prefix="/api/v1/semantic", tags=["semantic-search"], dependencies=[Depends(get_current_user)])

@app.get("/")
async def read_root(auth_result: dict = Security(auth.verify)):
    return {"message": f"Hello, {auth_result['sub']}, we're at version 2025-05-12"}

@app.get("/health")
async def health_check():
    """Public health check endpoint"""
    return {
        "status": "healthy",
        "environment": getattr(config, 'env', 'unknown'),
        "debug": getattr(config, 'debug', False),
        "docs_enabled": app.docs_url is not None,
        "docs_url": app.docs_url,
        "redoc_url": app.redoc_url,
        "openapi_url": app.openapi_url,
        "all_routes": [{"path": route.path, "methods": getattr(route, 'methods', [])} for route in app.routes]
    }
