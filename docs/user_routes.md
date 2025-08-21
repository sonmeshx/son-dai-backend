# User Routes Documentation

This document describes the user management endpoints available in the DAI API.

## Authentication

All user endpoints require JWT authentication via Auth0. Include the JWT token in the Authorization header:

```
Authorization: Bearer <your-jwt-token>
```

## Endpoints

### 1. Get Current User

**Endpoint:** `GET /api/v1/users/me`

**Description:** Retrieves the current authenticated user's information. If the user doesn't exist in the database, creates them automatically using information from the JWT token.

**Authentication:** Required (JWT token)

**Response:** User object with all fields including generated ID and timestamps.

**Example Response (Existing User):**
```json
{
  "id": 1,
  "email": "john@example.com",
  "username": "auth0|123456789",
  "full_name": "John Doe",
  "theme": "system",
  "language": "en",
  "timezone": "UTC",
  "picture": "https://example.com/avatar.jpg",
  "created_at": "2025-01-27T10:30:00Z",
  "updated_at": "2025-01-27T10:30:00Z"
}
```

**Example Response (New User Created):**
```json
{
  "id": 2,
  "email": "newuser@example.com",
  "username": "auth0|987654321",
  "full_name": "New User",
  "theme": "system",
  "language": "en",
  "timezone": "UTC",
  "picture": null,
  "created_at": "2025-01-27T10:30:00Z",
  "updated_at": "2025-01-27T10:30:00Z"
}
```

### 2. Update Current User

**Endpoint:** `PUT /api/v1/users/me`

**Description:** Updates the current authenticated user's information. Only the fields provided in the request body will be updated.

**Authentication:** Required (JWT token)

**Request Body:** UserUpdate object with optional fields:
```json
{
  "full_name": "Updated Name",
  "theme": "dark",
  "language": "es",
  "timezone": "America/New_York",
  "picture": "https://example.com/new-avatar.jpg"
}
```

**Response:** Updated User object.

**Example Request:**
```bash
curl -X PUT \
     -H "Authorization: Bearer <your-jwt-token>" \
     -H "Content-Type: application/json" \
     -d '{"full_name": "John Smith", "theme": "dark"}' \
     "http://localhost:8000/api/v1/users/me"
```

**Example Response:**
```json
{
  "id": 1,
  "email": "john@example.com",
  "username": "auth0|123456789",
  "full_name": "John Smith",
  "theme": "dark",
  "language": "en",
  "timezone": "UTC",
  "picture": null,
  "created_at": "2025-01-27T10:30:00Z",
  "updated_at": "2025-01-27T11:45:00Z"
}
```

### 3. Get Current User Organizations

**Endpoint:** `GET /api/v1/users/me/organizations`

**Description:** Retrieves all organizations the current user belongs to with their roles.

**Authentication:** Required (JWT token)

**Response:** List of OrganizationRole objects.

**Example Response:**
```json
[
  {
    "organization": {
      "id": 1,
      "name": "Acme Corp",
      "description": "Technology company"
    },
    "role": "admin"
  }
]
```

## Error Handling

All endpoints return appropriate HTTP status codes:

- `200 OK`: Request successful
- `400 Bad Request`: Missing required token fields (sub, email)
- `401 Unauthorized`: Invalid or missing JWT token
- `403 Forbidden`: Invalid JWT token
- `404 Not Found`: User not found
- `500 Internal Server Error`: Database or server error

## Usage Examples

### Getting Current User Information
```bash
curl -H "Authorization: Bearer <your-jwt-token>" \
     "http://localhost:8000/api/v1/users/me"
```

### Updating User Information
```bash
curl -X PUT \
     -H "Authorization: Bearer <your-jwt-token>" \
     -H "Content-Type: application/json" \
     -d '{"theme": "light", "language": "fr"}' \
     "http://localhost:8000/api/v1/users/me"
```

### Getting User Organizations
```bash
curl -H "Authorization: Bearer <your-jwt-token>" \
     "http://localhost:8000/api/v1/users/me/organizations"
```

## Database Schema

The User model includes the following fields:

- `id`: Auto-incrementing integer primary key
- `email`: Email address (unique, indexed)
- `username`: Auth0 user ID from JWT token (unique, indexed)
- `full_name`: User's full name
- `theme`: User's preferred theme (defaults to "system")
- `language`: User's preferred language (defaults to "en")
- `timezone`: User's preferred timezone (defaults to "UTC")
- `picture`: URL to user's profile picture (optional)
- `created_at`: Timestamp when user was created
- `updated_at`: Timestamp when user was last updated

## JWT Token Requirements

The `/me` endpoint expects the JWT token to contain:

- `sub`: Auth0 user ID (required)
- `email`: User's email address (required for new user creation)
- `name`: Full name (optional, used for new user creation)
- `given_name` and `family_name`: Alternative name fields (optional)

## Notes

- The `/me` endpoint is idempotent - calling it multiple times will return the same user
- User creation automatically generates an internal ID and sets timestamps
- All timestamps are in UTC timezone
- The system uses async database operations for better performance
- The `username` field stores the JWT token subject for authentication
- Foreign key relationships in other models reference the internal `id` field
- The update endpoint only updates the fields provided in the request body
- The `updated_at` timestamp is automatically updated when using the update endpoint
