"""TTYD API Routes"""
from src.ttyd.routes.api import router
from src.ttyd.routes.admin import router as admin_router

__all__ = ["router", "admin_router"]
