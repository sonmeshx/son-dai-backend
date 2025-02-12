import sys 
sys.dont_write_bytecode = True

from fastapi import FastAPI
from routes.organization import router as organization_router
from routes.domain import router as domain_router
from routes.product import router as product_router
from routes.system import router as system_router
from routes.datasource import router as datasource_router
from routes.application import router as application_router
from contextlib import asynccontextmanager  




@asynccontextmanager
async def lifespan(app: FastAPI):
    yield

app = FastAPI(root_path="", title="Foundation API", version="2.0", lifespan=lifespan)

# Include the routers
app.include_router(organization_router )
app.include_router(domain_router )
app.include_router(product_router )
app.include_router(system_router)
app.include_router(datasource_router)
app.include_router(application_router)
@app.get("/")
async def read_root():
    return {"message": "Hello, World"} 