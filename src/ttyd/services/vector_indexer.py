"""Vector Indexer Service - Index MDL into Qdrant"""
import logging
import json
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

from src.ttyd.models.mdl import MDL, ModelMDL, ColumnMDL
from src.config import config

logger = logging.getLogger(__name__)


class VectorIndexer:
    """Index MDL into Qdrant vector database"""

    def __init__(self, qdrant_client: QdrantClient, openai_client: AsyncOpenAI):
        self.qdrant = qdrant_client
        self.openai = openai_client
        self.collection_name = config.qdrant_collection

    async def index_mdl(self, mdl: MDL, organization: str):
        """Index complete MDL into vector database"""
        logger.info(f"Starting MDL indexing for organization: {organization}")

        # Ensure collection exists
        self._ensure_collection()

        # Delete existing data for organization
        self._clear_organization_data(organization)

        # Generate chunks
        chunks = []
        for model in mdl.models:
            model_chunks = self._chunk_model(model, mdl, organization, mdl.catalog, mdl.schema_)
            chunks.extend(model_chunks)

        logger.info(f"Generated {len(chunks)} chunks from {len(mdl.models)} models")

        # Embed and index in batches
        batch_size = 10
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i : i + batch_size]
            await self._index_batch(batch)

        logger.info(f"Successfully indexed {len(chunks)} chunks")

    def _ensure_collection(self):
        """Create Qdrant collection if it doesn't exist"""
        collections = self.qdrant.get_collections().collections
        collection_names = [c.name for c in collections]

        if self.collection_name not in collection_names:
            logger.info(f"Creating Qdrant collection: {self.collection_name}")
            self.qdrant.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(size=3072, distance=Distance.COSINE),
            )

    def _clear_organization_data(self, organization: str):
        """Delete existing vectors for organization"""
        try:
            self.qdrant.delete(
                collection_name=self.collection_name,
                points_selector=Filter(
                    must=[
                        FieldCondition(
                            key="organization", match=MatchValue(value=organization)
                        )
                    ]
                ),
            )
            logger.info(f"Cleared existing data for organization: {organization}")
        except Exception as e:
            logger.warning(f"Could not clear existing data: {e}")

    def _chunk_model(
        self, model: ModelMDL, mdl: MDL, organization: str, catalog: str, schema: str
    ) -> List[Dict[str, Any]]:
        """Chunk a model into indexable pieces"""
        chunks = []

        # Chunk 1: Table description
        table_content = self._build_table_description_content(model)
        chunks.append(
            {
                "content": table_content,
                "metadata": {
                    "type": "TABLE_DESCRIPTION",
                    "organization": organization,
                    "model_name": model.name,
                    "display_name": model.display_name or model.name,
                    "catalog": catalog,
                    "schema": schema,
                    "data_quality_score": model.data_quality_score or 0,
                    "owner": model.owner or "",
                    "tags": model.tags or [],
                    "urn": model.urn or "",
                },
            }
        )

        # Chunk 2+: Column chunks (50 columns per chunk)
        max_cols_per_chunk = config.ttyd_max_columns_per_table
        for i in range(0, len(model.columns), max_cols_per_chunk):
            column_batch = model.columns[i : i + max_cols_per_chunk]
            column_content = self._build_column_chunk_content(
                model, column_batch, mdl
            )

            chunks.append(
                {
                    "content": column_content,
                    "metadata": {
                        "type": "TABLE_COLUMNS",
                        "organization": organization,
                        "model_name": model.name,
                        "display_name": model.display_name or model.name,
                        "catalog": catalog,
                        "schema": schema,
                        "data_quality_score": model.data_quality_score or 0,
                        "owner": model.owner or "",
                        "tags": model.tags or [],
                        "urn": model.urn or "",
                        "column_start": i,
                        "column_end": min(i + max_cols_per_chunk, len(model.columns)),
                    },
                }
            )

        return chunks

    def _build_table_description_content(self, model: ModelMDL) -> str:
        """Build content for table description chunk (WrenAI-style structured dict)"""
        # Build rich structured dictionary for better embedding quality
        # WrenAI Key: Include ALL semantic information that helps matching

        # Column names with their types and descriptions (critical for semantic search)
        column_details = []
        for col in model.columns:
            col_str = f"{col.name} ({col.type})"
            if col.description:
                col_str += f": {col.description}"
            column_details.append(col_str)

        content_dict = {
            "name": model.name,
            "description": model.description or "",
            "columns": ", ".join([col.name for col in model.columns]),  # Just names for quick scanning
            "column_details": " | ".join(column_details),  # Rich details for semantic matching
            "owner": model.owner or "",
            "tags": model.tags or [],
        }

        # Add additional metadata that helps with semantic search
        if model.data_quality_score:
            content_dict["data_quality_score"] = model.data_quality_score

        if model.primary_key:
            content_dict["primary_key"] = model.primary_key

        # Add display name if different from name
        if model.display_name and model.display_name != model.name:
            content_dict["display_name"] = model.display_name

        # Return string representation of dict for embedding
        return str(content_dict)

    def _build_column_chunk_content(
        self, model: ModelMDL, columns: List[ColumnMDL], mdl: MDL
    ) -> str:
        """Build content for column chunk (structured JSON format)"""
        # Build structured column data
        structured_columns = []
        for col in columns:
            column_data = {
                "type": "COLUMN",
                "name": col.name,
                "data_type": col.type,
                "is_primary_key": col.is_primary_key,
                "comment": {
                    "alias": col.display_name or col.name,
                    "description": col.description or "",
                    "not_null": col.not_null
                }
            }
            structured_columns.append(column_data)

        # Store as structured JSON string
        content = json.dumps({
            "type": "TABLE_COLUMNS",
            "table_name": model.name,
            "columns": structured_columns
        }, indent=2)

        return content

    async def _index_batch(self, batch: List[Dict[str, Any]]):
        """Embed and index a batch of chunks"""
        texts = [chunk["content"] for chunk in batch]

        # Use Azure embedding deployment name if configured, otherwise use model name
        embedding_model = config.azure_openai_embedding_deployment_name or config.openai_embedding_model

        # Generate embeddings
        response = await self.openai.embeddings.create(
            model=embedding_model, input=texts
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
