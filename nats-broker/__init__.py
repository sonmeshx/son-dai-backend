"""
NATS Broker Package

This package provides NATS-based query processing capabilities.
It includes a query processor that listens for SQL queries via NATS
and executes them using the Foundation service.
"""

from .client import NATSBrokerClient, create_nats_broker_client, run_broker_service
from .config import BrokerConfig
from .foundation_client import FoundationClient
from .models import QueryRequest, QueryResponse
from .processor import NATSQueryProcessor

__all__ = [
    "NATSQueryProcessor",
    "NATSBrokerClient",
    "create_nats_broker_client",
    "run_broker_service",
    "QueryRequest",
    "QueryResponse",
    "FoundationClient",
    "BrokerConfig",
]

__version__ = "1.0.0"
