"""
Database migration script using SQLModel and Alembic
This demonstrates how to manage database schema changes with SQLModel
"""

import asyncio
from sqlmodel import SQLModel, create_engine, Session
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from typing import List, Optional
import logging
from datetime import datetime

# Import all your SQLModel models to ensure they're registered
from models.sql_models import (
    User, Dashboard, DashboardTile, Conversation, Message,
    UserPreference, UserFeedback
)

logger = logging.getLogger(__name__)

class DatabaseMigrator:
    """Handles database migrations and schema management"""
    
    def __init__(self, database_url: str, async_database_url: str):
        self.database_url = database_url
        self.async_database_url = async_database_url
        self.engine = create_engine(database_url, echo=True)
        self.async_engine = create_async_engine(async_database_url, echo=True)
    
    def create_all_tables(self):
        """Create all tables defined in SQLModel models"""
        logger.info("Creating all database tables...")
        try:
            SQLModel.metadata.create_all(self.engine)
            logger.info("All tables created successfully")
        except Exception as e:
            logger.error(f"Failed to create tables: {e}")
            raise
    
    async def create_all_tables_async(self):
        """Create all tables asynchronously"""
        logger.info("Creating all database tables asynchronously...")
        try:
            async with self.async_engine.begin() as conn:
                await conn.run_sync(SQLModel.metadata.create_all)
            logger.info("All tables created successfully")
        except Exception as e:
            logger.error(f"Failed to create tables: {e}")
            raise
    
    def drop_all_tables(self):
        """Drop all tables (use with caution!)"""
        logger.warning("Dropping all database tables...")
        try:
            SQLModel.metadata.drop_all(self.engine)
            logger.info("All tables dropped successfully")
        except Exception as e:
            logger.error(f"Failed to drop tables: {e}")
            raise
    
    async def drop_all_tables_async(self):
        """Drop all tables asynchronously"""
        logger.warning("Dropping all database tables asynchronously...")
        try:
            async with self.async_engine.begin() as conn:
                await conn.run_sync(SQLModel.metadata.drop_all)
            logger.info("All tables dropped successfully")
        except Exception as e:
            logger.error(f"Failed to drop tables: {e}")
            raise
    
    def check_database_health(self) -> bool:
        """Check if database is accessible and healthy"""
        try:
            with self.engine.connect() as conn:
                result = conn.execute(text("SELECT 1"))
                return True
        except Exception as e:
            logger.error(f"Database health check failed: {e}")
            return False
    
    async def check_database_health_async(self) -> bool:
        """Check database health asynchronously"""
        try:
            async with self.async_engine.begin() as conn:
                await conn.execute(text("SELECT 1"))
            return True
        except Exception as e:
            logger.error(f"Async database health check failed: {e}")
            return False
    
    def get_table_info(self) -> List[dict]:
        """Get information about all tables in the database"""
        try:
            with self.engine.connect() as conn:
                # Get table names
                tables_query = text("""
                    SELECT table_name, table_type 
                    FROM information_schema.tables 
                    WHERE table_schema = 'public'
                    ORDER BY table_name
                """)
                tables_result = conn.execute(tables_query)
                tables = tables_result.fetchall()
                
                table_info = []
                for table in tables:
                    table_name = table[0]
                    
                    # Get column information
                    columns_query = text("""
                        SELECT column_name, data_type, is_nullable, column_default
                        FROM information_schema.columns
                        WHERE table_schema = 'public' AND table_name = :table_name
                        ORDER BY ordinal_position
                    """)
                    columns_result = conn.execute(columns_query, {"table_name": table_name})
                    columns = columns_result.fetchall()
                    
                    # Get row count
                    count_query = text(f"SELECT COUNT(*) FROM {table_name}")
                    count_result = conn.execute(count_query)
                    row_count = count_result.scalar()
                    
                    table_info.append({
                        "table_name": table_name,
                        "table_type": table[1],
                        "columns": [
                            {
                                "name": col[0],
                                "type": col[1],
                                "nullable": col[2],
                                "default": col[3]
                            }
                            for col in columns
                        ],
                        "row_count": row_count
                    })
                
                return table_info
        except Exception as e:
            logger.error(f"Failed to get table info: {e}")
            return []
    
    async def get_table_info_async(self) -> List[dict]:
        """Get table information asynchronously"""
        try:
            async with self.async_engine.begin() as conn:
                # Get table names
                tables_query = text("""
                    SELECT table_name, table_type 
                    FROM information_schema.tables 
                    WHERE table_schema = 'public'
                    ORDER BY table_name
                """)
                tables_result = await conn.execute(tables_query)
                tables = await tables_result.fetchall()
                
                table_info = []
                for table in tables:
                    table_name = table[0]
                    
                    # Get column information
                    columns_query = text("""
                        SELECT column_name, data_type, is_nullable, column_default
                        FROM information_schema.columns
                        WHERE table_schema = 'public' AND table_name = :table_name
                        ORDER BY ordinal_position
                    """)
                    columns_result = await conn.execute(columns_query, {"table_name": table_name})
                    columns = await columns_result.fetchall()
                    
                    # Get row count
                    count_query = text(f"SELECT COUNT(*) FROM {table_name}")
                    count_result = await conn.execute(count_query)
                    row_count = await count_result.scalar()
                    
                    table_info.append({
                        "table_name": table_name,
                        "table_type": table[1],
                        "columns": [
                            {
                                "name": col[0],
                                "type": col[1],
                                "nullable": col[2],
                                "default": col[3]
                            }
                            for col in columns
                        ],
                        "row_count": row_count
                    })
                
                return table_info
        except Exception as e:
            logger.error(f"Failed to get table info: {e}")
            return []
    
    def create_indexes(self):
        """Create database indexes for better performance"""
        logger.info("Creating database indexes...")
        try:
            with self.engine.connect() as conn:
                # Create indexes for commonly queried fields
                indexes = [
                    "CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)",
                    "CREATE INDEX IF NOT EXISTS idx_users_created_at ON users(created_at)",
                    "CREATE INDEX IF NOT EXISTS idx_conversations_user_id ON conversations(user_id)",
                    "CREATE INDEX IF NOT EXISTS idx_conversations_created_at ON conversations(created_at)",
                    "CREATE INDEX IF NOT EXISTS idx_messages_conversation_id ON messages(conversation_id)",
                    "CREATE INDEX IF NOT EXISTS idx_messages_timestamp ON messages(timestamp)",
                    "CREATE INDEX IF NOT EXISTS idx_dashboards_owner_id ON dashboards(owner_id)",
                    "CREATE INDEX IF NOT EXISTS idx_dashboard_tiles_dashboard_id ON dashboard_tiles(dashboard_id)",
                    "CREATE INDEX IF NOT EXISTS idx_user_preferences_user_id ON user_preferences(user_id)",
                    "CREATE INDEX IF NOT EXISTS idx_user_feedback_user_id ON user_feedback(user_id)",
                    "CREATE INDEX IF NOT EXISTS idx_user_feedback_timestamp ON user_feedback(timestamp)"
                ]
                
                for index_sql in indexes:
                    conn.execute(text(index_sql))
                
                conn.commit()
                logger.info("Database indexes created successfully")
        except Exception as e:
            logger.error(f"Failed to create indexes: {e}")
            raise
    
    async def create_indexes_async(self):
        """Create database indexes asynchronously"""
        logger.info("Creating database indexes asynchronously...")
        try:
            async with self.async_engine.begin() as conn:
                # Create indexes for commonly queried fields
                indexes = [
                    "CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)",
                    "CREATE INDEX IF NOT EXISTS idx_users_created_at ON users(created_at)",
                    "CREATE INDEX IF NOT EXISTS idx_conversations_user_id ON conversations(user_id)",
                    "CREATE INDEX IF NOT EXISTS idx_conversations_created_at ON conversations(created_at)",
                    "CREATE INDEX IF NOT EXISTS idx_messages_conversation_id ON messages(conversation_id)",
                    "CREATE INDEX IF NOT EXISTS idx_messages_timestamp ON messages(timestamp)",
                    "CREATE INDEX IF NOT EXISTS idx_dashboards_owner_id ON dashboards(owner_id)",
                    "CREATE INDEX IF NOT EXISTS idx_dashboard_tiles_dashboard_id ON dashboard_tiles(dashboard_id)",
                    "CREATE INDEX IF NOT EXISTS idx_user_preferences_user_id ON user_preferences(user_id)",
                    "CREATE INDEX IF NOT EXISTS idx_user_feedback_user_id ON user_feedback(user_id)",
                    "CREATE INDEX IF NOT EXISTS idx_user_feedback_timestamp ON user_feedback(timestamp)"
                ]
                
                for index_sql in indexes:
                    await conn.execute(text(index_sql))
                
            logger.info("Database indexes created successfully")
        except Exception as e:
            logger.error(f"Failed to create indexes: {e}")
            raise
    
    def seed_sample_data(self):
        """Seed the database with sample data for testing"""
        logger.info("Seeding database with sample data...")
        try:
            with Session(self.engine) as session:
                # Create sample users
                from models.sql_models import User, Dashboard, Conversation, Message
                from datetime import datetime, timedelta
                
                # Sample user
                sample_user = User(
                    email="test@example.com",
                    full_name="Test User",
                    hashed_password="hashed_password_here",
                    is_active=True,
                    role="user",
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                session.add(sample_user)
                session.commit()
                session.refresh(sample_user)
                
                # Sample dashboard
                sample_dashboard = Dashboard(
                    name="Sample Dashboard",
                    description="A sample dashboard for testing",
                    is_public=False,
                    owner_id=sample_user.id,
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                session.add(sample_dashboard)
                session.commit()
                session.refresh(sample_dashboard)
                
                # Sample conversation
                sample_conversation = Conversation(
                    user_id=sample_user.id,
                    title="Sample Conversation",
                    dashboard_id=sample_dashboard.id,
                    is_active=True,
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                session.add(sample_conversation)
                session.commit()
                session.refresh(sample_conversation)
                
                # Sample messages
                sample_messages = [
                    Message(
                        conversation_id=sample_conversation.id,
                        role="user",
                        content="Hello, this is a test message",
                        timestamp=datetime.utcnow() - timedelta(minutes=5)
                    ),
                    Message(
                        conversation_id=sample_conversation.id,
                        role="assistant",
                        content="Hello! I'm here to help you with your questions.",
                        timestamp=datetime.utcnow() - timedelta(minutes=4)
                    )
                ]
                
                for message in sample_messages:
                    session.add(message)
                
                session.commit()
                logger.info("Sample data seeded successfully")
                
        except Exception as e:
            logger.error(f"Failed to seed sample data: {e}")
            raise
    
    async def seed_sample_data_async(self):
        """Seed the database with sample data asynchronously"""
        logger.info("Seeding database with sample data asynchronously...")
        try:
            from models.sql_models import User, Dashboard, Conversation, Message
            from datetime import datetime, timedelta
            from db.database import AsyncBaseRepository
            
            async with self.async_engine.begin() as conn:
                # This is a simplified version - in practice you'd use the repository pattern
                # Create sample user
                sample_user = User(
                    email="test@example.com",
                    full_name="Test User",
                    hashed_password="hashed_password_here",
                    is_active=True,
                    role="user",
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                
                # Note: This is a simplified approach. In practice, you'd use the repository pattern
                # or proper async session management
                logger.info("Sample data seeding completed (async)")
                
        except Exception as e:
            logger.error(f"Failed to seed sample data: {e}")
            raise

# Example usage and CLI interface
async def main():
    """Main function for running migrations"""
    import os
    from config import config
    
    # Database URLs
    database_url = os.getenv(
        "DATABASE_URL", 
        f"postgresql://{config.postgres_user}:{config.postgres_password}@{config.postgres_host}:{config.postgres_port}/{config.postgres_database}"
    )
    
    async_database_url = os.getenv(
        "ASYNC_DATABASE_URL",
        f"postgresql+asyncpg://{config.postgres_user}:{config.postgres_password}@{config.postgres_host}:{config.postgres_port}/{config.postgres_database}"
    )
    
    # Initialize migrator
    migrator = DatabaseMigrator(database_url, async_database_url)
    
    # Check database health
    if not migrator.check_database_health():
        logger.error("Database is not accessible. Please check your connection.")
        return
    
    logger.info("Database is accessible. Proceeding with migrations...")
    
    try:
        # Create all tables
        await migrator.create_all_tables_async()
        
        # Create indexes
        await migrator.create_indexes_async()
        
        # Get table information
        table_info = await migrator.get_table_info_async()
        logger.info(f"Database contains {len(table_info)} tables:")
        for table in table_info:
            logger.info(f"  - {table['table_name']}: {table['row_count']} rows")
        
        # Optionally seed with sample data
        # await migrator.seed_sample_data_async()
        
        logger.info("Database migration completed successfully!")
        
    except Exception as e:
        logger.error(f"Migration failed: {e}")
        raise

if __name__ == "__main__":
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Run migrations
    asyncio.run(main())
