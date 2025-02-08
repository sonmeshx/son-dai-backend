from fastapi import FastAPI
from src.routes.organization import router as organization_router
from src.routes.user import router as user_router
from src.routes.system import router as system_router
from src.routes.product import router as product_router
from src.routes.application import router as application_router
from src.routes.zone import router as zone_router

app = FastAPI()

# Include the routers
app.include_router(organization_router)
app.include_router(user_router)
app.include_router(system_router)
app.include_router(product_router)
app.include_router(application_router)
app.include_router(zone_router)

@app.get("/")
async def read_root():
    return {"message": "Hello, World"} 