"""
Configuration for NATS Broker
"""

import os
from typing import Optional


def get_nats_url() -> str:
    """Get NATS server URL from environment"""
    return os.getenv("NATS_SERVER_URL", "nats://localhost:4222")


def get_foundation_url() -> str:
    """Get Foundation service URL from environment"""
    return os.getenv("FOUNDATION_SERVER_URL", "https://dev.meshx.dev")


def validate_config() -> None:
    """Validate configuration and raise errors for invalid settings"""
    nats_url = get_nats_url()
    foundation_url = get_foundation_url()

    if not nats_url.startswith(("nats://", "tls://", "ws://", "wss://")):
        raise ValueError(f"Invalid NATS URL format: {nats_url}")

    if not foundation_url.startswith(("http://", "https://")):
        raise ValueError(f"Invalid Foundation URL format: {foundation_url}")


class BrokerConfig:
    """Configuration class for NATS Broker"""

    def __init__(
        self,
        nats_url: Optional[str] = None,
        foundation_url: Optional[str] = None,
    ):
        self.nats_url = nats_url or get_nats_url()
        self.foundation_url = foundation_url or get_foundation_url()
        validate_config()

    def __repr__(self) -> str:
        return (
            f"BrokerConfig(nats_url='{self.nats_url}', "
            f"foundation_url='{self.foundation_url}')"
        )
