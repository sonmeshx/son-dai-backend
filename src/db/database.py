from sqlmodel import SQLModel, create_engine, Session, select
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import StaticPool
from typing import Generator, AsyncGenerator
import os
from contextlib import contextmanager
from config import config

# Database configuration
DATABASE_URL = os.getenv(
    "DATABASE_URL", 
    f"postgresql://{config.postgres_user}:{config.postgres_password}@{config.postgres_host}:{config.postgres_port}/{config.postgres_database}"
)

ASYNC_DATABASE_URL = os.getenv(
    "ASYNC_DATABASE_URL",
    f"postgresql+asyncpg://{config.postgres_user}:{config.postgres_password}@{config.postgres_host}:{config.postgres_port}/{config.postgres_database}"
)

# Create synchronous engine for direct operations
engine = create_engine(
    DATABASE_URL,
    echo=config.debug,  # Set to True to see SQL queries in logs
    pool_pre_ping=True,
    pool_recycle=300,
)

# Create asynchronous engine for async operations
async_engine = create_async_engine(
    ASYNC_DATABASE_URL,
    echo=config.debug,
    pool_pre_ping=True,
    pool_recycle=300,
    future=True,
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

def get_session() -> Generator[Session, None, None]:
    """Get a database session (synchronous)"""
    with Session(engine) as session:
        yield session

async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    """Get an async database session"""
    async with async_session() as session:
        try:
            yield session
        except Exception:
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

# Database health check
def check_database_connection() -> bool:
    """Check if database connection is working"""
    try:
        with engine.connect() as conn:
            conn.execute(select(1))
        return True
    except Exception as e:
        print(f"Database connection failed: {e}")
        return False

async def check_async_database_connection() -> bool:
    """Check if async database connection is working"""
    try:
        async with async_engine.begin() as conn:
            await conn.execute(select(1))
        return True
    except Exception as e:
        print(f"Async database connection failed: {e}")
        return False

# FastAPI dependencies
def get_db():
    """FastAPI dependency for database sessions"""
    return get_session()

async def get_async_db():
    """FastAPI dependency for async database sessions"""
    return get_async_session()

# Repository pattern base classes
class BaseRepository:
    """Base repository class for common database operations"""
    
    def __init__(self, session: Session):
        self.session = session
    
    def add(self, model: SQLModel) -> SQLModel:
        """Add a new model to the database"""
        self.session.add(model)
        self.session.commit()
        self.session.refresh(model)
        return model
    
    def get(self, model_class: type, id: int) -> SQLModel | None:
        """Get a model by ID"""
        return self.session.get(model_class, id)
    
    def get_all(self, model_class: type) -> list[SQLModel]:
        """Get all models of a specific class"""
        statement = select(model_class)
        return self.session.exec(statement).all()
    
    def update(self, model: SQLModel) -> SQLModel:
        """Update an existing model"""
        self.session.add(model)
        self.session.commit()
        self.session.refresh(model)
        return model
    
    def delete(self, model: SQLModel) -> None:
        """Delete a model"""
        self.session.delete(model)
        self.session.commit()

class AsyncBaseRepository:
    """Base async repository class for common database operations"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def add(self, model: SQLModel) -> SQLModel:
        """Add a new model to the database asynchronously"""
        self.session.add(model)
        await self.session.commit()
        await self.session.refresh(model)
        return model
    
    async def get(self, model_class: type, id: int) -> SQLModel | None:
        """Get a model by ID asynchronously"""
        return await self.session.get(model_class, id)
    
    async def get_all(self, model_class: type) -> list[SQLModel]:
        """Get all models of a specific class asynchronously"""
        statement = select(model_class)
        result = await self.session.exec(statement)
        return result.all()
    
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
        result = await self.session.exec(statement)
        return result.all()
