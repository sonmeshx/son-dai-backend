# Authentication Dependency Guide

This guide explains how to use the new `get_current_user` dependency that automatically verifies JWT tokens and provides the current User object.

## Overview

The new authentication dependency eliminates the need to manually:
- Extract user ID from JWT tokens
- Query the database to get user information
- Handle authentication errors in every endpoint

Instead, you simply declare the dependency and get a fully authenticated `User` object.

## Available Dependencies

### 1. `get_current_user`

**Use when:** You need the current user and want to fail if the user doesn't exist.

```python
from auth import get_current_user
from models.sql_models import User

@router.get("/profile")
async def get_profile(current_user: User = Depends(get_current_user)):
    return {"user_id": current_user.id, "name": current_user.full_name}
```

**Behavior:**
- ✅ Verifies JWT token
- ✅ Looks up user in database
- ❌ Fails if user doesn't exist
- ❌ Requires manual user creation

### 2. `get_current_user_or_create`

**Use when:** You want to automatically create users if they don't exist (e.g., first-time login).

```python
from auth import get_current_user_or_create
from models.sql_models import User

@router.get("/me")
async def get_or_create_user(current_user: User = Depends(get_current_user_or_create)):
    return {"user_id": current_user.id, "name": current_user.full_name}
```

**Behavior:**
- ✅ Verifies JWT token
- ✅ Looks up user in database
- ✅ Automatically creates user if not found
- ✅ Fetches user info from Auth0 for creation

## Basic Usage

### Simple Endpoint

```python
from fastapi import APIRouter, Depends
from auth import get_current_user
from models.sql_models import User

router = APIRouter()

@router.get("/hello")
async def say_hello(current_user: User = Depends(get_current_user)):
    return {"message": f"Hello, {current_user.full_name}!"}
```

### With Database Session

```python
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from auth import get_current_user
from db.database import get_async_session
from models.sql_models import User

router = APIRouter()

@router.get("/user-data")
async def get_user_data(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    # current_user is already loaded from database
    # No need to query for basic user info again
    return {
        "id": current_user.id,
        "username": current_user.username,
        "email": current_user.email,
        "theme": current_user.theme
    }
```

### Creating Resources

```python
@router.post("/create-dashboard")
async def create_dashboard(
    dashboard_name: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    # current_user.id is immediately available
    new_dashboard = Dashboard(
        name=dashboard_name,
        owner_id=current_user.id  # No need to extract from token
    )
    # ... rest of creation logic
```

## Migration from Old Pattern

### Before (Manual Token Handling)

```python
@router.get("/profile")
async def get_profile(
    userToken: UserToken = Depends(VerifyToken().verify),
    session: AsyncSession = Depends(get_async_session)
):
    # Extract user ID from token
    user_id = userToken.sub
    if not user_id:
        raise HTTPException(status_code=400, detail="Token subject required")
    
    # Query database for user
    user_repo = UserRepository(session)
    user = await user_repo.get_by_username(user_id)
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    return {"user_id": user.id, "name": user.full_name}
```

### After (Using Dependency)

```python
@router.get("/profile")
async def get_profile(current_user: User = Depends(get_current_user)):
    return {"user_id": current_user.id, "name": current_user.full_name}
```

## Error Handling

The dependency automatically handles common authentication errors:

- **Invalid/Expired Token**: Returns 401 Unauthorized
- **Missing Token**: Returns 401 Unauthorized
- **User Not Found** (with `get_current_user`): Returns 404 Not Found
- **Database Errors**: Returns 500 Internal Server Error

Your endpoint function will only run if authentication succeeds.

## Advanced Usage

### Conditional Logic Based on User Properties

```python
@router.get("/dashboard")
async def get_dashboard(current_user: User = Depends(get_current_user)):
    if current_user.theme == "dark":
        return {"theme": "dark", "message": "Dark mode dashboard"}
    else:
        return {"theme": "light", "message": "Light mode dashboard"}
```

### Multiple Dependencies

```python
@router.post("/complex-operation")
async def complex_operation(
    data: dict,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    # ... other dependencies
):
    # All dependencies are resolved before your function runs
    # current_user is guaranteed to be valid
    pass
```

### Router-Level Authentication

You can apply authentication to entire routers:

```python
from fastapi import APIRouter, Depends
from auth import get_current_user

# All routes in this router require authentication
router = APIRouter(dependencies=[Depends(get_current_user)])

@router.get("/protected-endpoint")
async def protected_endpoint():
    # current_user is available from router-level dependency
    pass
```

## Performance Benefits

1. **Reduced Database Queries**: User object is loaded once per request
2. **Cached Token Verification**: JWT verification happens once
3. **Cleaner Code**: No repetitive authentication logic
4. **Better Error Handling**: Centralized authentication error handling

## Security Features

- **Automatic Token Verification**: Uses Auth0 JWKS for secure verification
- **Audience and Issuer Validation**: Ensures tokens are from trusted sources
- **Scope Validation**: Can be extended to check specific permissions
- **Database Isolation**: Each request gets a fresh database session

## Testing

When testing endpoints that use this dependency, you can:

1. **Mock the dependency** to return test user objects
2. **Use test tokens** for integration testing
3. **Override the dependency** in test configurations

## Troubleshooting

### Common Issues

1. **User Not Found**: Use `get_current_user_or_create` if you want auto-creation
2. **Token Expired**: Check your Auth0 configuration and token expiration
3. **Database Connection**: Ensure database is accessible and tables exist

### Debug Mode

Enable debug logging to see detailed authentication flow:

```python
import logging
logging.getLogger("auth").setLevel(logging.DEBUG)
```

## Examples

See `src/examples.py` for comprehensive examples of all usage patterns.

## Migration Checklist

- [ ] Replace `VerifyToken().verify` with `get_current_user`
- [ ] Remove manual user ID extraction (`userToken.sub`)
- [ ] Remove manual database queries for user lookup
- [ ] Update error handling to remove authentication-related checks
- [ ] Test all endpoints with the new dependency
- [ ] Update documentation and API specs
