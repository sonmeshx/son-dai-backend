import sys 
sys.dont_write_bytecode = True

from fastapi import FastAPI, Depends, HTTPException, status, Request, BackgroundTasks
from routes.dashboard_routes import router as dashboard_router, cleanup_dashboard_service
from routes.text2sql import router as text2sql_router
from routes.user_routes import router as user_router
from routes.feedback import router as feedback_router
from routes.auth import router as auth_router
from contextlib import asynccontextmanager  
from fastapi.security import OAuth2AuthorizationCodeBearer
from jose import JWTError, jwt
from fastapi.responses import RedirectResponse, JSONResponse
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

# Include routers with JWT authentication
app.include_router(dashboard_router, tags=["Dashboard"], dependencies=[Depends(get_current_user)])
# app.include_router(dashboard_router)

# Include user router
app.include_router(user_router, tags=["User"], dependencies=[Depends(get_current_user)])

# Include text2sql router 
app.include_router(text2sql_router, tags=["text2sql"], dependencies=[Depends(get_current_user)])

# Include feedback router
app.include_router(feedback_router, tags=["feedback"], dependencies=[Depends(get_current_user)])

# Include Auth0 router - no authentication required for these endpoints
app.include_router(auth_router)

@app.get("/")
async def read_root(user: dict = Depends(get_current_user)):
    return {"message": f"Hello, {user['sub']}"}

