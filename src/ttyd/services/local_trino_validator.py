"""Local Trino Validator - Validates SQL against schema without executing queries"""
import logging
from typing import Tuple, Optional
import trino

from src.ttyd.models.mdl import ModelMDL

logger = logging.getLogger(__name__)


class LocalTrinoValidator:
    """
    Validates SQL queries against a local Trino instance with mirrored schema.

    This allows us to catch column/table errors before sending to Foundation,
    providing detailed error messages for SQL correction.
    """

    def __init__(
        self,
        trino_host: str = "localhost",
        trino_port: int = 8080,
        trino_user: str = "admin",
        trino_catalog: str = "memory",
        trino_schema: str = "foundation",
    ):
        """
        Initialize local Trino validator

        Args:
            trino_host: Trino coordinator host
            trino_port: Trino coordinator port
            trino_user: Trino user for authentication
            trino_catalog: Catalog to use (default: memory for in-memory validation)
            trino_schema: Schema name to mirror (default: foundation)
        """
        self.host = trino_host
        self.port = trino_port
        self.user = trino_user
        self.catalog = trino_catalog
        self.schema = trino_schema
        self.schema_initialized = False

    def _get_connection(self):
        """Get Trino connection"""
        return trino.dbapi.connect(
            host=self.host,
            port=self.port,
            user=self.user,
            catalog=self.catalog,
            schema=self.schema,
        )

    def initialize_schema(self, mdl_models: list[ModelMDL]) -> bool:
        """
        Create schema mirroring the MDL in local Trino

        This creates empty tables with the same structure as Foundation tables,
        allowing us to validate SQL without accessing real data.

        Args:
            mdl_models: List of MDL models to create tables for

        Returns:
            True if schema initialization succeeded
        """
        try:
            logger.info(f"Initializing local Trino schema with {len(mdl_models)} tables")

            conn = self._get_connection()
            cursor = conn.cursor()

            # Create schema if it doesn't exist
            try:
                cursor.execute(f"CREATE SCHEMA IF NOT EXISTS {self.catalog}.{self.schema}")
                logger.info(f"Created schema {self.catalog}.{self.schema}")
            except Exception as e:
                logger.warning(f"Schema creation warning: {e}")

            # Create table for each model
            created_count = 0
            for model in mdl_models:
                try:
                    # Build CREATE TABLE statement
                    table_name = f"{self.catalog}.{self.schema}.{model.name}"

                    # Drop table if exists
                    try:
                        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
                    except Exception:
                        pass

                    # Build column definitions
                    column_defs = []
                    for col in model.columns:
                        # Map MDL types to Trino types
                        trino_type = self._map_type_to_trino(col.type)
                        column_defs.append(f"{col.name} {trino_type}")

                    columns_sql = ", ".join(column_defs)
                    create_sql = f"CREATE TABLE {table_name} ({columns_sql})"

                    cursor.execute(create_sql)
                    created_count += 1
                    logger.debug(f"Created table {table_name}")

                except Exception as e:
                    logger.warning(f"Failed to create table {model.name}: {e}")

            cursor.close()
            conn.close()

            self.schema_initialized = True
            logger.info(f"Successfully initialized {created_count}/{len(mdl_models)} tables")
            return True

        except Exception as e:
            logger.error(f"Failed to initialize local Trino schema: {e}", exc_info=True)
            return False

    def _map_type_to_trino(self, mdl_type: str) -> str:
        """
        Map MDL/Foundation type to Trino type

        Args:
            mdl_type: Type from MDL (e.g., 'VARCHAR', 'INTEGER', 'TIMESTAMPTZ')

        Returns:
            Trino type string
        """
        type_lower = mdl_type.lower()

        # Common type mappings
        # Note: Foundation MDL uses uppercase types, so we handle both cases
        type_map = {
            "string": "VARCHAR",
            "text": "VARCHAR",
            "varchar": "VARCHAR",
            "integer": "INTEGER",
            "int": "INTEGER",
            "bigint": "BIGINT",
            "long": "BIGINT",
            "double": "DOUBLE",
            "float": "DOUBLE",
            "decimal": "DECIMAL",
            "boolean": "BOOLEAN",
            "bool": "BOOLEAN",
            "date": "DATE",
            "timestamp": "TIMESTAMP",
            "timestamptz": "TIMESTAMP",  # Map TIMESTAMPTZ to TIMESTAMP for local validation
            "timestamp with time zone": "TIMESTAMP",
            "datetime": "TIMESTAMP",
            "array": "ARRAY(VARCHAR)",
            "map": "MAP(VARCHAR, VARCHAR)",
            "struct": "ROW",
        }

        return type_map.get(type_lower, "VARCHAR")  # Default to VARCHAR

    def validate_sql(self, sql: str) -> Tuple[bool, Optional[str]]:
        """
        Validate SQL query using EXPLAIN

        This runs EXPLAIN on the SQL to validate it without executing,
        catching syntax errors, missing columns, type mismatches, etc.

        Args:
            sql: SQL query to validate

        Returns:
            Tuple of (is_valid, error_message)
        """
        if not self.schema_initialized:
            logger.warning("Local Trino schema not initialized, skipping local validation")
            return True, None

        try:
            conn = self._get_connection()
            cursor = conn.cursor()

            # Use EXPLAIN to validate SQL without execution
            # Replace iceberg.foundation with our local catalog.schema
            local_sql = sql.replace("iceberg.foundation", f"{self.catalog}.{self.schema}")
            explain_sql = f"EXPLAIN {local_sql}"

            logger.debug(f"Validating SQL with EXPLAIN: {explain_sql[:200]}...")
            cursor.execute(explain_sql)

            # If EXPLAIN succeeds, SQL is valid
            cursor.fetchall()  # Consume results
            cursor.close()
            conn.close()

            logger.info("Local SQL validation succeeded")
            return True, None

        except Exception as e:
            error_msg = str(e)
            logger.warning(f"Local SQL validation failed: {error_msg}")

            # Extract meaningful error message
            # Trino errors are usually in the format: "TrinoUserError: line X:Y: message"
            if ":" in error_msg:
                # Try to extract just the meaningful part
                parts = error_msg.split(":", 2)
                if len(parts) >= 3:
                    error_msg = parts[2].strip()
                elif len(parts) >= 2:
                    error_msg = parts[1].strip()

            return False, error_msg

        finally:
            try:
                cursor.close()
                conn.close()
            except:
                pass

    def cleanup_schema(self):
        """Drop all tables in the local schema (only if we know it's initialized)"""
        if not self.schema_initialized:
            return

        self._drop_schema()

    def _drop_schema(self):
        """Actually drop the schema in Trino"""
        try:
            conn = self._get_connection()
            cursor = conn.cursor()

            # Drop schema cascade
            cursor.execute(f"DROP SCHEMA IF EXISTS {self.catalog}.{self.schema} CASCADE")

            cursor.close()
            conn.close()

            self.schema_initialized = False
            logger.info(f"Dropped local Trino schema {self.catalog}.{self.schema}")

        except Exception as e:
            logger.error(f"Failed to drop local Trino schema: {e}")

    def reset(self):
        """Reset the validator state - always drops schema unconditionally.

        This is important because after app restart, schema_initialized is False
        but Trino may still have stale tables from before the restart.
        """
        # Always drop schema, regardless of schema_initialized flag
        self._drop_schema()
        self.schema_initialized = False
        logger.info("Local Trino validator reset")
