"""
Migration service for handling database schema changes
"""
from datetime import datetime, timedelta, UTC
from typing import List, Optional, Dict, Any
from odmantic import AIOEngine, query
from pymongo import ASCENDING, IndexModel
from odmantic import Model

from async_mongo_client import engine
from models.dashboard_models import Dashboard, Tile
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