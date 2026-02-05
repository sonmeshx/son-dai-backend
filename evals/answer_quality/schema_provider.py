"""
Schema Provider for Answer Quality Evaluation.

This module provides schema metadata for Qdrant population,
enabling the TTYD system to retrieve relevant table schemas
based on user questions.

Usage:
    from evals.answer_quality.schema_provider import FoundationSchemaProvider
    
    provider = FoundationSchemaProvider()
    
    # Get embeddings for Qdrant
    embeddings = provider.get_column_embeddings()
    
    # Get DDL text for a table
    ddl = provider.get_table_ddl("cargo_tonnages_per_process")
"""
import json
import logging
from typing import Optional
from dataclasses import dataclass, field

from .data_loader import FoundationDataLoader, TableInfo, ColumnInfo

logger = logging.getLogger(__name__)


@dataclass
class ColumnEmbeddingData:
    """Data for a column embedding in Qdrant."""
    table_name: str
    column_name: str
    data_type: str
    # Embedding text (concatenation of relevant info)
    embedding_text: str
    # Metadata for filtering/retrieval
    metadata: dict = field(default_factory=dict)


@dataclass
class TableEmbeddingData:
    """Data for a table embedding in Qdrant."""
    table_name: str
    display_name: str
    description: str
    # Embedding text (DDL + description)
    embedding_text: str
    # Full DDL
    ddl: str
    # Column names for filtering
    column_names: list[str] = field(default_factory=list)
    # Metadata
    metadata: dict = field(default_factory=dict)


class FoundationSchemaProvider:
    """
    Provides schema metadata from Foundation demo data for Qdrant population.
    
    This class:
    1. Loads table/column metadata from the data loader
    2. Generates embedding-ready text for tables and columns
    3. Provides DDLs and descriptions for schema retrieval
    """
    
    def __init__(self, data_loader: Optional[FoundationDataLoader] = None):
        """
        Args:
            data_loader: Optional pre-configured data loader
        """
        self.data_loader = data_loader or FoundationDataLoader()
        self._tables: Optional[dict[str, TableInfo]] = None
    
    @property
    def tables(self) -> dict[str, TableInfo]:
        """Get discovered tables (lazy loaded)."""
        if self._tables is None:
            self._tables = self.data_loader.discover_tables()
        return self._tables
    
    def get_table_embeddings(self) -> list[TableEmbeddingData]:
        """
        Generate embedding data for all tables.
        
        Returns:
            List of TableEmbeddingData for Qdrant population
        """
        embeddings = []
        
        for sanitized_name, table_info in self.tables.items():
            # Build embedding text
            column_list = ", ".join(col.name for col in table_info.columns)
            embedding_text = f"""Table: {table_info.display_name}
Description: {table_info.description}
Columns: {column_list}"""
            
            # Generate DDL
            ddl = self._generate_ddl(table_info)
            
            embeddings.append(TableEmbeddingData(
                table_name=table_info.table_name,
                display_name=table_info.display_name,
                description=table_info.description,
                embedding_text=embedding_text,
                ddl=ddl,
                column_names=[col.name for col in table_info.columns],
                metadata={
                    "sanitized_name": sanitized_name,
                    "row_count": table_info.row_count,
                    "column_count": len(table_info.columns),
                }
            ))
        
        return embeddings
    
    def get_column_embeddings(self) -> list[ColumnEmbeddingData]:
        """
        Generate embedding data for all columns.
        
        Returns:
            List of ColumnEmbeddingData for Qdrant population
        """
        embeddings = []
        
        for sanitized_name, table_info in self.tables.items():
            for col in table_info.columns:
                # Build embedding text
                sample_str = ""
                if col.sample_values:
                    sample_str = f" (examples: {', '.join(str(v) for v in col.sample_values[:5])})"
                
                embedding_text = f"""Column: {col.name}
Table: {table_info.display_name}
Type: {col.data_type}
Description: {table_info.description}{sample_str}"""
                
                embeddings.append(ColumnEmbeddingData(
                    table_name=table_info.table_name,
                    column_name=col.name,
                    data_type=col.data_type,
                    embedding_text=embedding_text,
                    metadata={
                        "sanitized_name": sanitized_name,
                        "table_display_name": table_info.display_name,
                        "min_value": col.min_value,
                        "max_value": col.max_value,
                        "unique_count": col.unique_count,
                        "sample_values": col.sample_values[:5] if col.sample_values else [],
                    }
                ))
        
        return embeddings
    
    def get_table_ddl(self, table_name: str) -> Optional[str]:
        """
        Get DDL for a specific table.
        
        Args:
            table_name: Clean or sanitized table name
            
        Returns:
            DDL string or None if table not found
        """
        table_info = self.data_loader.get_table_info(table_name)
        if table_info:
            return self._generate_ddl(table_info)
        return None
    
    def get_table_description(self, table_name: str) -> Optional[str]:
        """
        Get description for a specific table.
        
        Args:
            table_name: Clean or sanitized table name
            
        Returns:
            Description string or None if table not found
        """
        table_info = self.data_loader.get_table_info(table_name)
        if table_info:
            return table_info.description
        return None
    
    def _generate_ddl(self, table_info: TableInfo) -> str:
        """Generate DDL for a table."""
        columns_ddl = []
        for col in table_info.columns:
            col_ddl = f"  {col.name} {col.data_type}"
            columns_ddl.append(col_ddl)
        
        return f"""-- Table: {table_info.display_name}
-- Description: {table_info.description}
CREATE TABLE {table_info.table_name} (
{chr(10).join(columns_ddl)}
);"""
    
    def get_qdrant_points(self, model_name: str = "foundation") -> list[dict]:
        """
        Generate Qdrant-ready points for column embeddings.
        
        This format matches the expected structure for the TTYD schema retriever.
        
        Args:
            model_name: Model identifier for filtering
            
        Returns:
            List of point dictionaries with id, payload structure
        """
        points = []
        point_id = 1
        
        for sanitized_name, table_info in self.tables.items():
            for col in table_info.columns:
                # Build payload matching schema_retriever expectations
                payload = {
                    "model_name": model_name,
                    "table_name": table_info.table_name,
                    "column_name": col.name,
                    "data_type": col.data_type,
                    "description": table_info.description,
                    "ddl": self._generate_column_ddl(table_info, col),
                    # Additional metadata
                    "table_display_name": table_info.display_name,
                    "sample_values": col.sample_values[:5] if col.sample_values else [],
                }
                
                points.append({
                    "id": point_id,
                    "payload": payload,
                    # Note: vector will be added by the embedding model
                })
                point_id += 1
        
        logger.info(f"Generated {len(points)} Qdrant points for {len(self.tables)} tables")
        return points
    
    def _generate_column_ddl(self, table_info: TableInfo, col: ColumnInfo) -> str:
        """Generate DDL snippet for a single column."""
        return f"""-- Table: {table_info.display_name} ({table_info.table_name})
-- {table_info.description}
{col.name} {col.data_type}"""
    
    def to_json(self, output_file: str = None) -> str:
        """
        Export schema metadata as JSON.
        
        Args:
            output_file: Optional file path to write JSON
            
        Returns:
            JSON string
        """
        data = {
            "tables": [],
            "columns": [],
        }
        
        for table_emb in self.get_table_embeddings():
            data["tables"].append({
                "table_name": table_emb.table_name,
                "display_name": table_emb.display_name,
                "description": table_emb.description,
                "ddl": table_emb.ddl,
                "column_names": table_emb.column_names,
                "metadata": table_emb.metadata,
            })
        
        for col_emb in self.get_column_embeddings():
            data["columns"].append({
                "table_name": col_emb.table_name,
                "column_name": col_emb.column_name,
                "data_type": col_emb.data_type,
                "embedding_text": col_emb.embedding_text,
                "metadata": col_emb.metadata,
            })
        
        json_str = json.dumps(data, indent=2)
        
        if output_file:
            with open(output_file, 'w') as f:
                f.write(json_str)
            logger.info(f"Exported schema metadata to {output_file}")
        
        return json_str


