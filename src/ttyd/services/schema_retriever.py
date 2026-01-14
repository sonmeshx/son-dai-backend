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
        _enable_column_pruning: bool = None,
        boost_product_ids: Optional[List[str]] = None,
        required_table_names: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Retrieve relevant tables and columns for a question

        Args:
            question: The user's question
            organization: Organization identifier
            conversation_history: Previous conversation for context
            max_tables: Maximum tables to retrieve
            _enable_column_pruning: Whether to use LLM column pruning (not yet implemented)
            boost_product_ids: Product IDs to boost in results (from tile/dashboard context)
            required_table_names: Table names to always include (from tile metric parameters).
                                  These tables are known to be relevant and should be included
                                  even if vector search doesn't find them.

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

        # Stage 1: Search for relevant tables (with optional boosting)
        table_results = self._search_tables(
            query_vector, organization, max_tables, boost_product_ids
        )

        # Stage 2: Ensure required tables are included (from tile metrics)
        if required_table_names:
            table_results = self._ensure_required_tables(
                table_results, required_table_names, organization, max_tables
            )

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
        self,
        query_vector: List[float],
        organization: str,
        limit: int,
        boost_product_ids: Optional[List[str]] = None,
    ) -> List[Any]:
        """
        Search for relevant tables using vector similarity.

        If boost_product_ids is provided, results from those products will be
        boosted in ranking (useful for tile/dashboard context awareness).
        """
        # Fetch extra results to ensure we have enough after boosting
        fetch_limit = limit * 2 if boost_product_ids else limit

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
            limit=fetch_limit,
            score_threshold=0.2,  # Lowered from 0.3 (WrenAI uses no threshold, filters later)
        ).points

        # Apply boosting if product IDs provided
        if boost_product_ids and results:
            boost_set = set(boost_product_ids)
            boost_factor = 1.3  # 30% boost for context-relevant tables

            boosted_results = []
            for result in results:
                # Check if this table's product matches boost list
                product_id = result.payload.get("identifier") or result.payload.get("product_id")
                original_score = result.score

                if product_id and product_id in boost_set:
                    # Create a modified result with boosted score
                    # Note: We store original score in payload for transparency
                    result.payload["_original_score"] = original_score
                    result.payload["_boosted"] = True
                    # Modify score (Qdrant ScoredPoint is mutable)
                    result.score = min(original_score * boost_factor, 1.0)
                    logger.debug(f"Boosted {result.payload.get('model_name')}: {original_score:.4f} -> {result.score:.4f}")

                boosted_results.append(result)

            # Re-sort by boosted score
            boosted_results.sort(key=lambda x: x.score, reverse=True)
            results = boosted_results[:limit]

            logger.info(f"Applied context boost to {sum(1 for r in results if r.payload.get('_boosted'))} tables")

        logger.info(f"Found {len(results)} relevant tables")

        # Log confidence scores for each retrieved table
        if results:
            logger.info("Table retrieval scores:")
            for i, result in enumerate(results, 1):
                table_name = result.payload.get("model_name", "unknown")
                score = result.score
                boosted = " (boosted)" if result.payload.get("_boosted") else ""
                logger.info(f"  {i}. {table_name}: {score:.4f}{boosted}")

        return results

    def _ensure_required_tables(
        self,
        table_results: List[Any],
        required_table_names: List[str],
        organization: str,
        max_tables: int,
    ) -> List[Any]:
        """
        Ensure required tables from tile metrics are included in results.

        When user is viewing a tile, we know exactly which tables power that tile
        from the metric parameters. These tables should be included even if
        vector search didn't find them by semantic similarity.

        Args:
            table_results: Results from vector search
            required_table_names: Full table names from tile metrics (e.g., "iceberg.foundation.headcount")
            organization: Organization for filtering
            max_tables: Maximum tables to return

        Returns:
            Updated table_results with required tables included
        """
        # Extract just the table name (last part) for comparison
        def get_simple_name(full_name: str) -> str:
            return full_name.split(".")[-1] if "." in full_name else full_name

        required_simple_names = {get_simple_name(t) for t in required_table_names}

        # Check which required tables are already in results
        existing_names = {r.payload.get("model_name") for r in table_results}
        missing_names = required_simple_names - existing_names

        if not missing_names:
            logger.info(f"All required tables already in results: {required_simple_names}")
            return table_results

        logger.info(f"Fetching missing required tables: {missing_names}")

        # Fetch missing tables directly by name
        for table_name in missing_names:
            try:
                results = self.qdrant.scroll(
                    collection_name=self.collection_name,
                    scroll_filter=Filter(
                        must=[
                            FieldCondition(
                                key="organization", match=MatchValue(value=organization)
                            ),
                            FieldCondition(
                                key="type", match=MatchValue(value="TABLE_DESCRIPTION")
                            ),
                            FieldCondition(
                                key="model_name", match=MatchValue(value=table_name)
                            ),
                        ]
                    ),
                    limit=1,
                )[0]

                if results:
                    # Add to table_results at the front (high priority)
                    result = results[0]
                    result.payload["_required"] = True
                    result.payload["_source"] = "tile_metric"
                    # Give it a high score since it's explicitly required
                    if hasattr(result, "score"):
                        result.score = 1.0
                    table_results.insert(0, result)
                else:
                    logger.warning(f"Required table '{table_name}' not found in vector store")

            except Exception as e:
                logger.error(f"Error fetching required table '{table_name}': {e}")

        # Trim to max_tables if we exceeded
        if len(table_results) > max_tables:
            table_results = table_results[:max_tables]

        return table_results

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
