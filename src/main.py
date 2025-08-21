from typing_extensions import Annotated

from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, Security, Depends
from fastapi.routing import APIRouter
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager  
import logging

from db.database import create_db_and_tables_async
from .auth import VerifyToken, UserToken

from sqlmodel import Field, SQLModel, create_engine, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from config import config
from db.database import get_async_session

from routes.users import router as user_router  

# from routes.dashboard_routes import router as dashboard_router
# from routes.text2sql_routes import router as text2sql_router
# from routes.mcp_text2sql_routes import router as mcp_text2sql_router
# from routes.user_routes import router as user_router
# from routes.llm_conversation import router as llm_conversation_router

# from routes.sql_user_routes import router as sql_user_router

# from tasks.dashboard_cache import start_cache_tasks
# Database imports are handled in lifespan
# from text2sql.text2sql import cleanup_global_converter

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
    "openapi_url": "/openapi.json"
}


SessionDep = Annotated[AsyncSession, Depends(get_async_session)]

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
# app.include_router(text2sql_router)
# app.include_router(llm_conversation_router)
# app.include_router(mcp_text2sql_router)

app.include_router(user_router)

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
async def root(user: UserToken = Security(auth.verify)):
    print(user)
    return {"message": f"Hello, {user.sub}, we're at version 2025-05-12"}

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
        "openapi_url": app.openapi_url
    }
