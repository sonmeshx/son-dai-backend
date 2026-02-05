"""
Mock Foundation Service for Evals

This simulates the Foundation service by:
1. Listening to NATS query requests
2. Executing queries against Trino
3. Publishing results back via NATS

Usage:
    # Basic test schema (cargo_flights, hubs)
    python -m evals.mock_foundation
    
    # Full Foundation demo data (55+ tables)
    python -m evals.mock_foundation --foundation-data

Requires:
    - NATS running on localhost:4222
    - Trino running on localhost:8080
"""
import argparse
import asyncio
import json
import logging
import os
import signal
import sys
from datetime import datetime
from typing import Optional
from dataclasses import dataclass, asdict

import nats
from nats.aio.client import Client as NATSClient
import trino

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


@dataclass
class QueryRequest:
    """Query request from NATS"""
    request_id: str
    sql_query: str
    user_id: str
    callback_topic: str


@dataclass  
class QueryResponse:
    """Query response to NATS"""
    request_id: str
    status: str  # "success" or "error"
    data: Optional[list] = None
    error: Optional[str] = None
    columns: Optional[list] = None
    row_count: int = 0


class MockFoundationService:
    """Mock Foundation service that executes queries via Trino."""
    
    def __init__(
        self,
        nats_url: str = "nats://localhost:4222",
        trino_host: str = "localhost",
        trino_port: int = 8080,
        trino_catalog: str = "memory",
        trino_schema: str = "default",
    ):
        self.nats_url = nats_url
        self.trino_host = trino_host
        self.trino_port = trino_port
        self.trino_catalog = trino_catalog
        self.trino_schema = trino_schema
        
        self.nc: Optional[NATSClient] = None
        self.subscription = None
        self.running = False
        
    def get_trino_connection(self):
        """Create a Trino connection."""
        return trino.dbapi.connect(
            host=self.trino_host,
            port=self.trino_port,
            user="mock_foundation",
            catalog=self.trino_catalog,
            schema=self.trino_schema,
        )
    
    async def connect(self):
        """Connect to NATS."""
        logger.info(f"Connecting to NATS at {self.nats_url}")
        self.nc = await nats.connect(self.nats_url)
        logger.info("Connected to NATS")
        
    async def subscribe(self):
        """Subscribe to query topic."""
        # Backend publishes to: foundation.events.data_product.request.query
        topic = "foundation.events.data_product.request.>"
        logger.info(f"Subscribing to {topic}")
        
        self.subscription = await self.nc.subscribe(topic, cb=self.handle_query)
        logger.info(f"Subscribed to {topic}")
        
    async def handle_query(self, msg):
        """Handle incoming query request."""
        try:
            # Parse the message
            data = json.loads(msg.data.decode())
            logger.info(f"Received query request: {data.get('request_id', 'unknown')}")
            
            request_id = data.get("request_id", "unknown")
            sql_query = data.get("sql_query", "")
            callback_topic = data.get("callback_topic", "")
            
            if not sql_query:
                logger.warning(f"Empty SQL query for request {request_id}")
                return
                
            # Execute the query
            response = await self.execute_query(request_id, sql_query)
            
            # Send response back
            if callback_topic:
                await self.send_response(callback_topic, response)
            else:
                # Default callback topic pattern
                default_callback = f"foundation.events.data_product.response.query.{request_id}"
                await self.send_response(default_callback, response)
                
        except Exception as e:
            logger.error(f"Error handling query: {e}", exc_info=True)
            
    async def execute_query(self, request_id: str, sql_query: str) -> QueryResponse:
        """Execute SQL query against Trino."""
        logger.info(f"Executing query: {sql_query[:100]}...")
        
        try:
            conn = self.get_trino_connection()
            cursor = conn.cursor()
            cursor.execute(sql_query)
            
            # Fetch results
            rows = cursor.fetchall()
            columns = [desc[0] for desc in cursor.description] if cursor.description else []
            
            # Convert rows to list of dicts
            row_data = [dict(zip(columns, row)) for row in rows]
            
            logger.info(f"Query returned {len(row_data)} rows")
            
            # Wrap in dict format expected by QueryResponse (BaseBrokerResponse)
            data = {
                "rows": row_data,
                "columns": columns,
                "row_count": len(row_data),
            }
            
            return QueryResponse(
                request_id=request_id,
                status="success",
                data=data,
                columns=columns,
                row_count=len(row_data),
            )
            
        except Exception as e:
            logger.error(f"Query execution error: {e}")
            return QueryResponse(
                request_id=request_id,
                status="error",
                error=str(e),
            )
            
    async def send_response(self, topic: str, response: QueryResponse):
        """Send response back via NATS."""
        logger.info(f"Sending response to {topic}")
        
        # Convert to JSON-serializable dict
        response_dict = asdict(response)
        
        # Custom JSON encoder for date/datetime/Decimal objects
        from decimal import Decimal
        def json_serializer(obj):
            if hasattr(obj, 'isoformat'):
                return obj.isoformat()
            if isinstance(obj, Decimal):
                return float(obj)
            raise TypeError(f'Object of type {type(obj).__name__} is not JSON serializable')
        
        await self.nc.publish(topic, json.dumps(response_dict, default=json_serializer).encode())
        logger.info(f"Response sent for request {response.request_id}")
        
    async def run(self):
        """Run the mock foundation service."""
        await self.connect()
        await self.subscribe()
        
        self.running = True
        logger.info("Mock Foundation service is running. Press Ctrl+C to stop.")
        
        # Keep running until stopped
        while self.running:
            await asyncio.sleep(1)
            
    async def stop(self):
        """Stop the service."""
        logger.info("Stopping Mock Foundation service...")
        self.running = False
        
        if self.subscription:
            await self.subscription.unsubscribe()
            
        if self.nc:
            await self.nc.drain()
            await self.nc.close()
            
        logger.info("Mock Foundation service stopped")


