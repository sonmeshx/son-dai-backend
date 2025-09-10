# Quality Score Endpoint Migration

The quality score endpoint has been successfully moved from the `data` router to the `products` router.

## Changes Made

### Before (data.py)
```
GET /data/quality-score/{product_uuid}
```

### After (products.py)
```
GET /api/v1/products/quality-score/{product_uuid}
```

## Implementation Details

### 1. Added to products.py
- Imported `NATSService` and `create_nats_service`
- Added `get_nats_service()` dependency function
- Added `get_quality_score()` endpoint with full NATS flow implementation

### 2. Removed from data.py
- Removed `get_quality_score()` endpoint
- Removed NATS service imports and dependencies
- Updated remaining endpoints to use `FoundationService` instead of `NATSService`

### 3. Flow Remains the Same
The complete quality score flow is preserved:
```
products.py -> service_data.py -> nats.py -> nats-broker/ -> nats.py
```

## API Usage

### New Endpoint
```bash
curl -X GET 'http://localhost:8000/api/v1/products/quality-score/my_table' \
     -H 'Authorization: Bearer <access_token>'
```

### Response
```json
95.5
```

## Benefits of the Move

1. **Better Organization**: Quality scores are product-related, so they belong in the products router
2. **Consistent API Structure**: All product-related endpoints are now under `/api/v1/products/`
3. **Cleaner Separation**: Data endpoints focus on query execution, product endpoints focus on product metadata and quality

## Files Modified

1. `src/routes/products.py` - Added quality score endpoint and NATS service dependency
2. `src/routes/data.py` - Removed quality score endpoint and NATS dependencies, reverted to Foundation service

The migration is complete and the endpoint is ready for use at its new location.
