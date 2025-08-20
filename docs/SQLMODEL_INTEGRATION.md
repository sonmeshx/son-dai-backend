# SQLModel Integration Guide

This guide explains how to use SQLModel in your DAI Backend project. SQLModel is a modern Python library that combines SQLAlchemy and Pydantic for type-safe database operations.

## What is SQLModel?

SQLModel is a library that combines the best of SQLAlchemy and Pydantic:
- **SQLAlchemy**: Powerful ORM for database operations
- **Pydantic**: Data validation and serialization
- **Type Safety**: Full type hints support with mypy
- **FastAPI Integration**: Seamless integration with FastAPI

## Key Benefits

1. **Unified Models**: One model class for both database operations and API validation
2. **Type Safety**: Full type checking support
3. **Automatic Validation**: Pydantic validation for all data
4. **FastAPI Ready**: Perfect integration with FastAPI
5. **Async Support**: Full async/await support
6. **PostgreSQL Ready**: Optimized for PostgreSQL databases

## Installation

The required dependencies have been added to your `pyproject.toml`:

```toml
dependencies = [
    "sqlmodel>=0.0.24",
    "sqlalchemy>=2.0.0",
    # ... other dependencies
]
```

Install the new dependencies:

```bash
uv sync
```

## Project Structure

```
src/
├── models/
│   ├── sql_models.py          # SQLModel models (primary)
│   └── __init__.py            # Model exports
├── db/
│   └── database.py            # Database configuration and session management
├── services/
│   └── sql_user_service.py    # Example service using SQLModel
└── routes/
    └── sql_user_routes.py     # Example FastAPI routes
```

## Core Concepts

### 1. Model Definition

SQLModel uses a pattern where you define:
- **Base Model**: Common fields shared across related models
- **Table Model**: Database model with `table=True`
- **Create Model**: Input model for creating records
- **Update Model**: Input model for updating records
- **Response Model**: Output model for API responses

```python
from sqlmodel import SQLModel, Field

class UserBase(SQLModel):
    """Base user model with common fields"""
    email: str = Field(unique=True, index=True)
    full_name: str
    is_active: bool = True

class User(UserBase, table=True):
    """User model for database operations"""
    __tablename__ = "users"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    hashed_password: str

class UserCreate(UserBase):
    """Model for creating a new user (API input)"""
    password: str

class UserResponse(UserBase):
    """Model for user API responses (excludes sensitive data)"""
    id: int
```

### 2. Database Configuration

The database configuration is in `src/db/database.py`:

```python
from sqlmodel import SQLModel, create_engine, Session
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession

# PostgreSQL connection
engine = create_engine(DATABASE_URL, echo=config.debug)
async_engine = create_async_engine(ASYNC_DATABASE_URL, echo=config.debug)

# Session management
def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session

async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    async with async_session() as session:
        yield session
```

### 3. Application Lifespan

