import sys

from dotenv import load_dotenv

sys.dont_write_bytecode = True
load_dotenv()


from fastapi import FastAPI, Depends, status, Request, HTTPException
from routes.dashboard_routes import router as dashboard_router, cleanup_dashboard_service, Query, get_llm_query_service
from routes.text2sql_routes import router as text2sql_router
from routes.mcp_text2sql_routes import router as mcp_text2sql_router
from routes.user_routes import router as user_router
from routes.feedback_routes import router as feedback_router
from routes.auth_routes import router as auth_router
# from routes.mcp import router as mcp_router  # Removed: MCP is internal only

from contextlib import asynccontextmanager  
from fastapi.responses import JSONResponse
import logging
from tasks.dashboard_cache import start_cache_tasks
from fastapi.middleware.cors import CORSMiddleware
from services.migration import MigrationService, run_migrations
from async_mongo_client import engine
from auth import get_current_user
from tokens import AuthorizationRequiredError, InvalidAuthorizationError, ExpiredAuthorizationError, InsufficientPermissionsError
from services.postgres_service import postgres_service
from text2sql.text2sql import cleanup_global_converter
from starlette.middleware.sessions import SessionMiddleware
from config import config
from fastapi.routing import APIRouter
from routes.llm_conversation import router as llm_conversation_router
from typing import Optional
import time
from uuid import UUID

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
    
    # Initialize PostgreSQL connection pool
    await postgres_service.init_pool()
    logger.info("PostgreSQL connection pool initialized")
    
    # Run migrations
    migration_service = MigrationService()
    await migration_service.run_migrations()
    logger.info("Dashboard migrations completed")
    
    # Run conversation migrations
    await run_migrations()
    logger.info("Conversation migrations completed")
    
    # Set up MongoDB text indexes for search
    from db.setup_text_indexes import create_text_indexes
    await create_text_indexes()
    logger.info("MongoDB text indexes set up")
    
    # Start cache tasks
    await start_cache_tasks()
    logger.info("Cache tasks started")
    
    # Application is now running
    yield
    
    # Cleanup on shutdown
    from tasks.dashboard_cache import cleanup_cache_tasks
    await cleanup_cache_tasks()
    await cleanup_dashboard_service()
    await cleanup_global_converter()
    await postgres_service.close()
    logger.info("Shutting down application...")

docs_config = {
    "docs_url": "/docs",
    "redoc_url": "/redoc", 
    "openapi_url": "/openapi.json"
}

app = FastAPI(
    root_path="", 
    title="Mini-Foundation API", 
    version="2.0", 
    lifespan=lifespan,
    redirect_slashes=False,  # Disable automatic redirect for URLs without trailing slash
    **docs_config
)

# CORS middleware  
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Update this for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Add session middleware for Auth0 authentication
app.add_middleware(
    SessionMiddleware,
    secret_key=config.secret_key,
    session_cookie="meshx_session",
    max_age=3600  # 1 hour
)

# # Keycloak configuration
# KEYCLOAK_SERVER_URL = "http://localhost:8080"
# REALM_NAME = "foundation"
# CLIENT_ID = "FastAPI-keycloak"
# CLIENT_SECRET = "kAEsOOwmURDQFmsLzMLlkj8sk6ipLE3R"
# REDIRECT_URI = "http://localhost:8000/callback"

# # OAuth2 configuration
# oauth2_scheme = OAuth2AuthorizationCodeBearer(
#     authorizationUrl=f"{KEYCLOAK_SERVER_URL}/realms/{REALM_NAME}/protocol/openid-connect/auth",
#     tokenUrl=f"{KEYCLOAK_SERVER_URL}/realms/{REALM_NAME}/protocol/openid-connect/token"
# )

# # Function to verify the token
# def verify_token(token: str):
#     try:
#         # Fetch the public key from Keycloak
#         response = requests.get(f"{KEYCLOAK_SERVER_URL}/realms/{REALM_NAME}/protocol/openid-connect/certs")
#         jwks = response.json()
#         # Decode the token
#         decoded_token = jwt.decode(token, jwks, algorithms=["RS256"], audience="realm-management")
#         return decoded_token
#     except JWTError as e:
#         print(e)
#         raise HTTPException(
#             status_code=status.HTTP_401_UNAUTHORIZED,
#             detail="Could not validate credentials",
#             headers={"WWW-Authenticate": "Bearer"},
#         )


