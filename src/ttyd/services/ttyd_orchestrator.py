"""TTYD Orchestrator - Main service that coordinates all TTYD operations"""
import logging
from dataclasses import dataclass
from typing import Optional, Dict, Any, List, AsyncIterator
from uuid import uuid4

from qdrant_client import QdrantClient
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.sql_users import AuthenticatedUser
from src.sources.nats import NATSService
from src.ttyd.database.repository import TTYDRepository
from src.ttyd.services.mdl_generator import MDLGenerator
from src.ttyd.services.vector_indexer import VectorIndexer
from src.ttyd.services.schema_retriever import SchemaRetriever
from src.ttyd.services.sql_generation_reasoning import SQLReasoningGenerator
from src.ttyd.services.sql_generator import SQLGenerator
from src.ttyd.services.sql_validator import SQLValidator
from src.ttyd.services.intent_classifier import IntentClassifier, UserIntent
from src.ttyd.services.local_trino_validator import LocalTrinoValidator
from src.ttyd.services.sql_post_processor import SQLPostProcessor
from src.ttyd.services.result_summarizer import ResultSummarizer
from src.ttyd.context.provider import ContextProvider
from src.ttyd.services.dashboard_tile_indexer import DashboardTileIndexer
from src.ttyd.services.dashboard_tile_retriever import DashboardTileRetriever
from src.ttyd.context.models import TTYDContext, TTYDScope, UserPreferences
from src.config import config
from src.ttyd.models.requests import AskRequest
from src.ttyd.models.responses import AskResponse, TaskStatus
from src.ttyd.models.mdl import MDL

# Import capabilities
from src.ttyd.capabilities.base import CapabilityRegistry, CapabilityResult, IntentType
from src.ttyd.capabilities.simple_capability import SimpleCapability
from src.ttyd.capabilities.rag_capability import RAGCapability
from src.ttyd.capabilities.tile_data_capability import TileDataCapability
from src.ttyd.capabilities.dashboard_data_capability import DashboardDataCapability
from src.ttyd.capabilities.sql_capability import SQLCapability

logger = logging.getLogger(__name__)


# Response messages - centralized for consistency
GREETING_RESPONSE = (
    "Hello! I'm your data assistant. I can help you explore and analyze your data. "
    "Try asking questions like:\n\n"
    "- \"Show me the top 10 customers by revenue\"\n"
    "- \"What were our total sales last month?\"\n"
    "- \"How many orders do we have by status?\"\n\n"
    "What would you like to know about your data?"
)

MISLEADING_RESPONSE = (
    "I'm designed to help you with data-related questions. "
    "I can help you analyze your data, generate reports, or explore your database. "
    "Try asking something like \"What were our top products last month?\" or \"Show me customer trends.\""
)


@dataclass
class IntentHandlerResult:
    """Result from an intent handler"""
    handled: bool = False
    answer: Optional[str] = None
    sql: Optional[str] = None
    reasoning: Optional[str] = None
    tables: List[str] = None
    error: Optional[str] = None
    is_valid: bool = True

    def __post_init__(self):
        if self.tables is None:
            self.tables = []