The application automatically initializes the database on startup:

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan setup and teardown"""
    logger.info("Starting application...")
    
    # Initialize PostgreSQL database and create tables
    from db.database import create_db_and_tables_async, check_async_database_connection
    try:
        if await check_async_database_connection():
            await create_db_and_tables_async()
            logger.info("PostgreSQL tables created/verified")
    except Exception as e:
        logger.error(f"PostgreSQL initialization failed: {e}")
    
    yield
    
    # Cleanup on shutdown
    logger.info("Shutting down application...")
```

## Usage Examples

### 1. Creating Models

```python
from models.sql_models import User, UserCreate, UserResponse

# Create a new user
user_data = UserCreate(
    email="john@example.com",
    full_name="John Doe",
    password="secure_password"
)

# The service handles the creation
user_service = SQLUserService(session)
user = await user_service.create_user(user_data)
```

### 2. Querying Data

```python
from sqlmodel import select

# Get user by email
statement = select(User).where(User.email == "john@example.com")
result = await session.exec(statement)
user = result.first()

# Get users with filtering
statement = select(User).where(User.is_active == True)
users = await session.exec(statement).all()
```

### 3. Relationships

```python
class Dashboard(SQLModel, table=True):
    __tablename__ = "dashboards"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    owner_id: int = Field(foreign_key="users.id")
    
    # Relationships
    owner: User = Relationship(back_populates="dashboards")
    tiles: List["DashboardTile"] = Relationship(back_populates="dashboard")

# Query with relationships
statement = select(Dashboard).where(Dashboard.owner_id == user_id)
dashboards = await session.exec(statement).all()

# Access related data
for dashboard in dashboards:
    print(f"Dashboard: {dashboard.name}")
    print(f"Owner: {dashboard.owner.full_name}")
```

## Database Setup

### 1. Environment Variables

Make sure these environment variables are set:

```bash
# Database configuration
DATABASE_URL=postgresql://user:password@localhost:5432/database
ASYNC_DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/database

# Or use the config from your existing configuration
POSTGRES_USER=your_user
POSTGRES_PASSWORD=your_password
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DATABASE=your_database
```

### 2. Database Initialization

The database is automatically initialized when your application starts. No manual initialization is required.

### 3. Manual Table Creation

```python
from db.database import create_db_and_tables

# Create all tables
create_db_and_tables()
```

## FastAPI Integration

```python
from fastapi import APIRouter, Depends, HTTPException
from db.database import get_async_db
from services.sql_user_service import SQLUserService

router = APIRouter()

@router.post("/users", response_model=UserResponse)
async def create_user(
    user_data: UserCreate,
    user_service: SQLUserService = Depends(get_user_service)
):
    try:
        user = await user_service.create_user(user_data)
        return user
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
```

## Best Practices

### 1. Model Organization

- Keep base models simple and focused
- Use separate models for different operations (Create, Update, Response)
- Include validation rules in the models
- Use computed fields for derived data

### 2. Database Operations

- Use async operations for better performance
- Implement proper error handling
- Use transactions for complex operations
- Implement proper indexing for performance

### 3. API Design

- Use consistent response models
- Implement proper pagination
- Use appropriate HTTP status codes
- Implement proper authentication and authorization

## Testing

### 1. Unit Tests

```python
import pytest
from sqlmodel import SQLModel, create_engine
from sqlalchemy.pool import StaticPool
from services.sql_user_service import SQLUserService

@pytest.fixture
def test_engine():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return engine

async def test_create_user(test_session):
    service = SQLUserService(test_session)
    user_data = UserCreate(
        email="test@example.com",
        full_name="Test User",
        password="password"
    )
    
    user = await service.create_user(user_data)
    assert user.email == "test@example.com"
```

## Troubleshooting

### Common Issues

1. **Import Errors**: Make sure all models are imported before creating tables
2. **Connection Issues**: Check database credentials and network connectivity
3. **Type Errors**: Ensure proper type hints and use mypy for type checking
4. **Performance Issues**: Check database indexes and query optimization

### Debug Mode

Enable debug mode to see SQL queries:

```python
engine = create_engine(DATABASE_URL, echo=True)
```

### Logging

Configure logging for better debugging:

```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

## Next Steps

1. **Review Models**: Examine the models in `src/models/sql_models.py`
2. **Set Up Database**: Configure your PostgreSQL database
3. **Test Integration**: Test the example routes and services
4. **Customize**: Adapt the models and services to your specific needs
5. **Add Features**: Build upon the foundation with additional functionality

## Additional Resources

- [SQLModel Documentation](https://sqlmodel.tiangolo.com/)
- [SQLAlchemy Documentation](https://docs.sqlalchemy.org/)
- [Pydantic Documentation](https://pydantic-docs.helpmanual.io/)
- [FastAPI Documentation](https://fastapi.tiangolo.com/)

## Support

If you encounter issues or have questions:

1. Check the troubleshooting section above
2. Review the example code in the project
3. Consult the official documentation
4. Check for similar issues in the project's issue tracker
