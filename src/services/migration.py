"""
Migration service for handling database schema changes
"""
from datetime import datetime, timedelta, UTC
from typing import List, Optional, Dict, Any
from odmantic import AIOEngine, query
from pymongo import ASCENDING, DESCENDING, IndexModel, UpdateOne
from odmantic import Model
from bson import ObjectId

from async_mongo_client import engine
from models.dashboard_models import Dashboard, Tile, ReferenceMetricType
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


# --- Helper for Reference Metric Migration ---
# (Adapted from standalone script)
def _map_metric_helper(metric_type_str: str, target_value_from_doc: Optional[float]) -> Optional[Dict]:
    """Maps old metric string and target value to new reference metric object."""
    if metric_type_str == "previous_day":
        return {"type": "previous_day", "name": "Yesterday", "params": {}}
    elif metric_type_str == "previous_week":
        return {"type": "previous_week", "name": "Last Week", "params": {}}
    elif metric_type_str == "previous_month":
        return {"type": "previous_month", "name": "Last Month", "params": {}}
    elif metric_type_str == "moving_average":
        # Using the requested default window size of 5
        return {"type": "moving_average", "name": "5-day avg", "params": {"window_size": 5}}
    elif metric_type_str == "target":
        # Use existing target_value if it's a valid number, otherwise default to 10
        target_val = 10.0 # Default value
        if target_value_from_doc is not None:
             try:
                 target_val = float(target_value_from_doc)
             except (TypeError, ValueError):
                 logger.warning(f"Found non-numeric target_value '{target_value_from_doc}', using default 10.")
                 target_val = 10.0
        # Ensure params structure matches the model for ReferenceMetric
        return {"type": "target", "name": "Target", "params": {"value": target_val}} 
    else:
        logger.warning(f"Unsupported metric type found: '{metric_type_str}'. Skipping.")
        return None

# --- New Migration Function ---
async def _migrate_tile_reference_metrics():
    """Migrates Tile documents from supported_reference_metrics to reference_metrics list of objects."""
    logger.info("Starting Tile reference metrics migration...")
    collection = engine.get_collection(Tile) # Get the PyMongo collection via ODMantic engine
    
    # Find documents that still have the old structure
    query = {"supported_reference_metrics": {"$exists": True}}
    # Use async cursor
    cursor = collection.find(query)
    documents_to_migrate = await cursor.to_list(length=None) # Load all matching docs

    if not documents_to_migrate:
        logger.info("No Tile documents found needing reference metrics migration.")
        return

    logger.info(f"Found {len(documents_to_migrate)} Tile documents to migrate.")
    
    bulk_operations = []
    processed_count = 0

    for doc in documents_to_migrate:
        doc_id = doc.get("_id")
        old_metrics = doc.get("supported_reference_metrics", [])
        target_value = doc.get("target_value") # Get potential old target value
        
        if not isinstance(old_metrics, list):
             logger.warning(f"Skipping Tile {doc_id}: 'supported_reference_metrics' is not a list.")
             continue

        new_reference_metrics = []
        for metric_str in old_metrics:
            # Call the helper function
            mapped = _map_metric_helper(metric_str, target_value) 
            if mapped:
                new_reference_metrics.append(mapped)
        
        if not new_reference_metrics and not old_metrics:
             logger.debug(f"Tile {doc_id} has empty 'supported_reference_metrics'. Only unsetting fields.")
        elif not new_reference_metrics and old_metrics:
             logger.warning(f"Tile {doc_id}: No metrics mapped from {old_metrics}. Only unsetting old fields.")

        # Prepare the update operation for this document
        update_op = UpdateOne(
            {"_id": doc_id},
            {
                "$set": {"reference_metrics": new_reference_metrics},
                "$unset": {
                    "supported_reference_metrics": "",
                    "target_value": ""
                }
            }
        )
        bulk_operations.append(update_op)
        processed_count += 1
        logger.debug(f"Prepared update for Tile {doc_id}")

    if bulk_operations:
        logger.info(f"Executing bulk update for {len(bulk_operations)} Tile documents...")
        try:
            result = await collection.bulk_write(bulk_operations, ordered=False)
            logger.info(f"Tile migration bulk write result: Matched={result.matched_count}, Modified={result.modified_count}")
            if result.write_errors:
                logger.error(f"Tile migration bulk write errors occurred: {result.write_errors}")
        except Exception as bulk_err:
             logger.error(f"An unexpected error occurred during Tile migration bulk write: {bulk_err}", exc_info=True)
             raise # Re-raise the exception so the migration framework logs it as failed
    else:
         logger.info("No Tile update operations prepared.")
    
    logger.info("Finished Tile reference metrics migration.")

