# Data Reading Endpoints with Caching

This document describes the implementation of the data reading endpoints with intelligent caching for the DAI backend.

## Overview

The data reading endpoints provide a way to query metric data asynchronously with intelligent caching. The system consists of three main endpoints:

1. **Query Endpoint** - Initiates a data query and returns a task ID
2. **Result Endpoint** - Retrieves results for a specific task
3. **Update Endpoint** - Updates task results and caches the data

## Architecture

### Database Models

#### TaskRegistry
- Tracks async data query tasks
- Stores task status, SQL queries, and Foundation service task IDs
- Manages cache keys and expiration times

#### MetricCache
- Stores cached metric query results
- Implements TTL-based caching with automatic expiration
- Tracks access patterns and usage statistics

### Services

#### DataQueryService
- Handles the core business logic for data queries
- Manages task lifecycle and Foundation service integration
- Generates SQL queries based on metric configuration

#### CacheService
- Manages metric data caching with TTL
- Implements cache invalidation strategies
- Provides cache statistics and cleanup functionality

#### FoundationService
- Integrates with external Foundation REST API
- Executes SQL queries asynchronously
- Retrieves query results

## API Endpoints

### 1. POST /data/query
Initiates a metric data query.

**Request:**
```json
{
  "metric_id": 123,
  "params": {
    "cached": true,
    "date_range": {
      "start_date": "2024-01-01T00:00:00Z",
      "end_date": "2024-01-31T23:59:59Z"
    },
    "filters": {
      "category": "sales"
    },
    "aggregation": "SUM"
  }
}
```

**Response:**
```json
{
  "task_id": "uuid-here",
  "status": "PENDING",
  "estimated_completion": "2024-01-01T12:00:00Z",
  "message": "Task created successfully"
}
```

### 2. GET /data/task/{task_id}
Retrieves the result for a specific task.

**Response:**
```json
{
  "task_id": "uuid-here",
  "metric_id": 123,
  "status": "COMPLETED",
  "metric_value": {
    "value": 1500.50,
    "unit": "USD",
    "date": "2024-01-15"
  },
  "created_at": "2024-01-01T10:00:00Z",
  "completed_at": "2024-01-01T10:05:00Z"
}
```

### 3. PUT /data/task/{task_id}/result
Updates a task with results (typically called by external systems).

**Request:**
```json
{
  "metric_value": {
    "value": 1500.50,
    "unit": "USD",
    "date": "2024-01-15"
  },
  "status": "COMPLETED"
}
```

**Response:**
```json
{
  "success": true,
  "message": "Task result updated successfully",
  "task_id": "uuid-here"
}
```

## Caching Strategy

### Cache Keys
Cache keys are generated using a combination of:
- Metric ID
- Query parameters hash
- Date range
- Filters
- Aggregation method

### TTL Management
- Default TTL: 1 hour
- Configurable per metric
- Automatic cleanup of expired entries

### Cache Invalidation
- Automatic expiration based on TTL
- Manual invalidation when metrics are updated
- Bulk cleanup of expired entries

## Implementation Details

### SQL Query Generation
The system generates SQL queries based on:
- Metric configuration (table, columns, filters)
- User-provided parameters (date range, aggregation)
- Dynamic filter application

### Task Lifecycle
1. **PENDING** - Task created, waiting to be processed
2. **RUNNING** - Foundation service executing query
3. **COMPLETED** - Query completed successfully
4. **FAILED** - Query failed with error message
5. **CANCELLED** - Task cancelled by user

### Error Handling
- Comprehensive error logging
- User-friendly error messages
- Graceful degradation when services are unavailable

## Database Schema

### task_registry Table
```sql
CREATE TABLE task_registry (
    id SERIAL PRIMARY KEY,
    task_id VARCHAR(255) UNIQUE NOT NULL,
    metric_id INTEGER NOT NULL REFERENCES metrics(id),
    user_id INTEGER NOT NULL REFERENCES users(id),
    status VARCHAR(50) NOT NULL DEFAULT 'PENDING',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP NULL,
    error_message TEXT NULL,
    sql_query TEXT NOT NULL,
    foundation_task_id VARCHAR(255) NULL,
    cache_key VARCHAR(255) NOT NULL,
    expires_at TIMESTAMP NOT NULL
);
```

### metric_cache Table
```sql
CREATE TABLE metric_cache (
    id SERIAL PRIMARY KEY,
    cache_key VARCHAR(255) UNIQUE NOT NULL,
    metric_id INTEGER NOT NULL REFERENCES metrics(id),
    query_hash VARCHAR(255) NOT NULL,
    result_data JSONB NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP NOT NULL,
    last_accessed TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    access_count INTEGER DEFAULT 0
);
```

## Performance Considerations

### Indexes
- Primary keys on all tables
- Indexes on frequently queried fields
- Composite indexes for complex queries

### Query Optimization
- Efficient cache key generation
- Minimal database round trips
- Connection pooling

### Monitoring
- Cache hit/miss ratios
- Query execution times
- Database connection usage

## Security

### Authentication
- All endpoints require valid user authentication
- User context isolation for data access

### Authorization
- Users can only access their own tasks
- Metric access controlled by existing permissions

### Data Validation
- Input validation for all parameters
- SQL injection prevention
- Rate limiting for query endpoints

## Future Enhancements

### Planned Features
- Batch query support for multiple metrics
- Advanced caching strategies (LRU, LFU)
- Real-time query progress updates
- Query result streaming for large datasets

### Scalability Improvements
- Redis integration for distributed caching
- Horizontal scaling of Foundation service
- Query result pagination
- Background job processing

## Troubleshooting

### Common Issues
1. **Task stuck in RUNNING state** - Check Foundation service connectivity
2. **Cache misses** - Verify TTL configuration and cache invalidation
3. **Slow queries** - Review database indexes and query optimization

### Debugging
- Enable debug logging for detailed information
- Monitor database query performance
- Check Foundation service logs

## Testing

### Unit Tests
- Service layer testing with mocked dependencies
- Model validation testing
- Cache service functionality testing

### Integration Tests
- End-to-end API testing
- Database integration testing
- Foundation service integration testing

### Performance Tests
- Cache performance benchmarking
- Database query performance testing
- Load testing for concurrent queries
