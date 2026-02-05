"""
Data Loader for Answer Quality Evaluation.

This module loads parquet files into Trino's memory catalog and provides
schema metadata for the TTYD system.

Usage:
    from evals.answer_quality.data_loader import FoundationDataLoader
    
    loader = FoundationDataLoader()
    await loader.setup_trino(trino_connection)
    ddls = loader.get_ddls_for_qdrant()
"""
import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)

# Base directory for answer quality data
DATA_DIR = Path(__file__).parent / "data"
METADATA_FILE = Path(__file__).parent / "metadata.parquet"


@dataclass
class ColumnInfo:
    """Information about a table column."""
    name: str
    data_type: str  # Trino data type
    description: str = ""
    # Profiling stats
    min_value: Optional[str] = None
    max_value: Optional[str] = None
    mean_value: Optional[float] = None
    unique_count: Optional[int] = None
    null_count: Optional[int] = None
    sample_values: list[str] = field(default_factory=list)


@dataclass
class TableInfo:
    """Information about a data table."""
    sanitized_name: str  # e.g., "cargo_tonnages_per_process_d0tnr4"
    display_name: str    # e.g., "Cargo tonnages per process"
    description: str
    columns: list[ColumnInfo] = field(default_factory=list)
    row_count: int = 0
    parquet_path: Optional[Path] = None
    
    @property
    def table_name(self) -> str:
        """Clean table name for Trino (removes random suffix)."""
        # e.g., "cargo_tonnages_per_process_d0tnr4" -> "cargo_tonnages_per_process"
        parts = self.sanitized_name.rsplit('_', 1)
        if len(parts) == 2 and len(parts[1]) == 6 and parts[1].isalnum():
            return parts[0]
        return self.sanitized_name


