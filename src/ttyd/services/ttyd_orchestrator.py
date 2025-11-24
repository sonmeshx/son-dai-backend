"""TTYD Orchestrator - Main service that coordinates all TTYD operations"""
import logging
from typing import Optional, Dict, Any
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
from src.ttyd.services.answer_generator import AnswerGenerator
from src.ttyd.services.intent_classifier import IntentClassifier, UserIntent
from src.ttyd.services.local_trino_validator import LocalTrinoValidator
from src.ttyd.services.schema_assistant import SchemaAssistant
from src.ttyd.services.sql_post_processor import SQLPostProcessor
from src.config import config
from src.ttyd.models.requests import AskRequest
from src.ttyd.models.responses import AskResponse, TaskStatus
from src.ttyd.models.mdl import MDL

logger = logging.getLogger(__name__)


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
        self.answer_generator = AnswerGenerator(openai_client)
        self.intent_classifier = IntentClassifier(openai_client)
        self.schema_assistant = SchemaAssistant(openai_client)

    async def ensure_mdl_indexed(self, user: AuthenticatedUser, organization: str, force_rebuild: bool = False):
        """Ensure MDL is generated and indexed for organization"""
        # Check if MDL exists and is indexed
        mdl_storage = await self.repository.get_mdl_storage(organization)

        if mdl_storage and mdl_storage.indexed_at and not force_rebuild:
            logger.info(f"MDL already indexed for {organization}")

            # Ensure Trino schema is also initialized
            if not self.local_trino_validator.schema_initialized:
                logger.info(f"Trino schema not initialized, initializing from existing MDL")
                mdl = MDL.model_validate(mdl_storage.mdl_json)
                schema_initialized = self.local_trino_validator.initialize_schema(mdl.models)
                if schema_initialized:
                    logger.info(f"Local Trino schema initialized successfully")
                else:
                    logger.warning(f"Failed to initialize local Trino schema, SQL validation will be limited")
            else:
                logger.info(f"Trino schema already initialized")

            return

        if force_rebuild:
            logger.info(f"Force rebuilding MDL for {organization}...")
        else:
            logger.info(f"MDL not indexed for {organization}, generating...")

        # Generate MDL from Foundation
        mdl = await self.mdl_generator.generate_mdl(user, organization)

        # Save MDL to database
        await self.repository.save_mdl(organization, mdl)

        # Index into vector database
        await self.vector_indexer.index_mdl(mdl, organization)

        # Initialize local Trino schema for SQL validation
        logger.info(f"Initializing local Trino schema for SQL validation")
        schema_initialized = self.local_trino_validator.initialize_schema(mdl.models)
        if schema_initialized:
            logger.info(f"Local Trino schema initialized successfully")
        else:
            logger.warning(f"Failed to initialize local Trino schema, SQL validation will be limited")

        # Mark as indexed
        await self.repository.mark_mdl_indexed(organization)

        logger.info(f"MDL generated and indexed for {organization}")

    async def upload_mdl(self, organization: str, mdl_json: Dict[str, Any]):
        """Upload and index MDL from JSON"""
        logger.info(f"Uploading MDL for organization: {organization}")

        # Parse JSON to MDL object
        mdl = MDL.model_validate(mdl_json)

        # Save MDL to database
        await self.repository.save_mdl(organization, mdl)

        # Index into vector database
        await self.vector_indexer.index_mdl(mdl, organization)

        # Mark as indexed
        await self.repository.mark_mdl_indexed(organization)

        logger.info(f"MDL uploaded and indexed for {organization}")

    async def ask_question(
        self, user: AuthenticatedUser, organization: str, request: AskRequest
    ) -> AskResponse:
        """
        Process natural language question and generate SQL

        Flow:
        1. Ensure MDL is indexed
        2. Retrieve relevant schema via vector search
        3. Generate SQL using LLM
        4. Validate SQL via NATS dry-run
        5. If validation fails, attempt correction once
        6. Save to conversation thread
        7. Return response
        """
        task_id = str(uuid4())

        try:
            # Ensure MDL is indexed
            await self.ensure_mdl_indexed(user, organization)

            # Get conversation history if thread_id provided
            conversation_history = []
            if request.thread_id:
                conversation_history = await self.repository.get_conversation_history(
                    request.thread_id, limit=5
                )

            # Step 1: Classify intent and rephrase question (WrenAI-style)
            logger.info(f"Classifying intent for: {request.question}")
            intent_result = await self.intent_classifier.classify_intent(
                question=request.question,
                conversation_history=conversation_history,
            )

            logger.info(f"Intent: {intent_result.intent}, Rephrased: {intent_result.rephrased_question}")

            # Handle non-SQL intents
            if intent_result.intent == UserIntent.MISLEADING_QUERY:
                logger.info(f"Misleading query detected, returning error")
                return AskResponse(
                    task_id=task_id,
                    sql=None,
                    reasoning=f"This question is not related to data queries: {intent_result.reasoning}",
                    retrieved_tables=[],
                    status=TaskStatus.FAILED,
                    error="Question is not a valid data query",
                )

            if intent_result.intent == UserIntent.GENERAL:
                logger.info(f"General question detected, using schema assistant")

                # Retrieve relevant schema for context
                schema_context = await self.schema_retriever.retrieve_relevant_schema(
                    question=intent_result.rephrased_question,
                    organization=organization,
                    conversation_history=conversation_history,
                    max_tables=request.max_tables,
                )

                # Generate natural language answer using schema assistant
                answer = await self.schema_assistant.answer_general_question(
                    question=intent_result.rephrased_question,
                    schema_context=schema_context,
                )

                # Save to conversation thread if thread_id provided
                if request.thread_id:
                    await self.repository.add_message(
                        thread_id=request.thread_id,
                        role="assistant",
                        question=request.question,
                        sql=None,
                        reasoning=f"General schema question: {answer}",
                        retrieved_tables=schema_context["tables"],
                        error=None,
                    )

                return AskResponse(
                    task_id=task_id,
                    sql=None,
                    reasoning=answer,  # Natural language explanation
                    retrieved_tables=schema_context["tables"],
                    status=TaskStatus.COMPLETED,
                    error=None,
                )

            # Use rephrased question for retrieval and SQL generation
            working_question = intent_result.rephrased_question

            # Step 2: Retrieve relevant schema using rephrased question
            logger.info(f"Retrieving relevant schema for: {working_question}")
            schema_context = await self.schema_retriever.retrieve_relevant_schema(
                question=working_question,
                organization=organization,
                conversation_history=conversation_history,
                max_tables=request.max_tables,
            )

            # Step 3: Generate reasoning plan (WrenAI two-step approach - step 1)
            logger.info(f"Generating reasoning plan for: {working_question}")
            reasoning_plan = await self.sql_reasoning_generator.generate_reasoning(
                question=working_question,
                ddls=schema_context["ddls"],
                relationships=schema_context["relationships"],
                metadata=schema_context["metadata"],
                conversation_history=conversation_history,
            )

            # Step 4: Generate SQL using reasoning plan (WrenAI two-step approach - step 2)
            logger.info(f"Generating SQL from reasoning plan for: {working_question}")
            sql, reasoning = await self.sql_generator.generate_sql(
                question=working_question,
                ddls=schema_context["ddls"],
                relationships=schema_context["relationships"],
                metadata=schema_context["metadata"],
                reasoning_plan=reasoning_plan,
                conversation_history=conversation_history,
            )

            # Step 4.5: Post-process SQL to fix common errors
            logger.info(f"Post-processing SQL to fix common errors")
            sql, fixes_applied = SQLPostProcessor.process_sql(sql)
            if fixes_applied:
                logger.info(f"Applied automatic fixes: {fixes_applied}")
                reasoning += f"\n\nAutomatic fixes applied: {', '.join(fixes_applied)}"

            # Validate SQL
            logger.info(f"Validating generated SQL")
            is_valid, error_msg = await self.sql_validator.validate_sql(user, sql)

            if is_valid:
                logger.info(f"SQL validation successful")
            else:
                logger.warning(f"SQL validation failed: {error_msg}")

            # If validation failed, attempt correction
            if not is_valid and error_msg:
                logger.info(f"Attempting SQL correction for error: {error_msg}")
                try:
                    sql, reasoning = await self.sql_validator.correct_sql(
                        question=request.question,
                        failed_sql=sql,
                        error_message=error_msg,
                        ddls=schema_context["ddls"],
                        relationships=schema_context["relationships"],
                    )

                    # Re-validate
                    is_valid, error_msg = await self.sql_validator.validate_sql(user, sql)

                    if is_valid:
                        logger.info(f"SQL correction successful")
                    else:
                        logger.warning(f"SQL correction failed, still invalid: {error_msg}")

                except Exception as correction_error:
                    logger.error(f"SQL correction threw exception: {correction_error}")
                    # Keep original SQL and error message

            # Save to conversation thread if thread_id provided
            if request.thread_id:
                await self.repository.add_message(
                    thread_id=request.thread_id,
                    role="assistant",
                    question=request.question,
                    sql=sql if is_valid else None,
                    reasoning=reasoning,
                    retrieved_tables=schema_context["tables"],
                    error=error_msg if not is_valid else None,
                )

            # Build response
            logger.info(f"Successfully processed question: {request.question} (valid={is_valid})")
            return AskResponse(
                task_id=task_id,
                sql=sql if is_valid else None,
                reasoning=reasoning,
                retrieved_tables=schema_context["tables"],
                status=TaskStatus.COMPLETED if is_valid else TaskStatus.FAILED,
                error=error_msg if not is_valid else None,
            )

        except Exception as e:
            logger.error(f"Error in ask_question: {e}", exc_info=True)
            return AskResponse(
                task_id=task_id,
                status=TaskStatus.FAILED,
                error=str(e),
            )

    async def execute_sql(
        self, user: AuthenticatedUser, sql: str, limit: Optional[int] = None
    ) -> str:
        """
        Execute SQL via NATS

        Returns task_id for polling
        """
        # Sanitize SQL
        sanitized_sql = sql.rstrip(";")
        if limit:
            sanitized_sql = f"{sanitized_sql} LIMIT {limit}"

        # Execute via NATS
        def parse_callback(response):
            return response.data

        task = await self.nats_service.execute_query_task(
            user=user, sql_query=sanitized_sql, callback=parse_callback
        )

        return task.task_id