# Convenience functions
def get_foundation_schema_points(model_name: str = "foundation") -> list[dict]:
    """
    Get Qdrant-ready points for Foundation schema.
    
    Args:
        model_name: Model identifier for filtering
        
    Returns:
        List of point dictionaries
    """
    provider = FoundationSchemaProvider()
    return provider.get_qdrant_points(model_name)


def get_foundation_table_ddls() -> dict[str, str]:
    """
    Get all table DDLs as a dictionary.
    
    Returns:
        Dict mapping table_name to DDL string
    """
    provider = FoundationSchemaProvider()
    return {
        table_info.table_name: provider._generate_ddl(table_info)
        for table_info in provider.tables.values()
    }


if __name__ == "__main__":
    # Test the provider
    logging.basicConfig(level=logging.INFO)
    
    provider = FoundationSchemaProvider()
    
    # Test table embeddings
    table_embs = provider.get_table_embeddings()
    print(f"Table embeddings: {len(table_embs)}")
    if table_embs:
        sample = table_embs[0]
        print(f"\nSample table embedding:")
        print(f"  Table: {sample.table_name}")
        print(f"  Display: {sample.display_name}")
        print(f"  Columns: {sample.column_names[:5]}...")
        print(f"  DDL preview:\n{sample.ddl[:300]}...")
    
    # Test column embeddings
    col_embs = provider.get_column_embeddings()
    print(f"\nColumn embeddings: {len(col_embs)}")
    
    # Test Qdrant points
    points = provider.get_qdrant_points()
    print(f"\nQdrant points: {len(points)}")
    if points:
        print(f"  Sample payload keys: {list(points[0]['payload'].keys())}")
