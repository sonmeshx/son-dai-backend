"""
Populate Qdrant with Foundation Schema for Answer Quality Evaluation.

This script indexes the Foundation demo schema into Qdrant,
enabling the TTYD schema retriever to find relevant tables.

Usage:
    # Requires OPENAI_API_KEY or MX_OPENAI_API_KEY env var
    python -m evals.answer_quality.populate_qdrant
    
    # With custom organization
    python -m evals.answer_quality.populate_qdrant --organization my-org
"""
import argparse
import asyncio
import logging
import os
from typing import List, Dict, Any
from uuid import uuid4

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    PointStruct,
    Filter,
    FieldCondition,
    MatchValue,
)
from openai import AsyncOpenAI

from .data_loader import FoundationDataLoader

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Default configuration
DEFAULT_COLLECTION = "table_schemas"
DEFAULT_ORGANIZATION = "foundation-eval"
DEFAULT_QDRANT_URL = "http://localhost:6333"
EMBEDDING_MODEL = "text-embedding-3-large"
EMBEDDING_SIZE = 3072  # OpenAI text-embedding-3-large


class FoundationQdrantIndexer:
    """Index Foundation schema into Qdrant for evaluation."""
    
    def __init__(
        self,
        qdrant_client: QdrantClient,
        openai_client: AsyncOpenAI,
        collection_name: str = DEFAULT_COLLECTION,
        organization: str = DEFAULT_ORGANIZATION,
    ):
        self.qdrant = qdrant_client
        self.openai = openai_client
        self.collection_name = collection_name
        self.organization = organization
        self.data_loader = FoundationDataLoader()
    
    def ensure_collection(self):
        """Create Qdrant collection if it doesn't exist."""
        collections = self.qdrant.get_collections().collections
        collection_names = [c.name for c in collections]
        
        if self.collection_name not in collection_names:
            logger.info(f"Creating Qdrant collection: {self.collection_name}")
            self.qdrant.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(size=EMBEDDING_SIZE, distance=Distance.COSINE),
            )
        else:
            logger.info(f"Collection {self.collection_name} already exists")
    
    def clear_organization_data(self):
        """Delete existing vectors for organization."""
        try:
            self.qdrant.delete(
                collection_name=self.collection_name,
                points_selector=Filter(
                    must=[
                        FieldCondition(
                            key="organization", match=MatchValue(value=self.organization)
                        )
                    ]
                ),
            )
            logger.info(f"Cleared existing data for organization: {self.organization}")
        except Exception as e:
            logger.warning(f"Could not clear existing data: {e}")
    
    async def index_foundation_schema(self) -> int:
        """
        Index all Foundation tables and columns into Qdrant.
        
        Returns:
            Number of chunks indexed
        """
        self.ensure_collection()
        self.clear_organization_data()
        
        # Discover tables
        tables = self.data_loader.discover_tables()
        logger.info(f"Found {len(tables)} tables to index")
        
        # Generate chunks
        chunks = []
        for sanitized_name, table_info in tables.items():
            table_chunks = self._create_table_chunks(sanitized_name, table_info)
            chunks.extend(table_chunks)
        
        logger.info(f"Generated {len(chunks)} chunks")
        
        # Index in batches
        batch_size = 10
        indexed = 0
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i:i + batch_size]
            await self._index_batch(batch)
            indexed += len(batch)
            if indexed % 50 == 0:
                logger.info(f"Indexed {indexed}/{len(chunks)} chunks...")
        
        logger.info(f"Successfully indexed {indexed} chunks")
        return indexed
    
    def _create_table_chunks(
        self,
        sanitized_name: str,
        table_info,
    ) -> List[Dict[str, Any]]:
        """Create chunks for a table (table description + column groups)."""
        chunks = []
        
        # Chunk 1: Table description
        table_content = self._build_table_description(table_info)
        chunks.append({
            "content": table_content,
            "metadata": {
                "type": "TABLE_DESCRIPTION",
                "organization": self.organization,
                "model_name": table_info.table_name,
                "display_name": table_info.display_name,
                "catalog": "memory",
                "schema": "default",
                "sanitized_name": sanitized_name,
            }
        })
        
        # Chunk 2+: Column groups (5 columns per chunk)
        columns = table_info.columns
        for i in range(0, len(columns), 5):
            col_group = columns[i:i + 5]
            col_content = self._build_column_chunk(table_info, col_group)
            chunks.append({
                "content": col_content,
                "metadata": {
                    "type": "COLUMN_GROUP",
                    "organization": self.organization,
                    "model_name": table_info.table_name,
                    "display_name": table_info.display_name,
                    "catalog": "memory",
                    "schema": "default",
                    "column_names": [c.name for c in col_group],
                    "sanitized_name": sanitized_name,
                }
            })
        
        return chunks
    
    def _build_table_description(self, table_info) -> str:
        """Build table description content for embedding."""
        column_names = ", ".join(col.name for col in table_info.columns)
        
        return f"""Table: {table_info.display_name}
Technical Name: {table_info.table_name}
Description: {table_info.description}
Columns: {column_names}
Row Count: {table_info.row_count}"""
    
    def _build_column_chunk(self, table_info, columns) -> str:
        """Build column group content for embedding."""
        parts = [
            f"Table: {table_info.display_name} ({table_info.table_name})",
            f"Description: {table_info.description}",
            "",
            "Columns:",
        ]
        
        for col in columns:
            col_desc = f"  - {col.name} ({col.data_type})"
            if col.sample_values:
                samples = ", ".join(str(v) for v in col.sample_values[:3])
                col_desc += f" [examples: {samples}]"
            parts.append(col_desc)
        
        return "\n".join(parts)
    
    async def _index_batch(self, batch: List[Dict[str, Any]]):
        """Embed and index a batch of chunks."""
        texts = [chunk["content"] for chunk in batch]
        
        # Generate embeddings
        response = await self.openai.embeddings.create(
            model=EMBEDDING_MODEL,
            input=texts,
        )
        
        # Build Qdrant points
        points = []
        for i, chunk in enumerate(batch):
            embedding = response.data[i].embedding
            point = PointStruct(
                id=str(uuid4()),
                vector=embedding,
                payload={"content": chunk["content"], **chunk["metadata"]},
            )
            points.append(point)
        
        # Upload to Qdrant
        self.qdrant.upsert(collection_name=self.collection_name, points=points)


