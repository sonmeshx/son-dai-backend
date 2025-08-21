from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from db.database import DbSessionDep
from models.sql_models import User
from utils.auth import get_current_user, get_current_user_or_create

router = APIRouter(prefix="/api/v1/example", tags=["example"])


# Method 1: Using get_current_user (requires existing user)
@router.get("/profile")
async def get_user_profile(user: User = Depends(get_current_user)) -> dict:
    """
    Get user profile - requires authentication and existing user.
    If user doesn't exist, returns 404.
    """
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "full_name": user.full_name,
        "theme": user.theme,
        "language": user.language,
        "timezone": user.timezone,
    }


# Method 2: Using get_current_user_or_create (creates user if doesn't exist)
@router.get("/profile-or-create")
async def get_or_create_user_profile(
    user: User = Depends(get_current_user_or_create),
) -> dict:
    """
    Get user profile - requires authentication and creates user if doesn't exist.
    This is useful for first-time users.
    """
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "full_name": user.full_name,
        "theme": user.theme,
        "language": user.language,
        "timezone": user.timezone,
        "created": user.created_at if hasattr(user, "created_at") else None,
    }


# Method 3: Endpoint with additional parameters and authentication
@router.get("/search")
async def search_items(
    query: str = Query(..., description="Search query"),
    limit: int = Query(10, ge=1, le=100, description="Number of results to return"),
    user: User = Depends(get_current_user),
) -> dict:
    """
    Search items - requires authentication.
    Shows how to combine authentication with query parameters.
    """
    # TODO: Implement actual search logic
    return {
        "query": query,
        "limit": limit,
        "user_id": user.id,
        "results": [
            {"id": 1, "title": f"Result for {query}", "user_id": user.id},
            {"id": 2, "title": f"Another result for {query}", "user_id": user.id},
        ],
    }


# Method 4: POST endpoint with authentication and request body
@router.post("/create")
async def create_item(
    item_data: dict,
    user: User = Depends(get_current_user),
    session: DbSessionDep = Depends(),
) -> dict:
    """
    Create an item - requires authentication.
    Shows how to combine authentication with request body and database session.
    """
    # TODO: Implement actual item creation logic
    return {
        "id": 123,
        "name": item_data.get("name", "New Item"),
        "description": item_data.get("description", ""),
        "created_by": user.id,
        "created_by_username": user.username,
        "status": "created",
    }


# Method 5: Endpoint with optional authentication
@router.get("/public-with-user")
async def public_endpoint_with_optional_user(
    user: Optional[User] = Depends(get_current_user),
) -> dict:
    """
    Public endpoint that optionally shows user info if authenticated.
    Note: This will still require a valid token if provided.
    """
    if user:
        return {
            "message": "Hello authenticated user!",
            "user_id": user.id,
            "username": user.username,
            "authenticated": True,
        }
    else:
        return {"message": "Hello anonymous user!", "authenticated": False}


# Method 6: Endpoint with role-based access (example)
@router.get("/admin-only")
async def admin_only_endpoint(
    user: User = Depends(get_current_user),
) -> dict:
    """
    Admin-only endpoint - requires authentication and admin role.
    Shows how to implement role-based access control.
    """
    # TODO: Implement actual role checking logic
    # For now, we'll just check if the user has a specific username pattern
    if not user.username.startswith("admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required"
        )

    return {
        "message": "Welcome admin!",
        "user_id": user.id,
        "username": user.username,
        "admin_features": ["user_management", "system_config", "analytics"],
    }
