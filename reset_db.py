#!/usr/bin/env python3
"""
Database Reset Script for DAI Backend

This script will:
1. Drop all existing database tables
2. Recreate all tables with the current schema
3. Optionally seed with initial data

Usage:
    python reset_db.py [--force] [--seed]
    
Options:
    --force: Skip confirmation prompts
    --seed: Add initial seed data after reset
"""

import argparse
import asyncio
import logging
import sys
from contextlib import asynccontextmanager
from typing import Optional

import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
from sqlalchemy import text
from sqlmodel import SQLModel

from src.config import config
from src.db.database import engine, async_engine
from src.models import *  # Import all models to register them with SQLModel

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


def get_database_connection():
    """Create a direct PostgreSQL connection for dropping/recreating database"""
    try:
        # Connect to postgres database (not the target database) to drop/recreate
        conn = psycopg2.connect(
            host=config.postgres_host,
            port=config.postgres_port,
            user=config.postgres_user,
            password=config.postgres_password,
            database='postgres'  # Connect to default postgres database
        )
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        return conn
    except Exception as e:
        logger.error(f"Failed to connect to PostgreSQL: {e}")
        sys.exit(1)


def drop_database(conn, database_name: str):
    """Drop the target database if it exists"""
    try:
        cursor = conn.cursor()
        
        # Terminate all connections to the target database
        cursor.execute(f"""
            SELECT pg_terminate_backend(pid)
            FROM pg_stat_activity
            WHERE datname = '{database_name}'
            AND pid <> pg_backend_pid()
        """)
        
        # Drop the database
        cursor.execute(f'DROP DATABASE IF EXISTS "{database_name}"')
        logger.info(f"Database '{database_name}' dropped successfully")
        
        cursor.close()
    except Exception as e:
        logger.error(f"Failed to drop database: {e}")
        raise


def create_database(conn, database_name: str):
    """Create a new database"""
    try:
        cursor = conn.cursor()
        cursor.execute(f'CREATE DATABASE "{database_name}"')
        logger.info(f"Database '{database_name}' created successfully")
        cursor.close()
    except Exception as e:
        logger.error(f"Failed to create database: {e}")
        raise


def reset_database_schema():
    """Reset the database schema by dropping and recreating all tables"""
    try:
        # Drop all tables
        with engine.begin() as conn:
            # Get all table names
            result = conn.execute(text("""
                SELECT tablename FROM pg_tables 
                WHERE schemaname = 'public' 
                AND tablename NOT LIKE 'pg_%'
                AND tablename NOT LIKE 'sql_%'
            """))
            tables = [row[0] for row in result]
            
            if tables:
                logger.info(f"Dropping {len(tables)} existing tables: {', '.join(tables)}")
                # Drop all tables with CASCADE to handle dependencies
                for table in tables:
                    conn.execute(text(f'DROP TABLE IF EXISTS "{table}" CASCADE'))
                logger.info("All existing tables dropped")
            else:
                logger.info("No existing tables found")
        
        # Create all tables
        logger.info("Creating new tables...")
        SQLModel.metadata.create_all(engine)
        logger.info("All tables created successfully")
        
    except Exception as e:
        logger.error(f"Failed to reset database schema: {e}")
        raise


async def reset_database_schema_async():
    """Reset the database schema asynchronously"""
    try:
        async with async_engine.begin() as conn:
            # Get all table names
            result = await conn.execute(text("""
                SELECT tablename FROM pg_tables 
                WHERE schemaname = 'public' 
                AND tablename NOT LIKE 'pg_%'
                AND tablename NOT LIKE 'sql_%'
            """))
            tables = [row[0] for row in result]
            
            if tables:
                logger.info(f"Dropping {len(tables)} existing tables: {', '.join(tables)}")
                # Drop all tables with CASCADE to handle dependencies
                for table in tables:
                    await conn.execute(text(f'DROP TABLE IF EXISTS "{table}" CASCADE'))
                logger.info("All existing tables dropped")
            else:
                logger.info("No existing tables found")
        
        # Create all tables
        logger.info("Creating new tables...")
        await SQLModel.metadata.create_all(async_engine)
        logger.info("All tables created successfully")
        
    except Exception as e:
        logger.error(f"Failed to reset database schema: {e}")
        raise


def seed_initial_data():
    """Add initial seed data to the database"""
    try:
        logger.info("Adding initial seed data...")
        
        # Add your seed data here
        # Example:
        # with get_session_context() as session:
        #     # Create initial users, organizations, etc.
        #     pass
        
        logger.info("Initial seed data added successfully")
        
    except Exception as e:
        logger.error(f"Failed to add seed data: {e}")
        raise


async def main():
    """Main function to reset the database"""
    parser = argparse.ArgumentParser(description='Reset the DAI Backend database')
    parser.add_argument('--force', action='store_true', help='Skip confirmation prompts')
    parser.add_argument('--seed', action='store_true', help='Add initial seed data after reset')
    parser.add_argument('--full-reset', action='store_true', help='Drop and recreate the entire database (more thorough)')
    
    args = parser.parse_args()
    
    # Display current configuration
    logger.info("Database Reset Configuration:")
    logger.info(f"  Host: {config.postgres_host}")
    logger.info(f"  Port: {config.postgres_port}")
    logger.info(f"  Database: {config.postgres_database}")
    logger.info(f"  User: {config.postgres_user}")
    
    if not args.force:
        if args.full_reset:
            response = input(f"\n⚠️  WARNING: This will completely DROP the database '{config.postgres_database}' and recreate it.\n"
                           f"All data will be permanently lost!\n\n"
                           f"Type 'YES' to confirm: ")
            if response != 'YES':
                logger.info("Database reset cancelled by user")
                return
        else:
            response = input(f"\n⚠️  This will reset all tables in database '{config.postgres_database}'.\n"
                           f"All data will be permanently lost!\n\n"
                           f"Type 'YES' to confirm: ")
            if response != 'YES':
                logger.info("Database reset cancelled by user")
                return
    
    try:
        if args.full_reset:
            # Full database reset (drop and recreate database)
            logger.info("Performing full database reset...")
            
            # Connect to postgres database to manage the target database
            conn = get_database_connection()
            
            try:
                # Drop the target database
                drop_database(conn, config.postgres_database)
                
                # Create a new database
                create_database(conn, config.postgres_database)
                
            finally:
                conn.close()
            
            # Now connect to the new database and create tables
            reset_database_schema()
            
        else:
            # Schema-only reset (drop and recreate tables)
            logger.info("Performing schema reset...")
            await reset_database_schema_async()
        
        # Add seed data if requested
        if args.seed:
            seed_initial_data()
        
        logger.info("✅ Database reset completed successfully!")
        
    except Exception as e:
        logger.error(f"❌ Database reset failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