class FoundationDataLoader:
    """
    Loads Foundation demo data into Trino for answer quality evaluation.
    
    This class:
    1. Reads parquet files from the data directory
    2. Loads metadata to understand column types and descriptions
    3. Creates tables in Trino's memory catalog
    4. Provides DDLs for schema retrieval (Qdrant population)
    """
    
    # Mapping from pandas/parquet types to Trino types
    DTYPE_MAP = {
        "int64": "BIGINT",
        "int32": "INTEGER",
        "float64": "DOUBLE",
        "float32": "REAL",
        "object": "VARCHAR",
        "string": "VARCHAR",
        "bool": "BOOLEAN",
        "boolean": "BOOLEAN",
        "datetime64[ns]": "TIMESTAMP",
        "datetime64[ns, UTC]": "TIMESTAMP WITH TIME ZONE",
        "date": "DATE",
        # From metadata fieldType
        "INTEGER": "INTEGER",
        "BIGINT": "BIGINT",
        "DOUBLE": "DOUBLE",
        "REAL": "REAL",
        "VARCHAR": "VARCHAR",
        "BOOLEAN": "BOOLEAN",
        "DATE": "DATE",
        "TIMESTAMP": "TIMESTAMP",
        "IntegerType": "INTEGER",
        "LongType": "BIGINT",
        "DoubleType": "DOUBLE",
        "FloatType": "REAL",
        "StringType": "VARCHAR",
        "BooleanType": "BOOLEAN",
        "DateType": "DATE",
        "TimestampType": "TIMESTAMP",
    }
    
    def __init__(
        self,
        data_dir: Path = DATA_DIR,
        metadata_file: Path = METADATA_FILE,
    ):
        self.data_dir = Path(data_dir)
        self.metadata_file = Path(metadata_file)
        self.tables: dict[str, TableInfo] = {}
        self._metadata_df: Optional[pd.DataFrame] = None
        
    def load_metadata(self) -> pd.DataFrame:
        """Load metadata from parquet file."""
        if self._metadata_df is None:
            if not self.metadata_file.exists():
                raise FileNotFoundError(f"Metadata file not found: {self.metadata_file}")
            self._metadata_df = pd.read_parquet(self.metadata_file)
            logger.info(f"Loaded metadata: {len(self._metadata_df)} entries")
        return self._metadata_df
    
    def discover_tables(self) -> dict[str, TableInfo]:
        """
        Discover available tables from parquet files and metadata.
        
        Returns:
            Dictionary mapping sanitized_name to TableInfo
        """
        if self.tables:
            return self.tables
            
        metadata_df = self.load_metadata()
        
        # Get metadata rows with profiling data
        metadata_with_profiling = metadata_df[metadata_df['data_profiling'].notna()]
        metadata_by_name = {
            row['sanitized_name']: row 
            for _, row in metadata_with_profiling.iterrows()
        }
        
        # Scan parquet files
        parquet_files = list(self.data_dir.glob("*.parquet"))
        logger.info(f"Found {len(parquet_files)} parquet files")
        
        for parquet_path in parquet_files:
            sanitized_name = parquet_path.stem
            
            # Skip empty files
            if parquet_path.stat().st_size == 0:
                logger.debug(f"Skipping empty file: {sanitized_name}")
                continue
            
            # Get metadata if available
            meta_row = metadata_by_name.get(sanitized_name)
            
            if meta_row is not None:
                # Use metadata for column info
                table_info = self._create_table_from_metadata(
                    sanitized_name, parquet_path, meta_row
                )
            else:
                # Infer schema from parquet file
                table_info = self._create_table_from_parquet(
                    sanitized_name, parquet_path, metadata_df
                )
            
            if table_info:
                self.tables[sanitized_name] = table_info
        
        logger.info(f"Discovered {len(self.tables)} tables")
        return self.tables
    
    def _create_table_from_metadata(
        self,
        sanitized_name: str,
        parquet_path: Path,
        meta_row: pd.Series,
    ) -> TableInfo:
        """Create TableInfo from metadata row."""
        # Parse profiling data
        profiling_data = json.loads(meta_row['data_profiling']) \
            if isinstance(meta_row['data_profiling'], str) \
            else meta_row['data_profiling']
        
        columns = []
        for col_name, col_profile in profiling_data.items():
            field_type = col_profile.get('fieldType', 'VARCHAR')
            trino_type = self.DTYPE_MAP.get(field_type, 'VARCHAR')
            
            columns.append(ColumnInfo(
                name=col_name,
                data_type=trino_type,
                min_value=str(col_profile.get('min', '')) if col_profile.get('min') else None,
                max_value=str(col_profile.get('max', '')) if col_profile.get('max') else None,
                mean_value=col_profile.get('mean'),
                unique_count=col_profile.get('uniqueCount'),
                null_count=col_profile.get('nullCount'),
                sample_values=col_profile.get('sampleValues', [])[:10],
            ))
        
        return TableInfo(
            sanitized_name=sanitized_name,
            display_name=meta_row.get('name', sanitized_name) or sanitized_name,
            description=meta_row.get('description', '') or '',
            columns=columns,
            row_count=int(meta_row.get('rows', 0) or 0),
            parquet_path=parquet_path,
        )
    
    def _create_table_from_parquet(
        self,
        sanitized_name: str,
        parquet_path: Path,
        metadata_df: pd.DataFrame,
    ) -> Optional[TableInfo]:
        """Create TableInfo by reading parquet schema."""
        try:
            import pyarrow.parquet as pq
            
            # Read schema from parquet metadata (no data loaded)
            parquet_file = pq.ParquetFile(parquet_path)
            schema = parquet_file.schema_arrow
            row_count = parquet_file.metadata.num_rows
            
            columns = []
            for field in schema:
                # Map pyarrow types to Trino types
                pa_type = str(field.type)
                if 'int' in pa_type:
                    trino_type = 'BIGINT' if '64' in pa_type else 'INTEGER'
                elif 'float' in pa_type or 'double' in pa_type:
                    trino_type = 'DOUBLE'
                elif 'bool' in pa_type:
                    trino_type = 'BOOLEAN'
                elif 'timestamp' in pa_type:
                    trino_type = 'TIMESTAMP'
                elif 'date' in pa_type:
                    trino_type = 'DATE'
                else:
                    trino_type = 'VARCHAR'
                
                columns.append(ColumnInfo(
                    name=field.name,
                    data_type=trino_type,
                ))
            
            # Try to get display name and description from metadata
            meta_rows = metadata_df[metadata_df['sanitized_name'] == sanitized_name]
            if not meta_rows.empty:
                meta_row = meta_rows.iloc[0]
                display_name = meta_row.get('name', sanitized_name) or sanitized_name
                description = meta_row.get('description', '') or ''
            else:
                display_name = sanitized_name
                description = ''
            
            return TableInfo(
                sanitized_name=sanitized_name,
                display_name=display_name,
                description=description,
                columns=columns,
                row_count=row_count,
                parquet_path=parquet_path,
            )
        except Exception as e:
            logger.warning(f"Could not read parquet {sanitized_name}: {e}")
            return None
    
    def setup_trino_sync(self, cursor) -> list[str]:
        """
        Set up Trino tables synchronously using a cursor.
        
        Args:
            cursor: Trino cursor from trino.dbapi.connect()
            
        Returns:
            List of created table names
        """
        tables = self.discover_tables()
        created = []
        
        for sanitized_name, table_info in tables.items():
            table_name = table_info.table_name
            
            try:
                # Drop existing table
                cursor.execute(f"DROP TABLE IF EXISTS memory.default.{table_name}")
                
                # Read parquet data
                df = pd.read_parquet(table_info.parquet_path)
                
                if df.empty:
                    logger.debug(f"Skipping empty table: {table_name}")
                    continue
                
                # Build CREATE TABLE AS SELECT statement
                sql = self._build_create_table_sql(table_name, table_info, df)
                cursor.execute(sql)
                created.append(table_name)
                logger.info(f"Created table: {table_name} ({len(df)} rows)")
                
            except Exception as e:
                logger.warning(f"Failed to create table {table_name}: {e}")
        
        logger.info(f"Created {len(created)} tables in Trino")
        return created
    
    def _build_create_table_sql(
        self,
        table_name: str,
        table_info: TableInfo,
        df: pd.DataFrame,
    ) -> str:
        """Build CREATE TABLE AS SELECT statement from DataFrame."""
        # Limit rows for memory catalog
        max_rows = 10000
        if len(df) > max_rows:
            logger.info(f"Sampling {table_name} from {len(df)} to {max_rows} rows")
            df = df.sample(n=max_rows, random_state=42)
        
        # Build column definitions and values
        columns = []
        values_template = []
        
        for col in df.columns:
            col_clean = col.replace('"', '').replace("'", "")
            columns.append(col_clean)
            values_template.append(f"{{val_{col_clean}}}")
        
        # Generate VALUES rows
        value_rows = []
        for _, row in df.iterrows():
            row_values = []
            for col in df.columns:
                val = row[col]
                row_values.append(self._format_value(val, df[col].dtype))
            value_rows.append(f"({', '.join(row_values)})")
        
        # Build the SQL
        columns_str = ", ".join(columns)
        values_str = ",\n                    ".join(value_rows)
        
        sql = f"""
            CREATE TABLE memory.default.{table_name} AS
            SELECT * FROM (
                VALUES
                    {values_str}
            ) AS t({columns_str})
        """
        return sql
    
    def _format_value(self, val, dtype) -> str:
        """Format a value for SQL."""
        if pd.isna(val):
            return "NULL"
        
        dtype_str = str(dtype)
        
        if dtype_str.startswith('int') or dtype_str.startswith('float'):
            return str(val)
        elif dtype_str == 'bool' or dtype_str == 'boolean':
            return 'TRUE' if val else 'FALSE'
        elif dtype_str.startswith('datetime'):
            return f"TIMESTAMP '{val}'"
        elif 'date' in dtype_str.lower():
            return f"DATE '{val}'"
        else:
            # String - escape single quotes
            escaped = str(val).replace("'", "''")
            return f"'{escaped}'"
    
    def get_ddls_for_qdrant(self) -> list[dict]:
        """
        Generate DDL information for Qdrant schema population.
        
        Returns:
            List of dictionaries with table/column info for embedding
        """
        tables = self.discover_tables()
        ddls = []
        
        for sanitized_name, table_info in tables.items():
            # Generate DDL-like text
            columns_ddl = []
            for col in table_info.columns:
                col_ddl = f"  {col.name} {col.data_type}"
                if col.description:
                    col_ddl += f" -- {col.description}"
                columns_ddl.append(col_ddl)
            
            ddl_text = f"""-- Table: {table_info.display_name}
-- Description: {table_info.description}
CREATE TABLE {table_info.table_name} (
{chr(10).join(columns_ddl)}
);"""
            
            ddls.append({
                "sanitized_name": sanitized_name,
                "table_name": table_info.table_name,
                "display_name": table_info.display_name,
                "description": table_info.description,
                "ddl": ddl_text,
                "columns": [
                    {
                        "name": col.name,
                        "type": col.data_type,
                        "sample_values": col.sample_values,
                    }
                    for col in table_info.columns
                ],
                "row_count": table_info.row_count,
            })
        
        return ddls
    
    def get_table_names(self) -> list[str]:
        """Get list of clean table names."""
        tables = self.discover_tables()
        return [t.table_name for t in tables.values()]
    
    def get_table_info(self, table_name: str) -> Optional[TableInfo]:
        """Get TableInfo by table name (clean or sanitized)."""
        tables = self.discover_tables()
        
        # Try direct match
        if table_name in tables:
            return tables[table_name]
        
        # Try matching by clean table name
        for info in tables.values():
            if info.table_name == table_name:
                return info
        
        return None