async def setup_trino_test_schema(service: MockFoundationService):
    """Set up minimal test schema in Trino memory catalog."""
    logger.info("Setting up test schema in Trino...")
    
    try:
        conn = service.get_trino_connection()
        cursor = conn.cursor()
        
        # Create test tables in memory catalog
        # Note: Memory catalog tables are created with CREATE TABLE AS SELECT
        
        # Drop existing tables first to ensure schema is fresh
        cursor.execute("DROP TABLE IF EXISTS memory.default.cargo_flights")
        cursor.execute("DROP TABLE IF EXISTS memory.default.hubs")
        
        # Create cargo_flights table with sample data
        # Column names match the fixtures in evals/fixtures.py
        cursor.execute("""
            CREATE TABLE memory.default.cargo_flights AS
            SELECT * FROM (
                VALUES
                    (1, 'JFK', 1500.0, DATE '2024-01-15'),
                    (2, 'JFK', 1200.0, DATE '2024-01-15'),
                    (3, 'LAX', 1800.0, DATE '2024-01-15'),
                    (4, 'LAX', 900.0, DATE '2024-01-16'),
                    (5, 'ORD', 1100.0, DATE '2024-01-16'),
                    (6, 'ORD', 1400.0, DATE '2024-01-16'),
                    (7, 'MIA', 800.0, DATE '2024-01-17'),
                    (8, 'MIA', 750.0, DATE '2024-01-17')
            ) AS t(id, hub, volume, flight_date)
        """)
        
        # Create hubs table
        cursor.execute("""
            CREATE TABLE memory.default.hubs AS
            SELECT * FROM (
                VALUES
                    ('JFK', 'John F. Kennedy International', 'New York', 'USA'),
                    ('LAX', 'Los Angeles International', 'Los Angeles', 'USA'),
                    ('ORD', 'O''Hare International', 'Chicago', 'USA'),
                    ('MIA', 'Miami International', 'Miami', 'USA')
            ) AS t(hub_code, hub_name, city, country)
        """)
        
        logger.info("Test schema created successfully")
        
        # Verify tables
        cursor.execute("SHOW TABLES FROM memory.default")
        tables = cursor.fetchall()
        logger.info(f"Available tables: {[t[0] for t in tables]}")
        
    except Exception as e:
        logger.warning(f"Could not create test schema (may already exist): {e}")


async def setup_trino_foundation_data(service: MockFoundationService):
    """
    Load Foundation demo data into Trino memory catalog.
    
    This loads parquet files from evals/answer-quality/data/ into Trino,
    creating 55+ tables with real cargo/aviation data for answer quality evaluation.
    """
    logger.info("Loading Foundation demo data into Trino...")
    
    try:
        # Import data loader
        from evals.answer_quality import FoundationDataLoader
        
        conn = service.get_trino_connection()
        cursor = conn.cursor()
        
        # Load data using the FoundationDataLoader
        loader = FoundationDataLoader()
        created_tables = loader.setup_trino_sync(cursor)
        
        logger.info(f"Foundation data loaded: {len(created_tables)} tables created")
        
        # List some tables
        cursor.execute("SHOW TABLES FROM memory.default")
        tables = cursor.fetchall()
        logger.info(f"Total tables in Trino: {len(tables)}")
        if len(tables) <= 10:
            logger.info(f"Tables: {[t[0] for t in tables]}")
        else:
            logger.info(f"Sample tables: {[t[0] for t in tables[:10]]}...")
        
    except ImportError as e:
        logger.error(f"Could not import data loader: {e}")
        logger.info("Falling back to test schema...")
        await setup_trino_test_schema(service)
    except Exception as e:
        logger.error(f"Error loading Foundation data: {e}", exc_info=True)
        logger.info("Falling back to test schema...")
        await setup_trino_test_schema(service)


async def main(use_foundation_data: bool = False):
    """Main entry point."""
    # Configuration from environment
    nats_url = os.getenv("NATS_URL", "nats://localhost:4222")
    trino_host = os.getenv("TRINO_HOST", "localhost")
    trino_port = int(os.getenv("TRINO_PORT", "8080"))
    
    service = MockFoundationService(
        nats_url=nats_url,
        trino_host=trino_host,
        trino_port=trino_port,
    )
    
    # Set up signal handlers
    loop = asyncio.get_event_loop()
    
    def signal_handler():
        asyncio.create_task(service.stop())
        
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, signal_handler)
    
    # Set up schema based on mode
    if use_foundation_data:
        await setup_trino_foundation_data(service)
    else:
        await setup_trino_test_schema(service)
    
    # Run the service
    await service.run()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Mock Foundation Service for TTYD Evaluations"
    )
    parser.add_argument(
        "--foundation-data",
        action="store_true",
        help="Load full Foundation demo data (55+ tables) instead of test schema"
    )
    parser.add_argument(
        "--test-schema",
        action="store_true",
        help="Use minimal test schema (cargo_flights, hubs) - this is the default"
    )
    args = parser.parse_args()
    
    use_foundation = args.foundation_data and not args.test_schema
    asyncio.run(main(use_foundation_data=use_foundation))
