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
  "auth0_id": "auth0|123456789",
  "email": "john@example.com",
  "full_name": "John Doe",
  "role": "user",
  "created_at": "2025-01-27T10:30:00Z",
  "updated_at": "2025-01-27T10:30:00Z"
}
```

**Example Response (New User Created):**
```json
{
  "id": 2,
  "auth0_id": "auth0|987654321",
  "email": "newuser@example.com",
  "full_name": "New User",
  "role": "user",
  "created_at": "2025-01-27T10:30:00Z",
  "updated_at": "2025-01-27T10:30:00Z",
  "message": "User created successfully"
}
```

### 2. Get User by Internal ID

**Endpoint:** `GET /api/v1/users/{user_id}`

**Description:** Retrieves a user by their internal database ID. This endpoint is useful for working with foreign key relationships.

**Authentication:** Required (JWT token)

**Path Parameters:**
- `user_id` (integer): User's internal database ID

**Response:** User object if found.

**Example Request:**
```bash
GET /api/v1/users/1
```

**Example Response:**
```json
{
  "id": 1,
  "auth0_id": "auth0|123456789",
  "email": "john@example.com",
  "full_name": "John Doe",
  "role": "user",
  "created_at": "2025-01-27T10:30:00Z",
  "updated_at": "2025-01-27T10:30:00Z"
}
```

## Error Handling

All endpoints return appropriate HTTP status codes:

- `200 OK`: Request successful
- `400 Bad Request`: Missing required token fields (sub, email)
- `401 Unauthorized`: Invalid or missing JWT token
- `403 Forbidden`: Invalid JWT token
- `404 Not Found`: User not found (for get by ID endpoint)
- `500 Internal Server Error`: Database or server error

## Usage Examples

### Getting Current User Information
```bash
curl -H "Authorization: Bearer <your-jwt-token>" \
     "http://localhost:8000/api/v1/users/me"
```

### Retrieving User by Internal ID
```bash
curl -H "Authorization: Bearer <your-jwt-token>" \
     "http://localhost:8000/api/v1/users/1"
```

## Database Schema

The User model includes the following fields:

- `id`: Auto-incrementing integer primary key
- `auth0_id`: Auth0 user ID from JWT token (unique, indexed)
- `email`: Email address (unique, indexed)
- `full_name`: User's full name
- `role`: User's role (defaults to "user")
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
- The `auth0_id` field stores the JWT token subject for authentication
- Foreign key relationships in other models reference the internal `id` field
