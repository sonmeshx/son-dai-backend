from fastapi import Depends, HTTPException
from typing import List
from src.models.schemas import User
from src.utils.access_control import has_access

def get_current_user() -> User:
    # Mock function to get the current user
    # Replace with actual authentication logic
    return User(
        _id="user_001",
        keycloak_id="kc_123456",
        email="user@example.com",
        name="John Doe",
        organization_id="org_123",
        roles=["admin", "data_consumer"]
    )

def role_required(required_roles: List[str]):
    def role_dependency(current_user: User = Depends(get_current_user)):
        if not has_access(current_user.roles, required_roles):
            raise HTTPException(status_code=403, detail="Access denied")
        return current_user
    return role_dependency 