class TTYDOrchestrator:
    """Main orchestrator for Talk To Your Data functionality"""

    def __init__(
        self,
        session: AsyncSession,
        nats_service: NATSService,
        qdrant_client: QdrantClient,
        openai_client: AsyncOpenAI,
    ):
        self.session = session
        self.nats_service = nats_service
        self.qdrant_client = qdrant_client
        self.openai_client = openai_client

        # Initialize repository
        self.repository = TTYDRepository(session)

        # Initialize local Trino validator for schema validation
        trino_host = getattr(config, 'local_trino_host', 'localhost')
        trino_port = getattr(config, 'local_trino_port', 8080)
        self.local_trino_validator = LocalTrinoValidator(
            trino_host=trino_host,
            trino_port=trino_port,
        )

        # Initialize services
        self.mdl_generator = MDLGenerator(nats_service)
        self.vector_indexer = VectorIndexer(qdrant_client, openai_client)
        self.schema_retriever = SchemaRetriever(qdrant_client, openai_client)
        self.sql_reasoning_generator = SQLReasoningGenerator(openai_client)
        self.sql_generator = SQLGenerator(openai_client)
        self.sql_validator = SQLValidator(nats_service, openai_client, self.local_trino_validator)
        self.intent_classifier = IntentClassifier(openai_client)

        # Initialize context provider for dashboard/tile awareness
        self.context_provider = ContextProvider(session)

        # Initialize dashboard/tile RAG services
        self.dashboard_tile_indexer = DashboardTileIndexer(
            session, qdrant_client, openai_client
        )
        self.dashboard_tile_retriever = DashboardTileRetriever(
            qdrant_client, openai_client
        )

        # Initialize capability registry
        self.capability_registry = self._init_capabilities()

    def _init_capabilities(self) -> CapabilityRegistry:
        """Initialize and register all capabilities"""
        registry = CapabilityRegistry()

        # Simple capability (GREETING, MISLEADING)
        registry.register(SimpleCapability())

        # RAG capability (TILE_INFO, DASHBOARD_INFO, SCHEMA_QUESTION, etc.)
        registry.register(RAGCapability(
            dashboard_tile_retriever=self.dashboard_tile_retriever,
            schema_retriever=self.schema_retriever,
            openai_client=self.openai_client,
        ))

        # Tile data capability (TILE_DATA)
        registry.register(TileDataCapability(
            session=self.session,
            nats_service=self.nats_service,
            openai_client=self.openai_client,
            dashboard_tile_retriever=self.dashboard_tile_retriever,
        ))

        # Dashboard data capability (DASHBOARD_DATA)
        registry.register(DashboardDataCapability(
            session=self.session,
            nats_service=self.nats_service,
            openai_client=self.openai_client,
            dashboard_tile_retriever=self.dashboard_tile_retriever,
        ))

        # SQL capability (TEXT_TO_SQL)
        registry.register(SQLCapability(
            schema_retriever=self.schema_retriever,
            sql_reasoning_generator=self.sql_reasoning_generator,
            sql_generator=self.sql_generator,
            sql_validator=self.sql_validator,
            repository=self.repository,
        ))

        logger.info(f"Registered capabilities: {registry.list_capabilities()}")
        return registry

    def _map_user_intent_to_intent_type(self, user_intent: UserIntent) -> IntentType:
        """Map UserIntent enum to IntentType enum"""
        mapping = {
            UserIntent.TEXT_TO_SQL: IntentType.TEXT_TO_SQL,
            UserIntent.TILE_DATA: IntentType.TILE_DATA,
            UserIntent.DASHBOARD_DATA: IntentType.DASHBOARD_DATA,
            UserIntent.DASHBOARD_INFO: IntentType.DASHBOARD_INFO,
            UserIntent.SCHEMA_QUESTION: IntentType.SCHEMA_QUESTION,
            UserIntent.CONTEXT_EXPLANATION: IntentType.CONTEXT_EXPLANATION,
            UserIntent.GENERAL: IntentType.GENERAL,
            UserIntent.GREETING: IntentType.GREETING,
            UserIntent.MISLEADING_QUERY: IntentType.MISLEADING,
        }
        return mapping.get(user_intent, IntentType.TEXT_TO_SQL)

    # -------------------------------------------------------------------------
    # MDL Management
    # -------------------------------------------------------------------------

    async def ensure_mdl_indexed(
        self,
        user: AuthenticatedUser,
        organization: str,
        force_rebuild: bool = False
    ):
        """Ensure MDL is generated and indexed for organization"""
        mdl_storage = await self.repository.get_mdl_storage(organization)

        if mdl_storage and mdl_storage.indexed_at and not force_rebuild:
            logger.info(f"MDL already indexed for {organization}")
            self._ensure_trino_schema(mdl_storage)
            # Also ensure dashboards are indexed (check if collection has data)
            await self._ensure_dashboards_indexed(organization)
            return

        if force_rebuild:
            logger.info(f"Force rebuilding MDL for {organization}...")
            self.local_trino_validator.reset()
        else:
            logger.info(f"MDL not indexed for {organization}, generating...")

        mdl = await self.mdl_generator.generate_mdl(user, organization)
        await self.repository.save_mdl(organization, mdl)
        await self.vector_indexer.index_mdl(mdl, organization)
        self._initialize_trino_schema(mdl)
        await self.repository.mark_mdl_indexed(organization)
        logger.info(f"MDL generated and indexed for {organization}")

        # Also index dashboards/tiles for RAG
        await self._ensure_dashboards_indexed(organization)

    async def _ensure_dashboards_indexed(self, organization: str):
        """Ensure dashboards/tiles are indexed for RAG queries"""
        try:
            # Check if dashboard collection has data for this organization
            from src.ttyd.services.dashboard_tile_indexer import DASHBOARD_TILE_COLLECTION
            collections = self.dashboard_tile_indexer.qdrant.get_collections().collections
            collection_exists = any(c.name == DASHBOARD_TILE_COLLECTION for c in collections)

            if not collection_exists:
                logger.info(f"Dashboard collection doesn't exist, indexing dashboards for {organization}")
                await self.dashboard_tile_indexer.index_organization(organization)
                return

            # Check if organization has any indexed dashboards
            from qdrant_client.models import Filter, FieldCondition, MatchValue
            results = self.dashboard_tile_indexer.qdrant.scroll(
                collection_name=DASHBOARD_TILE_COLLECTION,
                scroll_filter=Filter(
                    must=[
                        FieldCondition(key="organization", match=MatchValue(value=organization)),
                        FieldCondition(key="type", match=MatchValue(value="DASHBOARD")),
                    ]
                ),
                limit=1,
            )[0]

            if not results:
                logger.info(f"No dashboards indexed for {organization}, indexing now...")
                await self.dashboard_tile_indexer.index_organization(organization)
            else:
                logger.debug(f"Dashboards already indexed for {organization}")

        except Exception as e:
            logger.warning(f"Failed to ensure dashboards indexed: {e}")

    def _ensure_trino_schema(self, mdl_storage):
        """Ensure Trino schema is initialized from existing MDL"""
        if not self.local_trino_validator.schema_initialized:
            logger.info("Trino schema not initialized, initializing from existing MDL")
            mdl = MDL.model_validate(mdl_storage.mdl_json)
            self._initialize_trino_schema(mdl)

    def _initialize_trino_schema(self, mdl: MDL):
        """Initialize local Trino schema for SQL validation"""
        logger.info("Initializing local Trino schema for SQL validation")
        if self.local_trino_validator.initialize_schema(mdl.models):
            logger.info("Local Trino schema initialized successfully")
        else:
            logger.warning("Failed to initialize local Trino schema, SQL validation will be limited")

    async def upload_mdl(self, organization: str, mdl_json: Dict[str, Any]):
        """Upload and index MDL from JSON"""
        logger.info(f"Uploading MDL for organization: {organization}")
        mdl = MDL.model_validate(mdl_json)
        await self.repository.save_mdl(organization, mdl)
        await self.vector_indexer.index_mdl(mdl, organization)
        await self.repository.mark_mdl_indexed(organization)
        logger.info(f"MDL uploaded and indexed for {organization}")

    # -------------------------------------------------------------------------
    # Intent Handlers - Text-to-SQL (used by legacy fallback)
    # -------------------------------------------------------------------------

    async def _handle_text_to_sql(
        self,
        user: AuthenticatedUser,
        question: str,
        organization: str,
        ttyd_context: TTYDContext,
        conversation_history: List[Dict],
        max_tables: int,
        boost_product_ids: List[str],
    ) -> IntentHandlerResult:
        """Handle TEXT_TO_SQL intent - generate and validate SQL"""
        logger.info(f"Retrieving relevant schema for: {question}")

        # Get table names from tile metrics to ensure they're included
        required_table_names = list(ttyd_context.get_boost_table_names())

        # Also include tables from previous queries in conversation (for follow-up questions)
        if ttyd_context.conversation.last_tables:
            for table in ttyd_context.conversation.last_tables:
                if table not in required_table_names:
                    required_table_names.append(table)
            logger.info(f"Including tables from conversation history: {ttyd_context.conversation.last_tables}")

        if required_table_names:
            logger.info(f"Required tables for schema retrieval: {required_table_names}")

        schema_context = await self.schema_retriever.retrieve_relevant_schema(
            question=question,
            organization=organization,
            conversation_history=conversation_history,
            max_tables=max_tables,
            boost_product_ids=boost_product_ids,
            required_table_names=required_table_names,
        )

        prompt_context = ttyd_context.to_prompt_context()

        # Generate reasoning plan
        logger.info(f"Generating reasoning plan")
        reasoning_plan = await self.sql_reasoning_generator.generate_reasoning(
            question=question,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            conversation_history=conversation_history,
            additional_context=prompt_context if prompt_context else None,
        )

        # Generate SQL
        logger.info(f"Generating SQL from reasoning plan")
        sql, reasoning = await self.sql_generator.generate_sql(
            question=question,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning_plan,
            conversation_history=conversation_history,
        )

        # Post-process SQL
        sql, fixes_applied = SQLPostProcessor.process_sql(sql, ddls=schema_context["ddls"])
        if fixes_applied:
            logger.info(f"Applied automatic fixes: {fixes_applied}")
            reasoning += f"\n\nAutomatic fixes applied: {', '.join(fixes_applied)}"

        # Validate SQL
        logger.info("Validating generated SQL")
        is_valid, error_msg = await self.sql_validator.validate_sql(user, sql)

        # Attempt correction if needed
        if not is_valid and error_msg:
            logger.info(f"Attempting SQL correction for error: {error_msg}")
            try:
                sql, reasoning = await self.sql_validator.correct_sql(
                    question=question,
                    failed_sql=sql,
                    error_message=error_msg,
                    ddls=schema_context["ddls"],
                    relationships=schema_context["relationships"],
                )
                is_valid, error_msg = await self.sql_validator.validate_sql(user, sql)
                if is_valid:
                    logger.info("SQL correction successful")
                else:
                    logger.warning(f"SQL correction failed: {error_msg}")
            except Exception as e:
                logger.error(f"SQL correction threw exception: {e}")

        return IntentHandlerResult(
            handled=True,
            sql=sql if is_valid else None,
            reasoning=reasoning,
            tables=schema_context["tables"],
            is_valid=is_valid,
            error=error_msg if not is_valid else None,
        )

    # -------------------------------------------------------------------------
    # Main API Methods
    # -------------------------------------------------------------------------

    async def ask_question(
        self,
        user: AuthenticatedUser,
        organization: str,
        request: AskRequest
    ) -> AskResponse:
        """Process natural language question and generate SQL (non-streaming)"""
        task_id = str(uuid4())

        try:
            # Build context
            scope = TTYDScope(request.scope.value) if request.scope else None
            ttyd_context = await self.context_provider.build_context(
                user_id=user.id,
                organization=organization,
                dashboard_id=request.dashboard_id,
                tile_id=request.tile_id,
                thread_id=request.thread_id,
                scope=scope,
                request_id=task_id,
            )
            # Add authenticated user to context for capabilities that need it
            ttyd_context.user = user

            if ttyd_context.has_location_context:
                logger.info(
                    f"Context: tile={request.dashboard_id}, dashboard={request.dashboard_id}, "
                    f"boost_products={ttyd_context.get_boost_product_ids()}"
                )

            # Ensure MDL is indexed
            await self.ensure_mdl_indexed(user, organization)

            # Get conversation history
            conversation_history = []
            if request.thread_id:
                conversation_history = await self.repository.get_conversation_history(
                    request.thread_id, limit=5
                )

            # Classify intent
            tile_context = self._build_tile_context(ttyd_context)
            dashboard_context = self._build_dashboard_context(ttyd_context)

            intent_result = await self.intent_classifier.classify_intent(
                question=request.question,
                conversation_history=conversation_history,
                tile_context=tile_context,
                dashboard_context=dashboard_context,
            )

            boost_product_ids = ttyd_context.get_boost_product_ids()

            # Route to appropriate handler
            result = await self._route_intent(
                intent=intent_result.intent,
                user=user,
                question=intent_result.rephrased_question,
                organization=organization,
                ttyd_context=ttyd_context,
                conversation_history=conversation_history,
                max_tables=request.max_tables,
                boost_product_ids=boost_product_ids,
            )

            # Save to thread if needed
            if request.thread_id and result.handled:
                await self._save_to_thread(
                    thread_id=request.thread_id,
                    question=request.question,
                    result=result,
                )

            return AskResponse(
                task_id=task_id,
                sql=result.sql,
                reasoning=result.reasoning or result.answer,
                retrieved_tables=result.tables,
                status=TaskStatus.COMPLETED if result.is_valid else TaskStatus.FAILED,
                error=result.error,
            )

        except Exception as e:
            logger.error(f"Error in ask_question: {e}", exc_info=True)
            return AskResponse(task_id=task_id, status=TaskStatus.FAILED, error=str(e))

    async def ask_question_streaming(
        self,
        user: AuthenticatedUser,
        organization: str,
        request: AskRequest
    ) -> AsyncIterator[Dict[str, Any]]:
        """Process natural language question with streaming progress updates"""
        task_id = str(uuid4())
        logger.info(f"ask_question_streaming: thread_id={request.thread_id}, tile_id={request.tile_id}, dashboard_id={request.dashboard_id}, question={request.question[:50]}")

        def emit(step_id: str, label: str, status: str, content: str = None) -> Dict:
            event = {'type': 'thinking', 'step_id': step_id, 'label': label, 'status': status}
            if content:
                event['content'] = content
            return event

        try:
            # Build context
            yield emit('context', 'Building context', 'in_progress')
            scope = TTYDScope(request.scope.value) if request.scope else None
            ttyd_context = await self.context_provider.build_context(
                user_id=user.id,
                organization=organization,
                dashboard_id=request.dashboard_id,
                tile_id=request.tile_id,
                thread_id=request.thread_id,
                scope=scope,
                request_id=task_id,
            )
            # Add authenticated user to context for capabilities that need it
            ttyd_context.user = user
            # Add access token to preferences for authenticated queries
            ttyd_context.preferences.access_token = user.access_token
            yield emit('context', 'Building context', 'completed')

            # Ensure MDL indexed
            yield emit('mdl', 'Loading data model', 'in_progress')
            await self.ensure_mdl_indexed(user, organization)
            yield emit('mdl', 'Loading data model', 'completed')

            # Get conversation history
            conversation_history = []
            if request.thread_id:
                conversation_history = await self.repository.get_conversation_history(
                    request.thread_id, limit=5
                )

            # Classify intent
            yield emit('intent', 'Understanding question', 'in_progress')
            tile_context = self._build_tile_context(ttyd_context)
            dashboard_context = self._build_dashboard_context(ttyd_context)
            logger.info(f"Intent classification context: tile={tile_context}, dashboard={dashboard_context}")

            intent_result = await self.intent_classifier.classify_intent(
                question=request.question,
                conversation_history=conversation_history,
                tile_context=tile_context,
                dashboard_context=dashboard_context,
            )
            yield emit('intent', 'Understanding question', 'completed')
            yield {'type': 'intent', 'intent': intent_result.intent.value, 'rephrased': intent_result.rephrased_question}

            boost_product_ids = ttyd_context.get_boost_product_ids()
            intent_type = self._map_user_intent_to_intent_type(intent_result.intent)

            # Handle simple intents via capability
            if intent_result.intent in [UserIntent.GREETING, UserIntent.MISLEADING_QUERY]:
                capability = await self.capability_registry.find_handler(
                    ttyd_context, intent_type, intent_result.rephrased_question
                )
                if capability:
                    result = await capability.execute(ttyd_context, intent_result.rephrased_question, intent_type)
                    yield {'type': 'answer', 'content': result.answer}
                else:
                    yield {'type': 'answer', 'content': GREETING_RESPONSE if intent_result.intent == UserIntent.GREETING else MISLEADING_RESPONSE}
                yield {'type': 'done', 'task_id': task_id}
                return

            # Handle RAG intents (DASHBOARD_INFO, SCHEMA_QUESTION, GENERAL, CONTEXT_EXPLANATION)
            if intent_result.intent in [
                UserIntent.DASHBOARD_INFO,
                UserIntent.SCHEMA_QUESTION,
                UserIntent.GENERAL,
                UserIntent.CONTEXT_EXPLANATION,
            ]:
                yield emit('rag', 'Searching knowledge base', 'in_progress')
                capability = await self.capability_registry.find_handler(
                    ttyd_context, intent_type, intent_result.rephrased_question
                )
                if capability:
                    result = await capability.execute(ttyd_context, intent_result.rephrased_question, intent_type)
                    yield emit('rag', 'Searching knowledge base', 'completed')
                    if result.retrieved_tables:
                        yield {'type': 'tables', 'content': result.retrieved_tables}
                    yield emit('answer', 'Generating response', 'in_progress')
                    yield emit('answer', 'Generating response', 'completed')
                    yield {'type': 'answer', 'content': result.answer}
                else:
                    yield emit('rag', 'Searching knowledge base', 'error', 'No capability found')
                    yield {'type': 'error', 'message': f'No handler available for {intent_type.value}'}
                yield {'type': 'done', 'task_id': task_id}
                return

            # Handle TILE_DATA intent via capability
            if intent_result.intent == UserIntent.TILE_DATA:
                yield emit('tile_data', 'Fetching tile values', 'in_progress')
                capability = await self.capability_registry.find_handler(
                    ttyd_context, intent_type, intent_result.rephrased_question
                )
                if capability:
                    result = await capability.execute(ttyd_context, intent_result.rephrased_question, intent_type)
                    yield emit('tile_data', 'Fetching tile values', 'completed')
                    yield {'type': 'answer', 'content': result.answer}
                    if result.data:
                        yield {'type': 'data', 'content': result.data}
                    # Save to thread with result_summary for conversation context
                    if request.thread_id and result.answer:
                        # Generate summary for follow-up context
                        result_summary = None
                        try:
                            summarizer = ResultSummarizer(self.openai)
                            result_summary = await summarizer.summarize_from_answer(
                                question=request.question,
                                answer_content=result.answer,
                            )
                        except Exception as e:
                            logger.warning(f"Failed to generate result summary: {e}")
                        await self.repository.add_message(
                            thread_id=request.thread_id,
                            role="assistant",
                            question=request.question,
                            answer_content=result.answer,
                            answer_status="FINISHED",
                            result_summary=result_summary,
                            intent=intent_result.intent.value,
                        )
                else:
                    yield emit('tile_data', 'Fetching tile values', 'error', 'No tile context available')
                    yield {'type': 'error', 'message': 'Cannot get tile values without tile context'}
                yield {'type': 'done', 'task_id': task_id}
                return

            # Handle DASHBOARD_DATA intent via capability
            if intent_result.intent == UserIntent.DASHBOARD_DATA:
                yield emit('dashboard_data', 'Fetching dashboard values', 'in_progress')
                capability = await self.capability_registry.find_handler(
                    ttyd_context, intent_type, intent_result.rephrased_question
                )
                if capability:
                    result = await capability.execute(ttyd_context, intent_result.rephrased_question, intent_type)
                    yield emit('dashboard_data', 'Fetching dashboard values', 'completed')
                    yield {'type': 'answer', 'content': result.answer}
                    if result.data:
                        yield {'type': 'data', 'content': result.data}
                    # Save to thread with result_summary for conversation context
                    if request.thread_id and result.answer:
                        # Generate summary for follow-up context (captures key values like "predicted headcount is 178")
                        result_summary = None
                        try:
                            summarizer = ResultSummarizer(self.openai)
                            result_summary = await summarizer.summarize_from_answer(
                                question=request.question,
                                answer_content=result.answer,
                            )
                        except Exception as e:
                            logger.warning(f"Failed to generate result summary: {e}")
                        await self.repository.add_message(
                            thread_id=request.thread_id,
                            role="assistant",
                            question=request.question,
                            answer_content=result.answer,
                            answer_status="FINISHED",
                            result_summary=result_summary,
                            intent=intent_result.intent.value,
                        )
                else:
                    yield emit('dashboard_data', 'Fetching dashboard values', 'error', 'No dashboard context available')
                    yield {'type': 'error', 'message': 'Cannot get dashboard values without dashboard context'}
                yield {'type': 'done', 'task_id': task_id}
                return

            # TEXT_TO_SQL flow with detailed streaming
            async for event in self._stream_text_to_sql(
                user=user,
                question=intent_result.rephrased_question,
                original_question=request.question,
                organization=organization,
                ttyd_context=ttyd_context,
                conversation_history=conversation_history,
                max_tables=request.max_tables,
                boost_product_ids=boost_product_ids,
                task_id=task_id,
                thread_id=request.thread_id,
            ):
                yield event

        except Exception as e:
            logger.error(f"Error in ask_question_streaming: {e}", exc_info=True)
            yield {'type': 'error', 'message': str(e), 'error_type': type(e).__name__}

    async def _stream_text_to_sql(
        self,
        user: AuthenticatedUser,
        question: str,
        original_question: str,
        organization: str,
        ttyd_context: TTYDContext,
        conversation_history: List[Dict],
        max_tables: int,
        boost_product_ids: List[str],
        task_id: str,
        thread_id: Optional[int] = None,
    ) -> AsyncIterator[Dict[str, Any]]:
        """Stream TEXT_TO_SQL processing with detailed progress"""
        def emit(step_id: str, label: str, status: str, content: str = None) -> Dict:
            event = {'type': 'thinking', 'step_id': step_id, 'label': label, 'status': status}
            if content:
                event['content'] = content
            return event

        # Retrieve schema
        yield emit('schema', 'Finding relevant tables', 'in_progress')

        # Get table names from tile metrics to ensure they're included
        required_table_names = list(ttyd_context.get_boost_table_names())
        logger.info(f"Context: tile={ttyd_context.tile}, has_metric_info={bool(ttyd_context.tile and ttyd_context.tile.metric_info)}")
        logger.info(f"Conversation context: thread_id={ttyd_context.conversation.thread_id}, last_tables={ttyd_context.conversation.last_tables}, last_sql={bool(ttyd_context.conversation.last_sql)}")

        # Also include tables from previous queries in conversation (for follow-up questions)
        if ttyd_context.conversation.last_tables:
            for table in ttyd_context.conversation.last_tables:
                if table not in required_table_names:
                    required_table_names.append(table)
            logger.info(f"Including tables from conversation history: {ttyd_context.conversation.last_tables}")

        if required_table_names:
            logger.info(f"Required tables for schema retrieval: {required_table_names}")
        else:
            logger.info("No required tables from tile metrics or conversation history")

        schema_context = await self.schema_retriever.retrieve_relevant_schema(
            question=question,
            organization=organization,
            conversation_history=conversation_history,
            max_tables=max_tables,
            boost_product_ids=boost_product_ids,
            required_table_names=required_table_names,
        )
        logger.info(f"Schema retrieval returned {len(schema_context['tables'])} tables: {schema_context['tables']}")
        logger.info(f"DDLs count: {len(schema_context['ddls'])}")
        # Log first DDL for debugging (truncated)
        if schema_context['ddls']:
            first_ddl = schema_context['ddls'][0]
            logger.debug(f"First DDL sample: {first_ddl[:500]}...")
        yield emit('schema', 'Finding relevant tables', 'completed')
        yield {'type': 'tables', 'content': schema_context["tables"]}

        prompt_context = ttyd_context.to_prompt_context()

        # Generate reasoning
        yield emit('reasoning', 'Planning query approach', 'in_progress')
        reasoning_plan = await self.sql_reasoning_generator.generate_reasoning(
            question=question,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            conversation_history=conversation_history,
            additional_context=prompt_context if prompt_context else None,
        )
        yield emit('reasoning', 'Planning query approach', 'completed')
        yield {'type': 'reasoning', 'content': reasoning_plan}

        # Generate SQL
        yield emit('sql_gen', 'Writing SQL query', 'in_progress')
        try:
            sql, reasoning = await self.sql_generator.generate_sql(
                question=question,
                ddls=schema_context["ddls"],
                relationships=schema_context["relationships"],
                metadata=schema_context["metadata"],
                reasoning_plan=reasoning_plan,
                conversation_history=conversation_history,
            )
            yield emit('sql_gen', 'Writing SQL query', 'completed')
        except ValueError as e:
            # LLM determined the question can't be answered with available schema
            error_msg = str(e)
            if "Cannot generate SQL:" in error_msg:
                logger.info(f"SQL generation not possible, falling back to GENERAL intent: {error_msg}")
                yield emit('sql_gen', 'Writing SQL query', 'completed')

                # Fall back to GENERAL intent - use RAG capability for a helpful response
                yield emit('fallback', 'Generating helpful response', 'in_progress')
                try:
                    capability = await self.capability_registry.find_handler(
                        ttyd_context, IntentType.GENERAL, question
                    )
                    if capability:
                        result = await capability.execute(ttyd_context, question, IntentType.GENERAL)
                        yield emit('fallback', 'Generating helpful response', 'completed')
                        yield {'type': 'answer', 'content': result.answer}
                    else:
                        # Fallback message if no capability found
                        explanation = error_msg.replace("Cannot generate SQL: ", "")
                        yield emit('fallback', 'Generating helpful response', 'completed')
                        yield {
                            'type': 'answer',
                            'content': f"I couldn't generate a SQL query for this question. {explanation}\n\n"
                                       f"The available tables are: {', '.join(schema_context['tables'])}."
                        }
                except Exception as fallback_error:
                    logger.warning(f"Fallback to GENERAL also failed: {fallback_error}")
                    explanation = error_msg.replace("Cannot generate SQL: ", "")
                    yield emit('fallback', 'Generating helpful response', 'error')
                    yield {
                        'type': 'answer',
                        'content': f"I couldn't generate a SQL query for this question. {explanation}"
                    }

                yield {'type': 'done', 'task_id': task_id}
                return
            raise

        # Post-process
        sql, fixes_applied = SQLPostProcessor.process_sql(sql)
        if fixes_applied:
            reasoning += f"\n\nAutomatic fixes applied: {', '.join(fixes_applied)}"

        # Validate
        yield emit('validate', 'Validating query', 'in_progress')
        is_valid, error_msg = await self.sql_validator.validate_sql(user, sql)

        if not is_valid and error_msg:
            yield emit('validate', 'Validating query', 'completed', 'Attempting correction...')
            yield emit('correct', 'Correcting query', 'in_progress')
            try:
                sql, reasoning = await self.sql_validator.correct_sql(
                    question=original_question,
                    failed_sql=sql,
                    error_message=error_msg,
                    ddls=schema_context["ddls"],
                    relationships=schema_context["relationships"],
                )
                is_valid, error_msg = await self.sql_validator.validate_sql(user, sql)
                if is_valid:
                    yield emit('correct', 'Correcting query', 'completed')
                else:
                    yield emit('correct', 'Correcting query', 'error', error_msg)
            except Exception as e:
                yield emit('correct', 'Correcting query', 'error', str(e))
        else:
            yield emit('validate', 'Validating query', 'completed')

        # Emit results
        if is_valid:
            yield {'type': 'sql', 'content': sql}
        else:
            yield {'type': 'error', 'message': error_msg or 'SQL validation failed'}

        yield {
            'type': 'result',
            'task_id': task_id,
            'sql': sql if is_valid else None,
            'reasoning': reasoning,
            'tables': schema_context["tables"],
            'is_valid': is_valid,
            'error': error_msg if not is_valid else None,
        }

        # Save to thread for conversation context
        if thread_id:
            await self.repository.add_message(
                thread_id=thread_id,
                role="assistant",
                question=original_question,
                sql=sql if is_valid else None,
                reasoning=reasoning,
                retrieved_tables=schema_context["tables"],
                error=error_msg if not is_valid else None,
                intent="TEXT_TO_SQL",
            )

    # -------------------------------------------------------------------------
    # Helper Methods
    # -------------------------------------------------------------------------

    async def _route_intent(
        self,
        intent: UserIntent,
        user: AuthenticatedUser,
        question: str,
        organization: str,
        ttyd_context: TTYDContext,
        conversation_history: List[Dict],
        max_tables: int,
        boost_product_ids: List[str],
    ) -> IntentHandlerResult:
        """Route to appropriate capability based on intent"""
        # Map UserIntent to IntentType
        intent_type = self._map_user_intent_to_intent_type(intent)

        # Find capability to handle this intent
        capability = await self.capability_registry.find_handler(
            context=ttyd_context,
            intent=intent_type,
            question=question,
        )

        if not capability:
            logger.warning(f"No capability found for {intent_type}, falling back to legacy handlers")
            # Fallback to legacy handlers for backwards compatibility
            return await self._legacy_route_intent(
                intent=intent,
                user=user,
                question=question,
                organization=organization,
                ttyd_context=ttyd_context,
                conversation_history=conversation_history,
                max_tables=max_tables,
                boost_product_ids=boost_product_ids,
            )

        # Execute capability
        logger.info(f"Routing to capability '{capability.name}' for intent {intent_type.value}")
        result = await capability.execute(
            context=ttyd_context,
            question=question,
            intent=intent_type,
        )

        # Convert CapabilityResult to IntentHandlerResult for backwards compatibility
        return IntentHandlerResult(
            handled=True,
            answer=result.answer,
            sql=result.sql,
            reasoning=result.reasoning,
            tables=result.retrieved_tables,
            is_valid=result.success,
            error=result.error,
        )

    async def _legacy_route_intent(
        self,
        intent: UserIntent,
        user: AuthenticatedUser,
        question: str,
        organization: str,
        ttyd_context: TTYDContext,
        conversation_history: List[Dict],
        max_tables: int,
        boost_product_ids: List[str],
    ) -> IntentHandlerResult:
        """Legacy intent routing - fallback for TEXT_TO_SQL when capability not found"""
        # All intents should now be handled by capabilities
        # This fallback only handles TEXT_TO_SQL for backwards compatibility
        return await self._handle_text_to_sql(
            user=user,
            question=question,
            organization=organization,
            ttyd_context=ttyd_context,
            conversation_history=conversation_history,
            max_tables=max_tables,
            boost_product_ids=boost_product_ids,
        )

    def _build_tile_context(self, ttyd_context: TTYDContext) -> Optional[Dict[str, Any]]:
        """Build tile context dict for intent classifier"""
        if not ttyd_context.tile:
            return None
        return {
            "tile_name": ttyd_context.tile.tile_name,
            "product_name": ttyd_context.tile.product_name,
            "metrics": ttyd_context.tile.metrics or [],
        }

    def _build_dashboard_context(self, ttyd_context: TTYDContext) -> Optional[Dict[str, str]]:
        """Build dashboard context dict for intent classifier"""
        if not ttyd_context.dashboard:
            return None
        return {"dashboard_name": ttyd_context.dashboard.dashboard_name}

    async def _save_to_thread(
        self,
        thread_id: int,
        question: str,
        result: IntentHandlerResult,
    ):
        """Save result to conversation thread"""
        await self.repository.add_message(
            thread_id=thread_id,
            role="assistant",
            question=question,
            sql=result.sql,
            reasoning=result.reasoning or result.answer,
            retrieved_tables=result.tables,
            error=result.error,
            answer_content=result.answer,
            answer_status="FINISHED" if result.answer else None,
        )

    async def execute_sql(
        self,
        user: AuthenticatedUser,
        sql: str,
        limit: Optional[int] = None
    ) -> str:
        """Execute SQL via NATS, returns task_id for polling"""
        sanitized_sql = sql.rstrip(";")
        if limit:
            sanitized_sql = f"{sanitized_sql} LIMIT {limit}"

        def parse_callback(response):
            return response.data

        task = await self.nats_service.execute_query_task(
            user=user, sql_query=sanitized_sql, callback=parse_callback
        )
        return task.task_id
