"""
Migration service for handling database schema changes
"""
from datetime import datetime, timedelta, UTC
from typing import List, Optional, Dict, Any
from odmantic import AIOEngine, query
from pymongo import ASCENDING, DESCENDING, IndexModel
from odmantic import Model

from async_mongo_client import engine
from models.dashboard_models import Dashboard, Tile
from models.user_conversations import Conversation, Message, UserFeedback, UserActivityStat
import logging

logger = logging.getLogger(__name__)


class MigrationRecord(Model):
    """Model for tracking migration history"""
    version: str
    description: str
    applied_at: datetime
    status: str = "completed"  # completed, failed, rolled_back

    model_config = {
        "collection": "migrations"
    }


class MigrationService:
    """Service for managing database migrations"""
    
    def __init__(self):
        self.migrations = [
            {
                "version": "20240701_000000",
                "description": "Initial migration - cleanup",
                "up": self._tile_cleanup,
                "down": self._pass
            }
        ]
    
    async def _tile_cleanup(self):        
        await engine.client.get_database(engine.database.name).drop_collection("tile")

    
    async def _pass(self):
        pass
        
    
    async def get_applied_migrations(self) -> List[str]:
        """Get list of already applied migrations"""
        migrations = await engine.find(MigrationRecord)
        return [m.version for m in migrations]
    
    async def run_migrations(self) -> None:
        """Run all pending migrations"""
        applied = await self.get_applied_migrations()
        
        for migration in self.migrations:
            if migration["version"] not in applied:
                try:
                    # Run the migration
                    await migration["up"]()
                    
                    # Record the migration
                    await engine.save(MigrationRecord(
                        version=migration["version"],
                        description=migration["description"],
                        applied_at=datetime.now(),
                        status="completed"
                    ))
                    
                except Exception as e:
                    # Record failed migration
                    await engine.save(MigrationRecord(
                        version=migration["version"],
                        description=f"{migration['description']} - Failed: {str(e)}",
                        applied_at=datetime.now(),
                        status="failed"
                    ))
                    raise
    
    async def rollback_migration(self, version: str) -> None:
        """Rollback a specific migration"""
        migration = next((m for m in self.migrations if m["version"] == version), None)
        if not migration:
            raise ValueError(f"Migration {version} not found")
        
        try:
            # Run the rollback
            await migration["down"]()
            
            # Update migration record
            migration_record = await engine.find_one(MigrationRecord, MigrationRecord.version == version)
            if migration_record:
                migration_record.status = "rolled_back"
                await engine.save(migration_record)
            
        except Exception as e:
            raise RuntimeError(f"Failed to rollback migration {version}: {str(e)}")
    
    async def get_migration_status(self) -> List[dict]:
        """Get status of all migrations"""
        applied = await self.get_applied_migrations()
        return [
            {
                "version": m["version"],
                "description": m["description"],
                "status": "applied" if m["version"] in applied else "pending"
            }
            for m in self.migrations
        ] 

async def create_conversations_indexes():
    """Create indexes for conversation-related collections"""
    try:
        # Get MongoDB collections
        conversations_collection = engine.get_collection(Conversation)
        messages_collection = engine.get_collection(Message)
        feedback_collection = engine.get_collection(UserFeedback)
        stats_collection = engine.get_collection(UserActivityStat)
        
        # Create indexes for Conversations
        await conversations_collection.create_index([("user_id", ASCENDING), ("is_active", ASCENDING)])
        await conversations_collection.create_index([("updated_at", DESCENDING)])
        
        # Create indexes for Messages
        await messages_collection.create_index([("conversation_id", ASCENDING), ("timestamp", ASCENDING)])
        await messages_collection.create_index([("user_id", ASCENDING)])
        
        # Create indexes for UserFeedback
        await feedback_collection.create_index([("message_id", ASCENDING)])
        await feedback_collection.create_index([("user_id", ASCENDING)])
        await feedback_collection.create_index([("conversation_id", ASCENDING)])
        
        # Create indexes for UserActivityStat
        await stats_collection.create_index([("user_id", ASCENDING), ("date", ASCENDING)], unique=True)
        
        logger.info("Created indexes for conversation-related collections")
        
        # Record migration
        migration = MigrationRecord(
            version="conversation-indexes-1.0",
            description="Created indexes for conversation-related collections",
            applied_at=datetime.now(UTC)
        )
        await engine.save(migration)
        
        return True
    except Exception as e:
        logger.error(f"Error creating conversation indexes: {e}")
        return False

async def run_migrations():
    """Run all pending migrations"""
    try:
        # Check for existing migrations to avoid running them again
        migrations = await engine.find(MigrationRecord)
        applied_versions = {m.version for m in migrations}
        
        # Run migrations if they haven't been applied yet
        
        # Conversations indexes
        if "conversation-indexes-1.0" not in applied_versions:
            logger.info("Running migration: conversation-indexes-1.0")
            await create_conversations_indexes()
            
        # Add future migrations here
        
        logger.info("All migrations completed successfully")
        return True
    except Exception as e:
        logger.error(f"Error running migrations: {e}")
        return False 