async def populate_qdrant(
    organization: str = DEFAULT_ORGANIZATION,
    qdrant_url: str = DEFAULT_QDRANT_URL,
    collection_name: str = DEFAULT_COLLECTION,
) -> int:
    """
    Populate Qdrant with Foundation schema.
    
    Args:
        organization: Organization identifier for filtering
        qdrant_url: Qdrant server URL
        collection_name: Qdrant collection name
        
    Returns:
        Number of chunks indexed
    """
    # Get OpenAI API key
    api_key = os.getenv("MX_OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError(
            "OpenAI API key required. Set MX_OPENAI_API_KEY or OPENAI_API_KEY env var."
        )
    
    # Create clients
    qdrant_client = QdrantClient(url=qdrant_url)
    openai_client = AsyncOpenAI(api_key=api_key)
    
    # Index schema
    indexer = FoundationQdrantIndexer(
        qdrant_client=qdrant_client,
        openai_client=openai_client,
        collection_name=collection_name,
        organization=organization,
    )
    
    return await indexer.index_foundation_schema()


async def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Populate Qdrant with Foundation schema for answer quality evaluation"
    )
    parser.add_argument(
        "--organization",
        default=DEFAULT_ORGANIZATION,
        help=f"Organization identifier (default: {DEFAULT_ORGANIZATION})"
    )
    parser.add_argument(
        "--qdrant-url",
        default=DEFAULT_QDRANT_URL,
        help=f"Qdrant server URL (default: {DEFAULT_QDRANT_URL})"
    )
    parser.add_argument(
        "--collection",
        default=DEFAULT_COLLECTION,
        help=f"Qdrant collection name (default: {DEFAULT_COLLECTION})"
    )
    args = parser.parse_args()
    
    try:
        count = await populate_qdrant(
            organization=args.organization,
            qdrant_url=args.qdrant_url,
            collection_name=args.collection,
        )
        print(f"\n✓ Successfully indexed {count} schema chunks into Qdrant")
        print(f"  Organization: {args.organization}")
        print(f"  Collection: {args.collection}")
    except Exception as e:
        print(f"\n✗ Failed to populate Qdrant: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(main())