# Convenience function for quick setup
def load_foundation_data_to_trino(cursor) -> list[str]:
    """
    Load all Foundation demo data into Trino.
    
    Args:
        cursor: Trino cursor
        
    Returns:
        List of created table names
    """
    loader = FoundationDataLoader()
    return loader.setup_trino_sync(cursor)


def get_foundation_ddls() -> list[dict]:
    """
    Get DDL information for all Foundation tables.
    
    Returns:
        List of DDL dictionaries for Qdrant population
    """
    loader = FoundationDataLoader()
    return loader.get_ddls_for_qdrant()


if __name__ == "__main__":
    # Test the loader
    logging.basicConfig(level=logging.INFO)
    
    loader = FoundationDataLoader()
    tables = loader.discover_tables()
    
    print(f"\nDiscovered {len(tables)} tables:")
    for name, info in list(tables.items())[:5]:
        print(f"\n  {info.table_name}:")
        print(f"    Display: {info.display_name}")
        print(f"    Description: {info.description[:100]}..." if info.description else "    Description: N/A")
        print(f"    Columns: {len(info.columns)}")
        print(f"    Rows: {info.row_count}")
    
    ddls = loader.get_ddls_for_qdrant()
    print(f"\n\nGenerated {len(ddls)} DDLs")
    if ddls:
        print(f"\nSample DDL:\n{ddls[0]['ddl'][:500]}...")
