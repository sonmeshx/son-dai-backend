"""
NATS Package

This package contains the NATS client and service components for handling
asynchronous communication via NATS messaging.
"""

from .client import NATSClient
from .service import NATSService, create_nats_service

__all__ = ["NATSClient", "NATSService", "create_nats_service"]
