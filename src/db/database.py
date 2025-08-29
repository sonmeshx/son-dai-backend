import os
import traceback
from contextlib import contextmanager
from typing import Annotated, AsyncGenerator, Generator

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlmodel import Session, SQLModel, create_engine, select

# Import models to ensure they are registered with SQLModel metadata
from ..config import config
from ..models import __all__  # noqa: F401

# Database configuration
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"postgresql://{config.postgres_user}:{config.postgres_password}"
    f"@{config.postgres_host}:{config.postgres_port}/{config.postgres_database}",
)

ASYNC_DATABASE_URL = os.getenv(
    "ASYNC_DATABASE_URL",
    f"postgresql+asyncpg://{config.postgres_user}:{config.postgres_password}"
    f"@{config.postgres_host}:{config.postgres_port}/{config.postgres_database}",
)

# Create synchronous engine for direct operations
engine = create_engine(
    DATABASE_URL,
    echo=config.debug,  # Set to True to see SQL queries in logs
    pool_pre_ping=True,
    pool_recycle=300,
    pool_size=config.postgres_pool_min_size,
    max_overflow=config.postgres_pool_max_size - config.postgres_pool_min_size,
)

# Create asynchronous engine for async operations
async_engine = create_async_engine(
    ASYNC_DATABASE_URL,
    echo=config.debug,
    pool_pre_ping=True,
    pool_recycle=300,
    future=True,
    pool_size=config.postgres_pool_min_size,
    max_overflow=config.postgres_pool_max_size - config.postgres_pool_min_size,
)

# Create async session factory
async_session = async_sessionmaker(
    async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


def create_db_and_tables():
    """Create all database tables"""
    SQLModel.metadata.create_all(engine)


async def create_db_and_tables_async():
    """Create all database tables asynchronously"""
    async with async_engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)


# TODO: can be removed
def get_session() -> Generator[Session, None, None]:
    """Get a database session (synchronous)"""
    with Session(engine) as session:
        yield session


async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    """Get an async database session"""
    async with async_session() as session:
        try:
            yield session
        except Exception as e:
            print(f"Error in database session: {e} - {traceback.format_exc()}")
            await session.rollback()
            raise
        finally:
            await session.close()


@contextmanager
def get_session_context():
    """Context manager for database sessions"""
    with Session(engine) as session:
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise


# FastAPI dependencies
def get_db():
    """FastAPI dependency for database sessions"""
    return get_session()


async def get_async_db():
    """FastAPI dependency for async database sessions"""
    return get_async_session()


class BaseRepository:
    """Base async repository class for common database operations"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def add(self, model: SQLModel) -> SQLModel:
        """Add a new model to the database asynchronously"""
        print(f"Adding model to database: {model}")
        self.session.add(model)
        print("Model added to session, committing...")
        await self.session.commit()
        print("Commit successful, refreshing model...")
        await self.session.refresh(model)
        print(f"Model refreshed: {model}")
        return model

    async def create(self, model: SQLModel) -> SQLModel:
        """Create a new model in the database (alias for add)"""
        return await self.add(model)

    async def get(self, model_class: type, id: int) -> SQLModel | None:
        """Get a model by ID asynchronously"""
        return await self.session.get(model_class, id)

    async def get_all(self, model_class: type) -> list[SQLModel]:
        """Get all models of a specific class asynchronously"""
        statement = select(model_class)
        result = await self.session.execute(statement)
        return result.scalars().all()

    async def update(self, model: SQLModel) -> SQLModel:
        """Update an existing model asynchronously"""
        self.session.add(model)
        await self.session.commit()
        await self.session.refresh(model)
        return model

    async def delete(self, model: SQLModel) -> None:
        """Delete a model asynchronously"""
        await self.session.delete(model)
        await self.session.commit()

    async def find_by(self, model_class: type, **filters) -> list[SQLModel]:
        """Find models by filters asynchronously"""
        statement = select(model_class)
        for field, value in filters.items():
            if hasattr(model_class, field):
                statement = statement.where(getattr(model_class, field) == value)
        result = await self.session.execute(statement)
        return result.scalars().all()

    async def get_by_name(self, model_class: type, name: str) -> SQLModel | None:
        """Get a model by name asynchronously"""
        statement = select(model_class).where(model_class.name == name)
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()


DbSessionDep = Annotated[AsyncSession, Depends(get_async_session)]
