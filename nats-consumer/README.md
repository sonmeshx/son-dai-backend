# NATS Broker

A standalone NATS-based query processing service that executes SQL queries using the Foundation service.

## Overview

The NATS Broker acts as a message broker between your application and the Foundation service:

1. **Receives** SQL query requests from NATS topic `query.requests`
2. **Executes** queries using the Foundation service with user-provided access tokens
3. **Publishes** results back to the specified callback topic

## Architecture

```
Application → NATS (query.requests) → NATS Broker → Foundation Service
                ↑                                           ↓
                ← NATS (query.responses.{task_id}) ← Results
```

## Files

- **`processor.py`** - Main NATS query processor service
- **`client.py`** - Client interface for managing the broker
- **`nats_query_processor.py`** - Standalone executable script
- **`test_client.py`** - Test script to verify functionality
- **`__init__.py`** - Package initialization

## Quick Start

### 1. Start the Broker

```bash
# Option 1: Using the standalone script
python nats_query_processor.py

# Option 2: Using the client interface
python client.py

# Option 3: Using the package
python -c "from nats_broker import run_broker_service; import asyncio; asyncio.run(run_broker_service())"
```

### 2. Test the Broker

```bash
python test_client.py
```

## Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `NATS_SERVER_URL` | `nats://localhost:4222` | NATS server connection URL |
| `FOUNDATION_SERVER_URL` | `https://dev.meshx.dev` | Foundation service URL |

### Message Format

#### Query Request
```json
{
    "task_id": "uuid",
    "user_id": 123,
    "sql_query": "SELECT * FROM users LIMIT 10",
    "organization_id": "root",
    "callback_topic": "query.responses.uuid",
    "access_token": "user_access_token_here"
}
```

#### Query Response
```json
{
    "task_id": "uuid",
    "user_id": 123,
    "status": "success|error",
    "data": [...],
    "error_message": "Error description if failed"
}
```

## Usage Examples

### Using the Client Interface

```python
import asyncio
from nats_broker import create_nats_broker_client

async def main():
    # Create and start the broker client
    client = create_nats_broker_client()
    await client.start()
    
    # Check if it's running
    print(f"Broker running: {client.is_running}")
    
    # Perform health check
    health = await client.health_check()
    print(f"Health check: {health}")
    
    # Stop the client
    await client.stop()

asyncio.run(main())
```

### Using the Service Function

```python
import asyncio
from nats_broker import run_broker_service

# Run the broker as a service (blocking)
asyncio.run(run_broker_service())
```

## Integration with Your Application

The NATS Broker integrates seamlessly with your existing application:

1. **Your app** sends queries via NATS using the `NATSService` from `src.sources.nats`
2. **NATS Broker** receives queries and executes them using Foundation service
3. **Results** are automatically cached in your task registry
4. **Users** retrieve results using the existing `get_task_result` endpoint

## Topics

- **`query.requests`**: Send query requests here
- **`query.responses.{task_id}`**: Receive responses here

## Security

- **Access Tokens**: Each query request includes the user's access token
- **User Isolation**: Queries are executed with the requesting user's credentials
- **No Token Storage**: The broker doesn't store or cache access tokens

## Development

### Running Locally

```bash
# Start NATS server
docker run -p 4222:4222 nats:2.10-alpine --jetstream

# Start the broker
python nats_query_processor.py

# Test in another terminal
python test_client.py
```

### Testing

The `test_client.py` script demonstrates:
- Connecting to NATS
- Sending a query request with access token
- Receiving and processing the response
- Proper error handling

## Monitoring

The broker includes comprehensive logging:
- Connection status
- Query requests received
- Query execution results
- Errors and exceptions

## Troubleshooting

### Common Issues

1. **No responses received**
   - Check if NATS server is running
   - Verify the broker is started
   - Check NATS connection logs

2. **Foundation API errors**
   - Verify access tokens are valid
   - Check Foundation service URL
   - Review Foundation service logs

3. **Connection failures**
   - Check NATS_SERVER_URL is correct
   - Verify network connectivity
   - Check NATS server logs
