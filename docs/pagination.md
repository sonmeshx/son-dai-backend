# Pagination Models

This document describes the standardized pagination models used across all API endpoints that require pagination.

## Overview

The pagination system provides a consistent way to handle paginated responses across all endpoints. It includes:

1. **PaginationInfo** - Contains all pagination metadata
2. **PaginatedResponse** - Generic wrapper for paginated data
3. **Helper methods** - Easy creation of paginated responses

## Models

### PaginationInfo

Standard pagination information for API responses:

```python
class PaginationInfo(SQLModel):
    page: int                    # Current page number (1-based)
    page_size: int              # Number of items per page
    total_pages: int            # Total number of pages
    total_count: int            # Total number of items across all pages
    has_next: bool              # Whether there is a next page
    has_previous: bool          # Whether there is a previous page
    next_page: Optional[int]    # Next page number if available
    previous_page: Optional[int] # Previous page number if available
    start_index: int            # Computed: Index of first item (0-based)
    end_index: int              # Computed: Index of last item (0-based)
```

### PaginatedResponse

Generic paginated response wrapper for any data type:

```python
class PaginatedResponse(SQLModel, Generic[T]):
    data: List[T]                    # List of items for current page
    pagination: PaginationInfo       # Pagination information
    meta: Optional[Dict[str, Any]]   # Additional metadata
```

## Usage Examples

### 1. Creating a Paginated Response

```python
from models.sql_models import PaginatedResponse, PaginationInfo

# In your endpoint
async def list_items(
    page: int = 1,
    page_size: int = 10,
    session: DbSessionDep,
) -> PaginatedResponse[Item]:
    
    # Get total count
    total_count = await session.scalar(select(func.count(Item.id)))
    
    # Get paginated data
    offset = (page - 1) * page_size
    items = await session.execute(
        select(Item).offset(offset).limit(page_size)
    )
    
    # Create paginated response
    return PaginatedResponse.create(
        data=items.scalars().all(),
        page=page,
        page_size=page_size,
        total_count=total_count,
        meta={"filter": "active"}  # Optional additional metadata
    )
```

### 2. Using PaginationInfo Directly

```python
from models.sql_models import PaginationInfo

# Create pagination info
pagination = PaginationInfo.create(
    page=page,
    page_size=page_size,
    total_count=total_count
)

# Access computed properties
start_idx = pagination.start_index  # (page - 1) * page_size
end_idx = pagination.end_index      # min(start_idx + page_size, total_count)
```

### 3. Custom Response with Pagination

```python
class CustomListResponse(SQLModel):
    items: List[CustomItem]
    pagination: PaginationInfo
    filters: Dict[str, Any]

# In your endpoint
return CustomListResponse(
    items=paginated_items,
    pagination=pagination,
    filters={"status": "active", "category": "premium"}
)
```

## Query Parameters

Standard pagination query parameters for all endpoints:

```python
@router.get("/")
async def list_items(
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(10, ge=1, le=100, description="Items per page"),
    # ... other filters
) -> PaginatedResponse[Item]:
```

## Response Format

All paginated endpoints return responses in this format:

```json
{
  "data": [
    // ... items for current page
  ],
  "pagination": {
    "page": 1,
    "page_size": 10,
    "total_pages": 5,
    "total_count": 47,
    "has_next": true,
    "has_previous": false,
    "next_page": 2,
    "previous_page": null,
    "start_index": 0,
    "end_index": 10
  },
  "meta": {
    // ... additional metadata
  }
}
```

## Benefits

1. **Consistency** - All paginated endpoints use the same structure
2. **Type Safety** - Generic typing ensures correct data types
3. **Computed Fields** - Automatic calculation of pagination metadata
4. **Reusability** - Can be used with any data type
5. **Maintainability** - Single source of truth for pagination logic

## Migration Guide

### From Old Format

**Before:**
```python
return DashboardListResponse(
    dashboards=dashboards,
    total_count=total_count,
    meta={"page": page, "page_size": page_size}
)
```

**After:**
```python
pagination = PaginationInfo.create(page, page_size, total_count)
return DashboardListResponse(
    data=dashboards,
    pagination=pagination,
    meta={"additional": "metadata"}
)
```

### Updating Client Code

Clients need to update their response parsing:

**Before:**
```javascript
const { dashboards, total_count, meta } = response;
const currentPage = meta.page;
```

**After:**
```javascript
const { data, pagination, meta } = response;
const currentPage = pagination.page;
const totalCount = pagination.total_count;
```
