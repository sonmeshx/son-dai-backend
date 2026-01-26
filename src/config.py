import typing as t

import pydantic
import pydantic_settings
from pydantic import AliasChoices


class Config(pydantic_settings.BaseSettings):
    """Service configuration base class."""

    model_config = pydantic_settings.SettingsConfigDict(
        env_prefix="mx_",
        extra="ignore",
        env_file=".env",
        env_file_encoding="utf-8",
    )

    # -- Auth0 Configuration
    auth0_domain: str
    auth0_client_id: str
    auth0_audience: str
    auth0_algorithms: list[str] = pydantic.Field(default=["RS256"])
    auth0_issuer: str

    # -- API Config

    debug: bool = pydantic.Field(default=False)
    env: str
    release_tag: str
    logging_level: str = pydantic.Field(default="INFO")

    # -- DATABASE --

    postgres_host: str = pydantic.Field(default="")
    postgres_user: str = pydantic.Field(default="")
    postgres_database: str = pydantic.Field(default="")
    postgres_password: str = pydantic.Field(default="")
    postgres_port: int = pydantic.Field(default=5432)

    nats_url: str = pydantic.Field(default="")
    nats_subject_prefix: str = pydantic.Field(default="")
    nats_stream_name: str = pydantic.Field(default="")
    nats_nkeys_enabled: bool = pydantic.Field(default=False)
    nats_nkeys_secret: str = pydantic.Field(default="")
    nats_auto_create_stream: bool = pydantic.Field(default=True)

    @property
    def postgres_dsn(self: t.Self) -> str:
        """Generate postgres dsn from provided configuration."""
        auth = f"{self.postgres_user}:{self.postgres_password}"
        host = f"{self.postgres_host}:{self.postgres_port}"
        return f"postgresql://{auth}@{host}/{self.postgres_database}"

    # Database connection pool configuration
    # min_size: minimum connections to keep open (increases with load)
    # max_size: maximum total connections (min_size + max_overflow)
    # Recommended: min=10-20, max=40-60 for production workloads
    postgres_pool_min_size: int = pydantic.Field(
        default=20,
        description="Minimum number of database connections in the pool",
    )
    postgres_pool_max_size: int = pydantic.Field(
        default=100,
        description="Maximum total database connections (pool_size + max_overflow)",
    )

    # -- FILE STORAGE --

    storage_bucket_name: str = pydantic.Field(default="dashboard-images")
    storage_base_url: str = pydantic.Field(default="https://storage.meshx.com")
    storage_region: str = pydantic.Field(default="us-east-1")

    # AWS credentials (supports both AWS_* and storage_* env vars)
    # Note: validation_alias takes precedence over env_prefix, so we use explicit env var names
    storage_access_key: str = pydantic.Field(
        default="",
        validation_alias=AliasChoices("AWS_ACCESS_KEY_ID", "storage_access_key"),
    )
    storage_secret_key: str = pydantic.Field(
        default="",
        validation_alias=AliasChoices("AWS_SECRET_ACCESS_KEY", "storage_secret_key"),
    )
    storage_endpoint_url: str = pydantic.Field(
        default="",
        validation_alias=AliasChoices("AWS_ENDPOINT_URL", "storage_endpoint_url"),
    )

    # File upload limits
    max_file_size_mb: int = pydantic.Field(default=5)
    allowed_image_types: list[str] = pydantic.Field(
        default=["image/jpeg", "image/png", "image/gif", "image/webp"]
    )

    # -- Foundation/Organization Configuration --
    foundation_organization: str = pydantic.Field(default="demo")

    # -- TTYD Configuration --
    openai_api_key: str = pydantic.Field(default="")
    openai_model: str = pydantic.Field(default="gpt-4-turbo-preview")
    openai_embedding_model: str = pydantic.Field(default="text-embedding-3-large")

    # Azure OpenAI Configuration (optional, falls back to OpenAI if not set)
    azure_openai_endpoint: str = pydantic.Field(default="")
    azure_openai_api_version: str = pydantic.Field(default="2024-02-15-preview")
    azure_openai_deployment_name: str = pydantic.Field(default="")
    azure_openai_embedding_deployment_name: str = pydantic.Field(default="")

    qdrant_host: str = pydantic.Field(default="localhost")
    qdrant_port: int = pydantic.Field(default=6333)
    qdrant_collection: str = pydantic.Field(default="table_schemas")

    ttyd_max_tables: int = pydantic.Field(default=10)
    ttyd_max_columns_per_table: int = pydantic.Field(default=50)

    # Local Trino for SQL validation
    local_trino_enabled: bool = pydantic.Field(default=False)
    local_trino_host: str = pydantic.Field(default="localhost")
    local_trino_port: int = pydantic.Field(default=8080)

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
                    "format": (
                        "[%(asctime)s][%(name)s:%(lineno)d][%(levelname)s]: %(message)s"
                    ),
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
