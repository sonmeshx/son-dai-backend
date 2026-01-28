"""RAG Capability - Handles questions about DAI objects using retrieval-augmented generation."""

import logging
from typing import Any, Dict, List, Optional

from openai import AsyncOpenAI

from src.ttyd.capabilities.base import (
    Capability,
    CapabilityResult,
    IntentType,
)
from src.ttyd.context.models import TTYDContext
from src.ttyd.services.dashboard_tile_retriever import (
    DashboardTileRetriever,
    ContextSearchResult,
)
from src.ttyd.services.schema_retriever import SchemaRetriever
from src.config import config

logger = logging.getLogger(__name__)


class RAGCapability(Capability):
    """
    Handles questions about DAI objects using RAG (Retrieval-Augmented Generation).

    Intents handled:
    - DASHBOARD_INFO: Questions about dashboards
    - SCHEMA_QUESTION: Questions about data structure
    - CONTEXT_EXPLANATION: General explanation of current context
    - GENERAL: General help/capabilities questions

    This capability:
    1. Retrieves relevant context from vector DB (dashboards, tiles, metrics, schema)
    2. Uses LLM to generate a natural language answer
    3. Returns the answer without generating SQL

    Note: Tile questions are handled by TileDataCapability which fetches actual values.
    """

    SYSTEM_PROMPT = """You are a helpful data assistant that explains dashboards, tiles, metrics, and data schemas.

Your role is to help users understand:
- What dashboards and tiles show
- How metrics are calculated
- What data is available
- How different data relates to each other

### INSTRUCTIONS ###

- Provide clear, concise explanations in easy-to-understand language
- Use proper Markdown formatting (headers, lists, bold for emphasis)
- Focus on explaining concepts, not generating SQL
- If asked about current values, explain you can help with that separately
- Maximum response length: 300 words
- Answer in the same language as the user's question

### OUTPUT FORMAT ###

Provide your response in Markdown format directly (no code block wrapper).
"""

    def __init__(
        self,
        dashboard_tile_retriever: DashboardTileRetriever,
        schema_retriever: SchemaRetriever,
        openai_client: AsyncOpenAI,
    ):
        self.dashboard_tile_retriever = dashboard_tile_retriever
        self.schema_retriever = schema_retriever
        self.openai = openai_client

    @property
    def name(self) -> str:
        return "rag"

    @property
    def supported_intents(self) -> List[IntentType]:
        return [
            IntentType.DASHBOARD_INFO,
            IntentType.SCHEMA_QUESTION,
            IntentType.CONTEXT_EXPLANATION,
            IntentType.GENERAL,
        ]

    async def can_handle(
        self,
        context: TTYDContext,
        intent: IntentType,
        question: str,
    ) -> bool:
        """RAG capability can handle all its supported intents."""
        return intent in self.supported_intents

    async def execute(
        self,
        context: TTYDContext,
        question: str,
        intent: IntentType,
    ) -> CapabilityResult:
        """
        Execute RAG-based question answering.

        1. Retrieve relevant context based on intent type
        2. Generate answer using LLM
        3. Return result
        """
        logger.info(f"RAGCapability handling {intent.value}: {question[:50]}...")

        try:
            # Retrieve context based on intent
            retrieved_context = await self._retrieve_context(
                intent=intent,
                question=question,
                context=context,
            )

            # Generate answer
            answer = await self._generate_answer(
                question=question,
                intent=intent,
                retrieved_context=retrieved_context,
                ttyd_context=context,
            )

            return CapabilityResult(
                success=True,
                intent=intent,
                answer=answer,
                reasoning=f"Answered using RAG for {intent.value}",
                metadata={
                    "retrieved_context_type": retrieved_context.get("type"),
                    "num_results": retrieved_context.get("count", 0),
                },
            )

        except Exception as e:
            logger.error(f"Error in RAGCapability: {e}", exc_info=True)
            return CapabilityResult(
                success=False,
                intent=intent,
                error=str(e),
            )

    async def _retrieve_context(
        self,
        intent: IntentType,
        question: str,
        context: TTYDContext,
    ) -> Dict[str, Any]:
        """Retrieve relevant context based on intent type."""

        # For DASHBOARD_INFO and CONTEXT_EXPLANATION, search the dashboard/tile collection
        if intent in [
            IntentType.DASHBOARD_INFO,
            IntentType.CONTEXT_EXPLANATION,
        ]:
            # If we have explicit dashboard context, use it
            if intent == IntentType.DASHBOARD_INFO and context.dashboard:
                return {
                    "type": "dashboard_context",
                    "count": 1,
                    "dashboard": {
                        "name": context.dashboard.dashboard_name,
                        "tiles": [
                            {"name": t.tile_name, "product": t.product_name}
                            for t in context.dashboard.tiles
                        ],
                    },
                }

            # Check if this is a "list all dashboards" type question
            list_keywords = [
                "what dashboards", "which dashboards", "list dashboards",
                "all dashboards", "available dashboards", "dashboards do we have",
                "dashboards are there", "show dashboards", "see dashboards",
            ]
            question_lower = question.lower()
            is_list_question = any(kw in question_lower for kw in list_keywords)

            if is_list_question and intent == IntentType.DASHBOARD_INFO:
                # Use direct listing instead of semantic search for "list all" questions
                dashboards = await self.dashboard_tile_retriever.list_all_dashboards(
                    organization=context.organization,
                    limit=20,
                )
                return {
                    "type": "dashboard_list",
                    "count": len(dashboards),
                    "dashboards": dashboards,
                }

            # Otherwise, search for relevant dashboards using semantic search
            search_result = await self.dashboard_tile_retriever.search(
                query=question,
                organization=context.organization,
                search_type="DASHBOARD" if intent == IntentType.DASHBOARD_INFO else None,
                limit=5,
            )

            return {
                "type": "search_result",
                "count": len(search_result.dashboards) + len(search_result.tiles),
                "search_result": search_result,
            }

        # For SCHEMA_QUESTION, list all available tables
        # (semantic search is for TEXT_TO_SQL, not for schema discovery)
        if intent == IntentType.SCHEMA_QUESTION:
            schema_context = self.schema_retriever.list_all_tables(
                organization=context.organization,
                limit=50,
            )
            return {
                "type": "schema",
                "count": len(schema_context.get("tables", [])),
                "schema": schema_context,
            }

        # For GENERAL, combine dashboard/tile search with schema
        if intent == IntentType.GENERAL:
            search_result = await self.dashboard_tile_retriever.search(
                query=question,
                organization=context.organization,
                limit=3,
            )

            return {
                "type": "general",
                "count": len(search_result.dashboards) + len(search_result.tiles),
                "search_result": search_result,
            }

        return {"type": "none", "count": 0}

    async def _generate_answer(
        self,
        question: str,
        intent: IntentType,
        retrieved_context: Dict[str, Any],
        ttyd_context: TTYDContext,
    ) -> str:
        """Generate answer using LLM with retrieved context."""

        # Build context string
        context_str = self._build_context_string(retrieved_context, ttyd_context)

        # Build user prompt
        user_prompt = f"""### CONTEXT ###
{context_str}

### USER QUESTION ###
{question}

Please provide a helpful answer based on the context above."""

        # Generate answer
        model_name = config.azure_openai_deployment_name or config.openai_model
        response = await self.openai.chat.completions.create(
            model=model_name,
            messages=[
                {"role": "system", "content": self.SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.3,
            max_tokens=600,
        )

        return response.choices[0].message.content.strip()

    def _build_context_string(
        self,
        retrieved_context: Dict[str, Any],
        ttyd_context: TTYDContext,
    ) -> str:
        """Build context string for LLM prompt."""
        parts = []

        context_type = retrieved_context.get("type")

        # Add explicit tile/dashboard context
        if context_type == "tile_context":
            tile = retrieved_context.get("tile", {})
            parts.append(f"**Current Tile:** {tile.get('name')}")
            parts.append(f"**Data Product:** {tile.get('product_name')}")
            if tile.get("metrics"):
                parts.append(f"**Metrics:** {', '.join(tile.get('metrics', []))}")
            if tile.get("tags"):
                parts.append(f"**Tags:** {', '.join(tile.get('tags', []))}")

            dashboard = retrieved_context.get("dashboard")
            if dashboard:
                parts.append(f"**Dashboard:** {dashboard.get('name')}")

        elif context_type == "dashboard_context":
            dashboard = retrieved_context.get("dashboard", {})
            parts.append(f"**Dashboard:** {dashboard.get('name')}")
            tiles = dashboard.get("tiles", [])
            if tiles:
                parts.append("**Tiles:**")
                for t in tiles[:10]:
                    parts.append(f"  - {t.get('name')} ({t.get('product')})")

        elif context_type == "dashboard_list":
            dashboards = retrieved_context.get("dashboards", [])
            if dashboards:
                parts.append(f"**Available Dashboards ({len(dashboards)}):**")
                for d in dashboards:
                    parts.append(f"  - **{d.dashboard_name}** ({d.tile_count} tiles)")
                    if d.products:
                        parts.append(f"    Products: {', '.join(d.products[:5])}")
            else:
                parts.append("No dashboards found for this organization.")

        elif context_type == "search_result":
            search_result: ContextSearchResult = retrieved_context.get("search_result")
            if search_result:
                parts.append(search_result.to_context_string())

        elif context_type == "schema":
            schema = retrieved_context.get("schema", {})
            display_names = schema.get("metadata", {}).get("display_names", {})
            descriptions = schema.get("metadata", {}).get("descriptions", {})
            if schema.get("tables"):
                parts.append(f"**Available Data Tables ({len(schema['tables'])}):**")
                for table_name in schema["tables"]:
                    friendly_name = display_names.get(table_name, table_name)
                    description = descriptions.get(table_name, "")
                    if description:
                        parts.append(f"  - **{friendly_name}**: {description[:100]}")
                    else:
                        parts.append(f"  - **{friendly_name}**")
            else:
                parts.append("No data tables found for this organization.")

        elif context_type == "general":
            search_result: ContextSearchResult = retrieved_context.get("search_result")
            if search_result and search_result.has_results:
                parts.append(search_result.to_context_string())
            else:
                parts.append("I can help you explore dashboards, tiles, metrics, and data.")
                parts.append("Try asking about specific dashboards or what data is available.")

        # Add any explicit context from ttyd_context
        if ttyd_context.tile and context_type not in ["tile_context"]:
            parts.append(f"\n**User is viewing tile:** {ttyd_context.tile.tile_name}")

        if ttyd_context.dashboard and context_type not in ["dashboard_context"]:
            parts.append(f"**User is viewing dashboard:** {ttyd_context.dashboard.dashboard_name}")

        return "\n".join(parts) if parts else "No specific context available."