# Define exception handlers
@app.exception_handler(AuthorizationRequiredError)
async def authorization_required_exception_handler(request: Request, exc: AuthorizationRequiredError):
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"detail": exc.title},
        headers={"WWW-Authenticate": "Bearer"},
    )

@app.exception_handler(InvalidAuthorizationError)
async def invalid_authorization_exception_handler(request: Request, exc: InvalidAuthorizationError):
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"detail": exc.title},
        headers={"WWW-Authenticate": "Bearer"},
    )

@app.exception_handler(ExpiredAuthorizationError)
async def expired_authorization_exception_handler(request: Request, exc: ExpiredAuthorizationError):
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"detail": exc.title},
        headers={"WWW-Authenticate": "Bearer"},
    )

@app.exception_handler(InsufficientPermissionsError)
async def insufficient_permissions_exception_handler(request: Request, exc: InsufficientPermissionsError):
    return JSONResponse(
        status_code=status.HTTP_403_FORBIDDEN,
        content={"detail": exc.title, "context": exc.detail},
    )

# Register routers with appropriate authentication
# User-facing API endpoints with JWT authentication
app.include_router(dashboard_router, tags=["dashboards"], dependencies=[Depends(get_current_user)])
app.include_router(user_router, tags=["User"], dependencies=[Depends(get_current_user)])
app.include_router(text2sql_router, tags=["text2sql"], dependencies=[Depends(get_current_user)])
app.include_router(feedback_router, tags=["feedback"], dependencies=[Depends(get_current_user)])
app.include_router(llm_conversation_router, dependencies=[Depends(get_current_user)])

# Include MCP-enhanced text2sql router (internal MCP usage only)
app.include_router(mcp_text2sql_router, dependencies=[Depends(get_current_user)])

# Create a semantic search router
semantic_router = APIRouter()

@semantic_router.get("/search")
async def unified_semantic_search(
    query: str = Query(..., description="Natural language search query"),
    entity_type: Optional[str] = Query(None, description="Optional filter by entity type (dashboard, tile, product)")
):
    """
    Unified semantic search across all entities.
    Authentication is handled at the router level.
    """
    try:
        llm_service = get_llm_query_service()
        results = {}
        
        # Search based on entity type filter
        if entity_type:
            if entity_type.lower() == "dashboard":
                results["dashboards"] = await llm_service.search_dashboards(query)
            elif entity_type.lower() == "tile":
                results["tiles"] = await llm_service.search_tiles(query)
            elif entity_type.lower() == "product":
                results["products"] = await llm_service.search_data_products(query)
            else:
                raise HTTPException(status_code=400, detail=f"Invalid entity_type: {entity_type}")
        else:
            # Search all entity types
            results["dashboards"] = await llm_service.search_dashboards(query)
            results["tiles"] = await llm_service.search_tiles(query)
            results["products"] = await llm_service.search_data_products(query)
        
        return {
            "query": query,
            "results": results
        }
    except Exception as e:
        logger.error(f"Error performing unified search: {e}")
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")

# Include the semantic router with JWT authentication
app.include_router(semantic_router, prefix="/api/v1/semantic", tags=["semantic-search"], dependencies=[Depends(get_current_user)])

# Include Auth0 router - no authentication required for these endpoints
app.include_router(auth_router)

@app.get("/")
async def read_root(user: dict = Depends(get_current_user)):
    return {"message": f"Hello, {user['sub']}, we're at version 2025-05-12"}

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

@app.get("/test-postgres-only")
async def test_postgres_only():
    """Test only PostgreSQL connection - no MCP"""
    try:
        from services.postgres_service import postgres_service
        
        # Test 1: Get postgres pool
        pool = await postgres_service.pool
        
        # Test 2: Get connection
        async with pool.acquire() as pg_conn:
            # Test 3: Simple query
            result = await pg_conn.fetchval("SELECT 1")
            
            return {
                "status": "ok",
                "message": "PostgreSQL connection works",
                "query_result": result,
                "timestamp": time.time()
            }
    except Exception as e:
        import traceback
        return {
            "status": "error",
            "message": f"PostgreSQL test failed: {str(e)}",
            "traceback": traceback.format_exc(),
            "timestamp": time.time()
        }

@app.get("/test-mcp-import-only")
async def test_mcp_import_only():
    """Test only MCP imports - no database"""
    try:
        from mcp.context import MCPContext, SecurityContext, EntityType
        from mcp.tools import create_mcp_tools
        
        return {
            "status": "ok",
            "message": "MCP imports work",
            "imported_classes": [
                "MCPContext",
                "SecurityContext", 
                "EntityType",
                "create_mcp_tools"
            ],
            "timestamp": time.time()
        }
    except Exception as e:
        import traceback
        return {
            "status": "error",
            "message": f"MCP import test failed: {str(e)}",
            "traceback": traceback.format_exc(),
            "timestamp": time.time()
        }

