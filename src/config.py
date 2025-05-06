import typing as t
import os

import dotenv
import pydantic
import pydantic_settings


class Config(pydantic_settings.BaseSettings):
    """Service configuration base class."""

    model_config = pydantic_settings.SettingsConfigDict(
        env_prefix="mx_",
        extra="ignore",
    )

    name: str = "common"
    admin_password: str = pydantic.Field(default="admin")

    # -- auth

    auth_service_url: str = pydantic.Field(default="https://api.meshx.dev/api/iam/login")

    # -- Auth0 Configuration
    auth0_enabled: bool = pydantic.Field(default=False)
    auth0_domain: str | None = pydantic.Field(default=None)
    auth0_client_id: str | None = pydantic.Field(default=None)
    auth0_client_secret: str | None = pydantic.Field(default=None)
    auth0_audience: str | None = pydantic.Field(default=None)
    auth0_redirect_uri: str | None = pydantic.Field(default=None)

    # -- OLLAMA

    ollama_model_name: str
    ollama_api_url: str

    # -- API Config

    debug: bool = pydantic.Field(default=False)
    env: str
    release_tag: str
    external_host: str
    api_prefix: str = pydantic.Field(default="")
    logging_level: str = pydantic.Field(default="INFO")
    timing_log_level: str = pydantic.Field(default="INFO")

    identifier: str = pydantic.Field(default="")

    # -- MONGO --

    mongo_uri: str = pydantic.Field(default="")
    mongo_database: str = pydantic.Field(default="")

    # -- DATABASE --

    postgres_host: str = pydantic.Field(default="")
    postgres_user: str = pydantic.Field(default="")
    postgres_database: str = pydantic.Field(default="")
    postgres_password: str = pydantic.Field(default="")
    postgres_port: int = pydantic.Field(default=5432)

    @property
    def postgres_dsn(self: t.Self) -> str:
        """Generate postgres dsn from provided configuration."""
        auth = f"{self.postgres_user}:{self.postgres_password}"
        host = f"{self.postgres_host}:{self.postgres_port}"
        return f"postgresql://{auth}@{host}/{self.postgres_database}"

    postgres_pool_min_size: int = pydantic.Field(default=1)
    postgres_pool_max_size: int = pydantic.Field(default=1)

    # -- EVENT PROCESSOR --

    processor_host: str
    processor_port: int = pydantic.Field(default=65433)

    # -- K8S --

    watcher_host: str
    watcher_port: int

    # -- TRINO --

    trino_host: str
    trino_port: int = pydantic.Field(default=8080)
    trino_user: str
    trino_query_timeout: int = pydantic.Field(default=30, description="Default timeout for Trino queries in seconds")

    # -- KAFKA --
    kafka_cluster_host: str

    # -- EVENTS --
    events_kafka_topic: str = pydantic.Field(default="_fndtn_events")

    # -- ARCADE --
    arcade_kafka_topic: str = pydantic.Field(default="_fndtn_arcade")

    # -- AUTH --
    secret_key: str

    keycloak_enabled: bool = pydantic.Field(default=False)
    keycloak_host: str | None = pydantic.Field(default=None)
    keycloak_realm: str | None = pydantic.Field(default=None)
    keycloak_client_id: str | None = pydantic.Field(default=None)
    keycloak_client_secret: str | None = pydantic.Field(default=None)

    proxy_token_enabled: bool = pydantic.Field(default=False)

    # Add this to your Config class
    llm_provider_type: str = pydantic.Field(default="ollama")

    anthropic_api_key: str = pydantic.Field(default=None)
    anthropic_model_name: str = pydantic.Field(default=None)
 
    # -- CACHE --
    enable_cache_prepopulation: bool = pydantic.Field(default=False)
    cache_prepopulation_interval: int = pydantic.Field(default=1200)  # 20 minutes in seconds

    # -- S3 Configuration --
    s3_bucket_name: str = pydantic.Field(default="")
    s3_region: str = pydantic.Field(default="us-east-1") # Default region
    # Optional: Credentials (better to use IAM roles or environment variables)
    aws_access_key_id: str | None = pydantic.Field(default=None)
    aws_secret_access_key: str | None = pydantic.Field(default=None)

    @classmethod
    def load(cls: "type[Config]") -> "Config":
        return cls()

    @property
    def logging_config(self: t.Self) -> dict:
        return {
            "version": 1,
            "disable_existing_loggers": not self.debug,
            "formatters": {
                "default": {
                    "format": "[%(asctime)s][%(name)s:%(lineno)d][%(levelname)s]: %(message)s",
                    "datefmt": "%Y-%m-%d %H:%M:%S",
                },
            },
            "handlers": {
                "default": {
                    "class": "logging.StreamHandler",
                    "level": self.logging_level,
                    "formatter": "default",
                },
            },
            "loggers": {
                "backend": {
                    "handlers": ["default"],
                    "level": self.logging_level,
                    "propagate": False,
                },
                "uvicorn.access": {
                    "handlers": ["default"],
                    "level": self.logging_level,
                    "propagate": False,
                },
            },
        }

config = Config.load()