# Tile Management API

This document describes the Tile Management API endpoints for creating, reading, updating, and deleting tiles.

## Overview

The Tile API provides CRUD operations for managing tiles within organizations. Tiles are visual components that can be added to dashboards and contain various types of data visualizations.

## Base URL

```
/api/v1/tiles
```

## Authentication

All endpoints require authentication via JWT token in the Authorization header:

```
Authorization: Bearer <jwt_token>
```

## Endpoints

### Create Tile

**POST** `/api/v1/tiles/`

Creates a new tile in the specified organization.

**Request Body:**
```json
{
  "name": "Sales Performance",
  "description": "Monthly sales performance metrics",
  "config": {
    "chart_type": "line",
    "data_source": "sales_db"
  },
  "product_name": "sales_analytics",
  "tile_metadata": {
    "refresh_interval": 300
  },
  "tags": ["sales", "performance", "monthly"],
  "organization_id": 1
}
```

**Response:**
```json
{
  "id": 1,
  "name": "Sales Performance",
  "description": "Monthly sales performance metrics",
  "config": {
    "chart_type": "line",
    "data_source": "sales_db"
  },
  "product_name": "sales_analytics",
  "tile_metadata": {
    "refresh_interval": 300
  },
  "tags": ["sales", "performance", "monthly"],
  "organization_id": 1,
  "owner_id": 123,
  "created_at": "2024-01-15T10:30:00Z",
  "updated_at": null
}
```

### Get Tile

**GET** `/api/v1/tiles/{tile_id}`

Retrieves a specific tile by ID.

**Response:** Same as create tile response.

### List Tiles

**GET** `/api/v1/tiles/`

Lists tiles in an organization with pagination and optional search.

**Query Parameters:**
- `organization_id` (required): Organization ID to filter tiles
- `page` (optional): Page number (default: 1)
- `size` (optional): Page size (default: 100, max: 1000)
- `search` (optional): Search term for tile names

**Response:**
```json
{
  "tiles": [
    {
      "id": 1,
      "name": "Sales Performance",
      "description": "Monthly sales performance metrics",
      "config": {...},
      "product_name": "sales_analytics",
      "tile_metadata": {...},
      "tags": ["sales", "performance", "monthly"],
      "organization_id": 1,
      "owner_id": 123,
      "created_at": "2024-01-15T10:30:00Z",
      "updated_at": null
    }
  ],
  "total": 1,
  "page": 1,
  "size": 100
}
```

### Update Tile

**PUT** `/api/v1/tiles/{tile_id}`

Updates an existing tile. Only provided fields will be updated.

**Request Body:**
```json
{
  "name": "Updated Sales Performance",
  "description": "Updated description",
  "tags": ["sales", "performance", "monthly", "updated"]
}
```

**Response:** Same as create tile response with updated fields.

### Delete Tile

**DELETE** `/api/v1/tiles/{tile_id}`

Deletes a tile.

**Response:**
```json
{
  "message": "Tile deleted successfully"
}
```

### Get Tiles by Owner

**GET** `/api/v1/tiles/organization/{organization_id}/owner/{owner_id}`

Retrieves all tiles owned by a specific user in an organization.

**Response:** Array of tile objects.

### Get Tiles by Dashboard

**GET** `/api/v1/tiles/dashboard/{dashboard_id}`

Retrieves all tiles used in a specific dashboard.

**Response:** Array of tile objects.

## Data Models

### TileBase
Base tile model with common fields:
- `name`: Tile name
- `description`: Optional description
- `config`: Configuration dictionary for tile behavior
- `product_name`: Associated product name
- `tile_metadata`: Additional metadata dictionary
- `tags`: List of tags
- `created_at`: Creation timestamp

### Tile
Database model extending TileBase with:
- `id`: Primary key
- `organization_id`: Foreign key to organization
- `owner_id`: Foreign key to user
- `updated_at`: Last update timestamp

### TileCreate
Model for creating tiles:
- Extends TileBase
- Requires `organization_id` and `owner_id`

### TileUpdate
Model for updating tiles:
- All fields are optional
- Only provided fields will be updated

### TileResponse
Model for API responses:
- Extends TileBase
- Includes all database fields
- Timestamps formatted as ISO strings

## Error Handling

The API returns appropriate HTTP status codes:

- `200`: Success
- `400`: Bad request (invalid data)
- `401`: Unauthorized (missing/invalid token)
- `403`: Forbidden (access denied to organization)
- `404`: Not found (tile doesn't exist)
- `500`: Internal server error

## Security

- All endpoints require authentication
- Users can only access tiles in organizations they belong to
- Tile ownership is automatically set to the authenticated user on creation
- Organization membership is verified for all operations

## Examples

### Creating a Tile
```bash
curl -X POST "http://localhost:8000/api/v1/tiles/" \
  -H "Authorization: Bearer <jwt_token>" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Revenue Dashboard",
    "description": "Revenue metrics visualization",
    "config": {"chart_type": "bar"},
    "product_name": "revenue_analytics",
    "organization_id": 1
  }'
```

### Listing Tiles
```bash
curl -X GET "http://localhost:8000/api/v1/tiles/?organization_id=1&page=1&size=10" \
  -H "Authorization: Bearer <jwt_token>"
```

### Updating a Tile
```bash
curl -X PUT "http://localhost:8000/api/v1/tiles/1" \
  -H "Authorization: Bearer <jwt_token>" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Updated Revenue Dashboard",
    "tags": ["revenue", "dashboard", "updated"]
  }'
```

### Deleting a Tile
```bash
curl -X DELETE "http://localhost:8000/api/v1/tiles/1" \
  -H "Authorization: Bearer <jwt_token>"
```

### Getting Tiles by Dashboard
```bash
curl -X GET "http://localhost:8000/api/v1/tiles/dashboard/1" \
  -H "Authorization: Bearer <jwt_token>"
```
