import sys 
sys.dont_write_bytecode = True

from fastapi import FastAPI, Depends, HTTPException, status, Request, BackgroundTasks
from routes.organization import router as organization_router
from routes.dashboard_routes import router as dashboard_router, cleanup_dashboard_service
from routes.domain import router as domain_router
from routes.product import router as product_router
from routes.system import router as system_router
from routes.datasource import router as datasource_router
from routes.application import router as application_router
from contextlib import asynccontextmanager  
from fastapi.security import OAuth2AuthorizationCodeBearer
from jose import JWTError, jwt
from fastapi.responses import RedirectResponse, JSONResponse
import logging
from tasks.dashboard_cache import start_cache_tasks
from fastapi.middleware.cors import CORSMiddleware
from services.migration import MigrationService
from async_mongo_client import engine

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
)
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan setup and teardown"""
    logger.info("Starting application...")
    
    # Run migrations
    migration_service = MigrationService()
    await migration_service.run_migrations()
    logger.info("Migrations completed")
    
    # Start cache tasks
    await start_cache_tasks()
    logger.info("Cache tasks started")
    
    # Application is now running
    yield
    
    # Cleanup on shutdown
    from tasks.dashboard_cache import cleanup_cache_tasks
    await cleanup_cache_tasks()
    await cleanup_dashboard_service()
    logger.info("Shutting down application...")

app = FastAPI(
    root_path="", 
    title="Mini-Foundation API", 
    version="2.0", 
    lifespan=lifespan,
    redirect_slashes=False  # Disable automatic redirect for URLs without trailing slash
)

# CORS middleware  
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Update this for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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

# Include the routers
app.include_router(dashboard_router, tags=["Dashboard"])

# Protect your routes
# @app.get("/protected")
# async def protected_route(token: str = Depends(oauth2_scheme)):
#     user = verify_token(token)
#     return {"message": f"Hello, {user['preferred_username']}"}

@app.get("/")
async def read_root():
    return {"message": "Hello, World"}

