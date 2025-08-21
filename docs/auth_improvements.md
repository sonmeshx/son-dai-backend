# Authentication System Improvements

## Overview

The authentication system has been significantly improved to provide structured types, better error handling, and more flexible token validation. The main changes include:

1. **Structured Return Types**: The `verify` method now returns a `TokenValidationResult` object instead of raw JWT payload
2. **Better Error Handling**: Structured error responses with detailed error information
3. **Scope Validation**: Built-in scope checking with detailed error reporting
4. **Backward Compatibility**: Original exception-raising behavior is preserved in `verify_and_raise` method

## New Models

### JWTPayload

A structured model representing the decoded JWT token payload with Auth0-specific fields:

```python
class JWTPayload(BaseModel):
    # Standard JWT claims
    iss: str          # Issuer (Auth0 domain)
    sub: str          # Subject (user ID)
    aud: str          # Audience (API identifier)
    exp: int          # Expiration time (Unix timestamp)
    iat: int          # Issued at time (Unix timestamp)
    
    # Auth0 specific claims
    azp: Optional[str]        # Authorized party
    scope: Optional[str]      # OAuth scopes
    gty: Optional[str]        # Grant type
    
    # Custom claims
    email: Optional[str]      # User email
    email_verified: Optional[bool]  # Email verification status
    name: Optional[str]       # User full name
    nickname: Optional[str]   # User nickname
    picture: Optional[str]    # User profile picture URL
    org_id: Optional[str]     # Organization ID
    permissions: Optional[List[str]]  # User permissions
    roles: Optional[List[str]]       # User roles
```

### TokenValidationResult

The main result object returned by the `verify` method:

```python
class TokenValidationResult(BaseModel):
    is_valid: bool                    # Whether the token is valid
    payload: Optional[JWTPayload]     # Decoded JWT payload if valid
    error: Optional[AuthError]        # Error details if validation failed
    scopes: List[str]                 # Token scopes
    user_id: Optional[str]            # User ID from token
    expires_at: Optional[datetime]    # Token expiration time
```

### AuthError

Structured error information:

```python
class AuthError(BaseModel):
    error: str                        # Error type
    error_description: str            # Detailed error description
    status_code: int                  # HTTP status code
    timestamp: datetime               # Error timestamp
```

## Usage Examples

### Basic Token Validation

```python
from src.auth import VerifyToken
from src.models.auth_models import TokenValidationResult

verify_token = VerifyToken()

@app.get("/protected")
async def protected_endpoint(
    auth_result: TokenValidationResult = Depends(verify_token.verify)
):
    if not auth_result.is_valid:
        raise HTTPException(
            status_code=auth_result.error.status_code,
            detail=auth_result.error.error_description
        )
    
    # Access structured data
    user_id = auth_result.user_id
    scopes = auth_result.scopes
    expires_at = auth_result.expires_at
    
    return {"user_id": user_id, "scopes": scopes}
```

### Scope-Based Access Control

```python
@app.get("/admin")
async def admin_endpoint(
    auth_result: TokenValidationResult = Depends(verify_token.verify)
):
    if not auth_result.is_valid:
        raise HTTPException(
            status_code=auth_result.error.status_code,
            detail=auth_result.error.error_description
        )
    
    # Check for admin scope
    if "admin" not in auth_result.scopes:
        raise HTTPException(
            status_code=403,
            detail="Admin access required"
        )
    
    return {"message": "Admin access granted"}
```

## User Info Endpoint

### Overview

A new endpoint has been added to retrieve user information from Auth0 JWT tokens. This endpoint extracts user profile information directly from the token payload without requiring additional API calls.

### Endpoint Details

- **URL**: `GET /api/v1/auth/userinfo`
- **Authentication**: Requires valid JWT token in Authorization header
- **Response Model**: `UserInfo`

### UserInfo Model

```python
class UserInfo(BaseModel):
    user_id: str                      # User ID from Auth0
    email: Optional[str]              # User email address
    email_verified: Optional[bool]    # Email verification status
    name: Optional[str]               # Full name
    given_name: Optional[str]         # First name
    family_name: Optional[str]        # Last name
    nickname: Optional[str]           # Nickname
    picture: Optional[str]            # Profile picture URL
    updated_at: Optional[str]         # Last update timestamp
```

### Usage Example

```bash
curl -H "Authorization: Bearer <your-jwt-token>" \
     http://localhost:8000/api/v1/auth/userinfo
```

### Response Example

```json
{
  "user_id": "auth0|123456789",
  "email": "user@example.com",
  "email_verified": true,
  "name": "John Doe",
  "given_name": "John",
  "family_name": "Doe",
  "nickname": "johndoe",
  "picture": "https://example.com/avatar.jpg",
  "updated_at": "2024-01-01T00:00:00.000Z"
}
```

### Implementation Details

The endpoint:
1. Validates the JWT token using the existing `VerifyToken.verify()` method
2. Extracts user information from the token payload
3. Returns structured user data in the `UserInfo` format
4. Handles errors gracefully with appropriate HTTP status codes

### Security Considerations

- The endpoint only extracts information from the JWT token itself
- No external API calls are made to Auth0
- Token validation ensures the user is authenticated
- User information is limited to what's included in the token payload

### Future Enhancements

- Support for fetching additional user data from Auth0 Management API
- Caching of user information to reduce token parsing overhead
- Integration with local user database for extended profile information
