"""Schema Retriever Service - Retrieve relevant schema using vector search"""
import logging
import json
from typing import List, Dict, Any, Optional

from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchValue, MatchAny
from openai import AsyncOpenAI

from src.config import config
from src.ttyd.models.mdl import ModelMDL, ColumnMDL

logger = logging.getLogger(__name__)


class SchemaRetriever:
    """Retrieve relevant schema context for a question"""

    def __init__(self, qdrant_client: QdrantClient, openai_client: AsyncOpenAI):
        self.qdrant = qdrant_client
        self.openai = openai_client
        self.collection_name = config.qdrant_collection

    async def retrieve_relevant_schema(
        self,
        question: str,
        organization: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        max_tables: int = None,
    ) -> Dict[str, Any]:
        """
        Retrieve relevant tables and columns for a question

        Returns:
        {
            "tables": ["orders", "customers"],
            "ddls": ["CREATE TABLE orders ...", ...],
            "relationships": ["orders.customer_id = customers.id"],
            "metadata": {"quality_scores": {...}, "owners": {...}}
        }
        """
        max_tables = max_tables or config.ttyd_max_tables

        # Build query context
        query_text = self._build_query_context(question, conversation_history)

        # Embed query
        query_vector = await self._embed_query(query_text)

        # Search for relevant tables
        table_results = self._search_tables(query_vector, organization, max_tables)

        # Get column chunks for selected tables
        table_names = [r.payload["model_name"] for r in table_results]
        column_chunks = self._get_column_chunks(table_names, organization)

        # Build DDL statements
        ddls = self._build_ddls(table_results, column_chunks)

        # Extract relationships
        relationships = self._extract_relationships(column_chunks)

        return {
            "tables": table_names,
            "ddls": ddls,
            "relationships": relationships,
            "metadata": {
                "quality_scores": {
                    r.payload["model_name"]: r.payload.get("data_quality_score", 0)
                    for r in table_results
                },
                "owners": {
                    r.payload["model_name"]: r.payload.get("owner", "")
                    for r in table_results
                },
            },
        }

    def _build_query_context(
        self, question: str, history: Optional[List[Dict[str, str]]]
    ) -> str:
        """Build query context from question + history (WrenAI-style)"""
        questions = []

        # Concatenate previous questions without prefixes (like WrenAI)
        if history:
            for turn in history[-3:]:
                if turn.get("question"):
                    questions.append(turn["question"])

        # Add current question
        questions.append(question)

        # Return concatenated questions for embedding
        return "\n".join(questions)

    async def _embed_query(self, text: str) -> List[float]:
        """Generate embedding for query text"""
        # Use Azure embedding deployment name if configured, otherwise use model name
        embedding_model = config.azure_openai_embedding_deployment_name or config.openai_embedding_model

        response = await self.openai.embeddings.create(
            model=embedding_model, input=text
        )
        return response.data[0].embedding

    def _search_tables(
        self, query_vector: List[float], organization: str, limit: int
    ) -> List[Any]:
        """Search for relevant tables using vector similarity"""
        # Use query_points for Qdrant client 1.11+
        results = self.qdrant.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            query_filter=Filter(
                must=[
                    FieldCondition(
                        key="organization", match=MatchValue(value=organization)
                    ),
                    FieldCondition(
                        key="type", match=MatchValue(value="TABLE_DESCRIPTION")
                    ),
                ]
            ),
            limit=limit,
            score_threshold=0.2,  # Lowered from 0.3 (WrenAI uses no threshold, filters later)
        ).points

        logger.info(f"Found {len(results)} relevant tables")

        # Log confidence scores for each retrieved table
        if results:
            logger.info("Table retrieval scores:")
            for i, result in enumerate(results, 1):
                table_name = result.payload.get("model_name", "unknown")
                score = result.score
                logger.info(f"  {i}. {table_name}: {score:.4f}")

        return results

    def _get_column_chunks(
        self, table_names: List[str], organization: str
    ) -> List[Any]:
        """Get all column chunks for selected tables"""
        results = self.qdrant.scroll(
            collection_name=self.collection_name,
            scroll_filter=Filter(
                must=[
                    FieldCondition(
                        key="organization", match=MatchValue(value=organization)
                    ),
                    FieldCondition(key="type", match=MatchValue(value="TABLE_COLUMNS")),
                    FieldCondition(key="model_name", match=MatchAny(any=table_names)),
                ]
            ),
            limit=100,
        )[0]

        return results

    def _build_ddls(self, table_results: List[Any], column_chunks: List[Any]) -> List[str]:
        """Build DDL statements from structured JSON chunks"""
        ddls = []

        # Group chunks by table
        chunks_by_table = {}
        for chunk in column_chunks:
            table_name = chunk.payload["model_name"]
            if table_name not in chunks_by_table:
                chunks_by_table[table_name] = []
            chunks_by_table[table_name].append(chunk)

        # Build DDL for each table
        for table_result in table_results:
            table_name = table_result.payload["model_name"]
            table_chunks = chunks_by_table.get(table_name, [])

            if not table_chunks:
                continue

            # Parse structured JSON from all chunks
            all_columns = []
            primary_key = None

            for chunk in sorted(table_chunks, key=lambda c: c.payload.get("column_start", 0)):
                try:
                    # Parse JSON structure
                    content = chunk.payload["content"]
                    data = json.loads(content)

                    # Extract columns from WrenAI-style structure
                    if data.get("type") == "TABLE_COLUMNS" and "columns" in data:
                        for col_data in data["columns"]:
                            # Build ColumnMDL from JSON
                            column = ColumnMDL(
                                name=col_data["name"],
                                type=col_data["data_type"],
                                is_primary_key=col_data.get("is_primary_key", False),
                                not_null=col_data.get("comment", {}).get("not_null", False),
                                description=col_data.get("comment", {}).get("description", ""),
                                display_name=col_data.get("comment", {}).get("alias", col_data["name"]),
                            )
                            all_columns.append(column)

                            # Track primary key
                            if column.is_primary_key:
                                primary_key = column.name

                except (json.JSONDecodeError, KeyError) as e:
                    logger.warning(f"Failed to parse column chunk for {table_name}: {e}")
                    continue

            # Build ModelMDL and convert to DDL
            if all_columns:
                model = ModelMDL(
                    name=table_name,
                    columns=all_columns,
                    primary_key=primary_key,
                    description=table_result.payload.get("description"),
                    display_name=table_result.payload.get("model_name"),
                )
                # Get catalog and schema from payload
                catalog = table_result.payload.get("catalog")
                schema = table_result.payload.get("schema")
                ddl = model.to_ddl(catalog=catalog, schema=schema)
                ddls.append(ddl)

        return ddls

    def _extract_relationships(self, column_chunks: List[Any]) -> List[str]:
        """Extract relationship information from foreign key patterns"""
        relationships = []

        # Build table->columns mapping
        tables_columns = {}
        for chunk in column_chunks:
            try:
                content = chunk.payload["content"]
                data = json.loads(content)

                if data.get("type") == "TABLE_COLUMNS":
                    table_name = data.get("table_name")
                    if table_name not in tables_columns:
                        tables_columns[table_name] = []

                    for col_data in data.get("columns", []):
                        tables_columns[table_name].append({
                            "name": col_data["name"],
                            "is_primary_key": col_data.get("is_primary_key", False)
                        })
            except (json.JSONDecodeError, KeyError):
                continue

        # Infer relationships from foreign key naming patterns
        for table_name, columns in tables_columns.items():
            for col in columns:
                col_name = col["name"].lower()

                # Pattern: table_id or tableId
                if col_name.endswith("_id"):
                    potential_table = col_name[:-3]
                elif col_name.endswith("id") and len(col_name) > 2:
                    potential_table = col_name[:-2]
                else:
                    continue

                # Check variations
                for candidate in [potential_table, potential_table + "s",
                                potential_table[:-1] if potential_table.endswith("s") else None]:
                    if candidate and candidate in tables_columns:
                        # Find primary key of target table
                        target_pk = next(
                            (c["name"] for c in tables_columns[candidate] if c["is_primary_key"]),
                            "id"
                        )
                        relationships.append(f"{table_name}.{col['name']} = {candidate}.{target_pk}")
                        break

        return relationships
