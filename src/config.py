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

    # -- Auth0 Configuration
    auth0_domain: str
    auth0_client_id: str
    auth0_audience: str
    auth0_algorithms: list[str] = pydantic.Field(default=["RS256"])
    auth0_issuer: str
    auth0_management_api_token: str = pydantic.Field(
        default="", description="Auth0 Management API token for user operations"
    )
    auth0_management_api_audience: str = pydantic.Field(
        default="", description="Auth0 Management API audience"
    )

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

    postgres_pool_min_size: int = pydantic.Field(default=5)
    postgres_pool_max_size: int = pydantic.Field(default=20)

    # -- TRINO --

    trino_host: str
    trino_port: int = pydantic.Field(default=8080)
    trino_user: str
    trino_query_timeout: int = pydantic.Field(
        default=30, description="Default timeout for Trino queries in seconds"
    )

    # Add this to your Config class
    llm_provider_type: str = pydantic.Field(default="ollama")

    anthropic_api_key: str = pydantic.Field(default=None)
    anthropic_model_name: str = pydantic.Field(default=None)

    # -- CACHE --
    enable_cache_prepopulation: bool = pydantic.Field(default=False)
    cache_prepopulation_interval: int = pydantic.Field(
        default=1200
    )  # 20 minutes in seconds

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
