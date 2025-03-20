# Foundation Micro API

## JWT Authentication

All API endpoints are protected with JWT authentication. The tokens are provided by an external authentication service.

### Using the JWT Token

To use the JWT token, include it in the Authorization header of your requests:

```bash
curl -X GET "http://localhost:8000/organizations/" \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN"
```

### Token Structure

The JWT token contains the following information:

- `sub`: The username of the authenticated user
- `scopes`: The scopes (permissions) that the user has
- `exp`: The expiration time of the token
- `iat`: The time the token was issued
- `iss`: The issuer of the token (always "fndtn")

### Permissions

Some endpoints require specific scopes (permissions). For example, to create a new organization, you need the `admin` scope.

## Error Handling

The API will return appropriate error responses when authentication fails:

- 401 Unauthorized: When the token is missing, invalid, or expired
- 403 Forbidden: When the user doesn't have the required scopes
