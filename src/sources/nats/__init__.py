"""
NATS Package

This package contains the NATS client and service components for handling
asynchronous communication via NATS messaging.
"""

from .client import NATSClient, get_nats_client
from .service import NATSService, create_nats_service

__all__ = ["NATSClient", "get_nats_client", "NATSService", "create_nats_service"]
