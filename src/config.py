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

    # Storage settings
    storage_bucket_name: str = pydantic.Field(default="foundation-uploads")
    storage_region: str = pydantic.Field(default="us-east-1")
    
    # S3 credentials
    s3_access_key_id: str = pydantic.Field(default=None)
    s3_secret_access_key: str = pydantic.Field(default=None)
    s3_upload_bucket: str | None = pydantic.Field(default=None)

    # -- CACHE --
    enable_cache_prepopulation: bool = pydantic.Field(default=False)
    cache_prepopulation_interval: int = pydantic.Field(default=300)  # 5 minutes in seconds

    @classmethod
    def load(cls: "type[Config]") -> "Config":
        env = dotenv.find_dotenv(usecwd=True)

        return cls(_env_file=env)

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