# --- Auth0 User Migration Function ---
async def _add_auth0_id_column():
    """Add auth0_id column to the user table"""
    logger.info("Starting Auth0 user ID column migration...")
    
    from services.postgres_service import postgres_service
    
    if postgres_service._pool is None:
        await postgres_service.init_pool()
        
    try:
        # Check if the column exists
        query = """
        SELECT column_name 
        FROM information_schema.columns 
        WHERE table_name = 'user' AND column_name = 'auth0_id'
        """
        
        async with postgres_service._pool.acquire() as conn:
            # Check if column exists
            exists = await conn.fetchval(query)
            
            if not exists:
                # Add the column
                logger.info("Adding auth0_id column to user table")
                add_column_query = """
                ALTER TABLE public."user" ADD COLUMN IF NOT EXISTS auth0_id VARCHAR(255) UNIQUE;
                """
                await conn.execute(add_column_query)
                logger.info("Successfully added auth0_id column to user table")
            else:
                logger.info("auth0_id column already exists in user table")
    except Exception as e:
        logger.error(f"Error adding auth0_id column: {e}")
        raise

class MigrationService:
    """Service for managing database migrations"""
    
    def __init__(self):
        self.migrations = [
            {
                "version": "20240701_000000",
                "description": "Initial migration - cleanup",
                "up": self._tile_cleanup,
                "down": self._pass
            },
            {
                "version": "20240801_000000",
                "description": "Add Auth0 ID column to user table",
                "up": _add_auth0_id_column,
                "down": self._remove_auth0_id_column
            }
        ]
    
    async def _tile_cleanup(self):        
        await engine.client.get_database(engine.database.name).drop_collection("tile")

    async def _pass(self):
        pass
    
    async def _remove_auth0_id_column(self):
        """Remove auth0_id column from user table"""
        logger.info("Removing auth0_id column from user table")
        
        from services.postgres_service import postgres_service
        
        if postgres_service._pool is None:
            await postgres_service.init_pool()
            
        try:
            # Drop the column
            drop_column_query = """
            ALTER TABLE public."user" DROP COLUMN IF EXISTS auth0_id;
            """
            
            async with postgres_service._pool.acquire() as conn:
                await conn.execute(drop_column_query)
                
            logger.info("Successfully removed auth0_id column from user table")
        except Exception as e:
            logger.error(f"Error removing auth0_id column: {e}")
            raise
        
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
    MIGRATION_VERSION_REF_METRICS = "20240725_ref_metrics_v1" # Define version string

    try:
        # Check for existing migrations to avoid running them again
        migrations = await engine.find(MigrationRecord)
        applied_versions = {m.version for m in migrations}
        
        # --- Run individual migrations ---
        
        # Conversations indexes (Existing migration)
        if "conversation-indexes-1.0" not in applied_versions:
            logger.info("Running migration: conversation-indexes-1.0")
            success = await create_conversations_indexes()
            if not success:
                 # Already logged in the function, maybe raise an error?
                 logger.error("Migration 'conversation-indexes-1.0' failed.")
                 # Depending on requirements, you might want to stop here
                 # raise Exception("Migration 'conversation-indexes-1.0' failed.")
        
        # NEW: Tile Reference Metrics Migration
        if MIGRATION_VERSION_REF_METRICS not in applied_versions:
             logger.info(f"Running migration: {MIGRATION_VERSION_REF_METRICS}")
             try:
                 await _migrate_tile_reference_metrics()
                 # Record successful migration
                 await engine.save(MigrationRecord(
                     version=MIGRATION_VERSION_REF_METRICS,
                     description="Migrate Tile supported_reference_metrics to object list reference_metrics",
                     applied_at=datetime.now(UTC),
                     status="completed"
                 ))
                 logger.info(f"Successfully applied migration: {MIGRATION_VERSION_REF_METRICS}")
             except Exception as e:
                 logger.error(f"Migration {MIGRATION_VERSION_REF_METRICS} failed: {e}", exc_info=True)
                 # Record failed migration attempt
                 await engine.save(MigrationRecord(
                     version=MIGRATION_VERSION_REF_METRICS,
                     description=f"Failed: Migrate Tile supported_reference_metrics. Error: {str(e)}",
                     applied_at=datetime.now(UTC),
                     status="failed"
                 ))
                 # Re-raise or handle failure appropriately
                 raise
        
        # Add future migrations here using the same pattern
        
        logger.info("All migrations checked/completed.")
        return True
    except Exception as e:
        logger.error(f"Error running migrations: {e}", exc_info=True)
        return False 