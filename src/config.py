import typing as t

import pydantic
import pydantic_settings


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

    @property
    def postgres_dsn(self: t.Self) -> str:
        """Generate postgres dsn from provided configuration."""
        auth = f"{self.postgres_user}:{self.postgres_password}"
        host = f"{self.postgres_host}:{self.postgres_port}"
        return f"postgresql://{auth}@{host}/{self.postgres_database}"

    postgres_pool_min_size: int = pydantic.Field(default=5)
    postgres_pool_max_size: int = pydantic.Field(default=20)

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
                        "[%(asctime)s][%(name)s:%(lineno)d][%(levelname)s]: "
                        "%(message)s"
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