@app.get("/test-products-query")
async def test_products_query():
    """Test the products query directly - no auth required"""
    try:
        from services.postgres_service import postgres_service
        from postgres.product import get_all_products_by_mesh_id
        
        # Test 1: Get postgres pool
        pool = await postgres_service.pool
        
        # Test 2: Get connection and run query
        async with pool.acquire() as pg_conn:
            # Test 3: Run the products query
            products = await get_all_products_by_mesh_id(pg_conn)
            
            return {
                "status": "ok",
                "message": "Products query works",
                "product_count": len(products),
                "sample_products": [p.name for p in products[:3]],
                "timestamp": time.time()
            }
    except Exception as e:
        import traceback
        return {
            "status": "error",
            "message": f"Products query failed: {str(e)}",
            "traceback": traceback.format_exc(),
            "timestamp": time.time()
        }

@app.get("/test-simple-pg-query")
async def test_simple_pg_query():
    """Test simple PostgreSQL queries - no auth required"""
    try:
        from services.postgres_service import postgres_service
        
        pool = await postgres_service.pool
        
        async with pool.acquire() as pg_conn:
            # Test simple queries
            result1 = await pg_conn.fetchval("SELECT COUNT(*) FROM public.product")
            result2 = await pg_conn.fetchval("SELECT COUNT(*) FROM public.product_table")
            result3 = await pg_conn.fetchval("SELECT COUNT(*) FROM public.schema_field")
            
            return {
                "status": "ok",
                "message": "Simple PostgreSQL queries work",
                "product_count": result1,
                "product_table_count": result2,
                "schema_field_count": result3,
                "timestamp": time.time()
            }
    except Exception as e:
        import traceback
        return {
            "status": "error",
            "message": f"Simple query failed: {str(e)}",
            "traceback": traceback.format_exc(),
            "timestamp": time.time()
        }

@app.get("/test-user-service")
async def test_user_service():
    """Test user service operations - no auth required"""
    try:
        from services.user_service import user_service
        from uuid import UUID
        from services.postgres_service import postgres_service
        
        # Create a mock user
        mock_user = {"sub": "test_user_123"}
        
        # Test step by step
        user_id = mock_user.get("sub")
        
        # Test UUID conversion
        try:
            user_uuid = UUID(user_id)
            uuid_ok = True
        except:
            uuid_ok = False
        
        # Test postgres service directly
        postgres_ok = False
        postgres_error = None
        try:
            pool = await postgres_service.pool
            async with pool.acquire() as conn:
                result = await conn.fetchval("SELECT 1")
                postgres_ok = True
        except Exception as e:
            postgres_ok = False
            postgres_error = str(e)
        
        return {
            "status": "ok",
            "message": "User service debug",
            "user_id": user_id,
            "uuid_conversion_ok": uuid_ok,
            "postgres_connection_ok": postgres_ok,
            "postgres_error": postgres_error,
            "timestamp": time.time()
        }
    except Exception as e:
        import traceback
        return {
            "status": "error",
            "message": f"User service test failed: {str(e)}",
            "traceback": traceback.format_exc(),
            "timestamp": time.time()
        }

@app.get("/test-pool-status")
async def test_pool_status():
    """Test PostgreSQL connection pool status"""
    try:
        from services.postgres_service import postgres_service
        
        status = await postgres_service.get_pool_status()
        
        return {
            "status": "ok",
            "pool_status": status,
            "timestamp": time.time()
        }
        
    except Exception as e:
        return {
            "status": "error",
            "message": f"Pool status check failed: {str(e)}",
            "timestamp": time.time()
        }


@app.post("/restart-postgres-pool")
async def restart_postgres_pool():
    """Restart PostgreSQL connection pool with new settings"""
    try:
        from services.postgres_service import postgres_service
        
        # Force restart the pool
        await postgres_service.init_pool()
        
        # Get new status
        status = await postgres_service.get_pool_status()
        
        return {
            "status": "ok",
            "message": "PostgreSQL connection pool restarted",
            "pool_status": status,
            "timestamp": time.time()
        }
        
    except Exception as e:
        return {
            "status": "error",
            "message": f"Pool restart failed: {str(e)}",
            "timestamp": time.time()
        }

