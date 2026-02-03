"""TTYD REST API Endpoints"""
import asyncio
import logging
import json
import os
import tempfile
from typing import Union

# Fix for Alpine Linux tempfile issue with qdrant-client/portalocker
# Use /app/tmp which is created in Dockerfile
_tmp_dir = '/app/tmp'
os.environ['TMPDIR'] = _tmp_dir
tempfile.tempdir = _tmp_dir

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form, Response
from fastapi.responses import StreamingResponse
from qdrant_client import QdrantClient
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.sql_users import AuthenticatedUser
from src.models.sql_task_registry import TaskResponse
from src.models.sql_metric_value import MetricValue
from src.sources.nats import NATSService
from src.sources.nats.singleton import get_nats_client
from src.db.database import get_async_session, get_async_session_context
from src.utils.auth import get_current_user
from src.services.service_tasks import TasksService
from src.config import config
from src.ttyd.models.requests import (
    AskRequest,
    ExecuteRequest,
    IndexMDLRequest,
    CreateThreadRequest,
    CreateMessageRequest,
    InstantRecommendationsRequest,
    SubmitFeedbackRequest,
)
from src.ttyd.models.responses import (
    ExecuteResponse,
    TaskStatus,
    ThreadResponse,
    ThreadListResponse,
    ThreadDetailResponse,
    MessageResponse,
    MessageListResponse,
    CreateMessageResponse,
    PreviewDataResponse,
    NativeSqlResponse,
    SuggestedQuestionsResponse,
    RecommendationsResponse,
    FeedbackResponse,
)
from src.ttyd.services.ttyd_orchestrator import TTYDOrchestrator
from src.ttyd.services.answer_generator import AnswerGenerator
from src.ttyd.services.result_summarizer import ResultSummarizer
from src.ttyd.services.question_generator import QuestionGenerator
from src.ttyd.database.repository import TTYDRepository

router = APIRouter(prefix="/ttyd", tags=["ttyd"])
logger = logging.getLogger(__name__)

# Semaphore to limit concurrent streaming requests
# This prevents connection pool exhaustion when many requests arrive simultaneously
# Adjust based on pool size: pool_max (100) / connections_per_request (~2-3) ≈ 30-40
MAX_CONCURRENT_STREAMS = 30
_streaming_semaphore = asyncio.Semaphore(MAX_CONCURRENT_STREAMS)


async def get_nats_service(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> NATSService:
    """Dependency to get NATS service instance.

    Note: Session is not passed here to avoid holding DB connections during
    long-running streaming requests. Task polling uses get_async_session_context()
    for short-lived sessions instead.
    """
    access_token = current_user.access_token
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token is required",
        )
    nats_client = await get_nats_client()
    return NATSService(nats_client)


def get_qdrant_client() -> QdrantClient:
    """Dependency to get Qdrant client"""
    return QdrantClient(
        host=config.qdrant_host,
        port=config.qdrant_port,
        prefer_grpc=False,  # Use HTTP to avoid local storage dependencies
    )


def get_openai_client() -> AsyncOpenAI:
    """Dependency to get OpenAI client (supports Azure OpenAI)"""
    # If Azure OpenAI endpoint is configured, use Azure OpenAI
    if config.azure_openai_endpoint:
        from openai import AsyncAzureOpenAI
        return AsyncAzureOpenAI(
            api_key=config.openai_api_key,
            api_version=config.azure_openai_api_version,
            azure_endpoint=config.azure_openai_endpoint,
        )
    # Otherwise use standard OpenAI
    return AsyncOpenAI(api_key=config.openai_api_key)


async def get_ttyd_orchestrator(
    nats_service: NATSService = Depends(get_nats_service),
    qdrant_client: QdrantClient = Depends(get_qdrant_client),
    openai_client: AsyncOpenAI = Depends(get_openai_client),
) -> TTYDOrchestrator:
    """Dependency to get TTYD orchestrator.

    Note: Session is not injected here to avoid holding DB connections during
    long-running streaming requests. The orchestrator creates short-lived sessions
    internally via get_async_session_context().
    """
    return TTYDOrchestrator(nats_service, qdrant_client, openai_client)


@router.post("/execute", response_model=ExecuteResponse)
async def execute_sql(
    request: ExecuteRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: TTYDOrchestrator = Depends(get_ttyd_orchestrator),
) -> ExecuteResponse:
    """
    Execute SQL query via NATS

    This ensures all SQL execution goes through the compliant path:
    DAI Backend → NATS → Foundation → Trino

    Returns task_id for polling via /ttyd/task/{task_id}
    """
    try:
        task_id = await orchestrator.execute_sql(
            user=current_user, sql=request.sql, limit=request.limit
        )

        return ExecuteResponse(task_id=task_id, status=TaskStatus.PENDING)

    except Exception as e:
        logger.error(f"Error executing SQL: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error executing SQL: {str(e)}",
        )


@router.get("/task/{task_id}", response_model=Union[TaskResponse, MetricValue])
async def get_task_result(
    task_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> Union[TaskResponse, MetricValue]:
    """
    Get the result of a SQL execution task

    Poll this endpoint to check if the SQL query has completed
    """
    try:
        tasks_service = TasksService(session)
        result = await tasks_service.get_task_result(current_user, task_id)

        if not result:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Task {task_id} not found",
            )

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting task result: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving task result: {str(e)}",
        )


@router.post("/answer/stream")
async def stream_answer_from_question(
    request: AskRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: TTYDOrchestrator = Depends(get_ttyd_orchestrator),
    openai_client: AsyncOpenAI = Depends(get_openai_client),
):
    """
    Complete pipeline: Question → Thinking → SQL → Execution → Answer (Streamed)

    This endpoint handles the full flow with real-time progress updates:
    1. Classify intent (with thinking step)
    2. Retrieve relevant schema (with thinking step)
    3. Generate reasoning plan (with thinking step)
    4. Generate and validate SQL (with thinking step)
    5. Execute SQL via NATS (with thinking step)
    6. Stream natural language answer from results

    Request Body:
    - question: User's natural language question
    - organization: Organization context
    - max_tables: Max tables to retrieve (optional)
    - thread_id: Conversation thread ID (optional)
    - user_message_id: Existing user message ID to update (optional)

    Returns: Server-Sent Events (SSE) stream with:
    - thinking: Step-by-step progress with status (pending/in_progress/completed/error)
    - reasoning: Generated reasoning/plan
    - sql: Generated SQL query
    - tables: Retrieved table names
    - answer: Streamed answer tokens
    - user_message: Created/updated user message info
    - done: Completion signal
    - error: Error messages
    """
    organization = config.foundation_organization

    async def generate_stream():
        sql_query = None
        reasoning_content = None
        tables_content = None
        answer_content = None
        intent_value = None
        result_summary = None
        validation_task_id = None

        # Acquire semaphore to limit concurrent streams and prevent pool exhaustion
        async with _streaming_semaphore:
            try:
                user_message_id = request.user_message_id

                # Idempotency: Check if question was already answered
                if request.thread_id:
                    async with get_async_session_context() as check_session:
                        repository = TTYDRepository(check_session)

                        # Check for existing answer
                        if await repository.is_question_answered(request.thread_id, request.question):
                            existing = await repository.find_assistant_message_for_question(
                                thread_id=request.thread_id,
                                question=request.question,
                            )
                            if existing and existing.answer_status == "FINISHED":
                                logger.info(f"Returning existing answer for question in thread {request.thread_id}")
                                if existing.reasoning:
                                    yield f"data: {json.dumps({'type': 'reasoning', 'content': existing.reasoning})}\n\n"
                                if existing.sql:
                                    yield f"data: {json.dumps({'type': 'sql', 'content': existing.sql})}\n\n"
                                if existing.retrieved_tables:
                                    yield f"data: {json.dumps({'type': 'tables', 'content': existing.retrieved_tables})}\n\n"
                                if existing.answer_content:
                                    yield f"data: {json.dumps({'type': 'answer', 'content': existing.answer_content})}\n\n"
                                yield f"data: {json.dumps({'type': 'done'})}\n\n"
                                return

                        # Idempotent user message creation with context
                        if not user_message_id:
                            user_msg, created = await repository.find_or_create_user_message(
                                thread_id=request.thread_id,
                                question=request.question,
                                dashboard_id=request.dashboard_id,
                                tile_id=request.tile_id,
                                scope=request.scope.value if request.scope else None,
                            )
                            user_message_id = user_msg.id
                            action = 'created' if created else 'existing'
                            yield f"data: {json.dumps({'type': 'user_message', 'id': user_message_id, 'action': action})}\n\n"

                # Phase 1: Stream thinking steps from orchestrator
                async for event in orchestrator.ask_question_streaming(
                    user=current_user, organization=organization, request=request
                ):
                    # Forward all events to client
                    yield f"data: {json.dumps(event)}\n\n"

                    # Capture intent for saving
                    if event.get('type') == 'intent':
                        intent_value = event.get('intent')
                        # Update user message with intent and context after classification
                        if request.thread_id and user_message_id:
                            async with get_async_session_context() as msg_session:
                                repository = TTYDRepository(msg_session)
                                await repository.update_message(
                                    message_id=user_message_id,
                                    intent=intent_value,
                                    dashboard_id=request.dashboard_id,
                                    tile_id=request.tile_id,
                                    scope=request.scope.value if request.scope else None,
                                )

                    # Capture data for later phases
                    if event.get('type') == 'sql':
                        sql_query = event.get('content')
                    elif event.get('type') == 'reasoning':
                        reasoning_content = event.get('content')
                    elif event.get('type') == 'tables':
                        tables_content = event.get('content')
                    elif event.get('type') == 'answer':
                        # Capture answer content (for non-SQL intents, this is the full answer)
                        if answer_content is None:
                            answer_content = event.get('content', '')
                        else:
                            answer_content += event.get('content', '')
                    elif event.get('type') == 'result':
                        sql_query = event.get('sql')
                        reasoning_content = event.get('reasoning')
                        tables_content = event.get('tables')
                        validation_task_id = event.get('validation_task_id')
                    elif event.get('type') == 'result_summary':
                        result_summary = event.get('content')
                    elif event.get('type') == 'done':
                        # Save assistant message for ALL intent types (consolidated save point)
                        if request.thread_id and answer_content:
                            async with get_async_session_context() as save_session:
                                repository = TTYDRepository(save_session)
                                await repository.add_message(
                                    thread_id=request.thread_id,
                                    role="assistant",
                                    question=request.question,
                                    sql=sql_query,
                                    reasoning=reasoning_content,
                                    retrieved_tables=tables_content,
                                    answer_content=answer_content,
                                    answer_status="FINISHED",
                                    result_summary=result_summary,
                                    intent=intent_value,
                                    dashboard_id=request.dashboard_id,
                                    tile_id=request.tile_id,
                                    scope=request.scope.value if request.scope else None,
                                )
                            logger.info(f"Saved assistant message for intent {intent_value} to thread {request.thread_id}")
                        return
                    elif event.get('type') == 'error':
                        # Error occurred, stream ends
                        return

                # Phase 2: Execute SQL if we have one
                if not sql_query:
                    yield f"data: {json.dumps({'type': 'done'})}\n\n"
                    return

                # Emit execution thinking step
                yield f"data: {json.dumps({'type': 'thinking', 'step_id': 'execute', 'label': 'Running query', 'status': 'in_progress'})}\n\n"

                # Reuse validation task result if available (validation already executed the query)
                if validation_task_id:
                    task_id = validation_task_id
                    logger.info(f"Reusing validation task result: {task_id}")
                else:
                    task_id = await orchestrator.execute_sql(user=current_user, sql=sql_query)

                # Phase 3: Poll for results using short-lived sessions
                # IMPORTANT: We use get_async_session_context() to get a fresh session for each poll
                # This prevents connection pool exhaustion during the 60-second polling window
                max_polls = 60
                poll_count = 0
                result = None

                while poll_count < max_polls:
                    await asyncio.sleep(1)
                    poll_count += 1

                    # Use a short-lived session for each poll to avoid holding connections
                    async with get_async_session_context() as poll_session:
                        tasks_service = TasksService(poll_session)
                        result = await tasks_service.get_task_result(current_user, task_id)

                    if not result:
                        continue

                    # Check if completed (result is MetricValue)
                    if isinstance(result, MetricValue):
                        yield f"data: {json.dumps({'type': 'thinking', 'step_id': 'execute', 'label': 'Running query', 'status': 'completed'})}\n\n"

                        result_data = result.value
                        rows = result_data.get("rows", []) if result_data else []

                        # Phase 4: Generate result summary for follow-up context (in background)
                        result_summary = None
                        if rows and request.thread_id:
                            try:
                                result_summarizer = ResultSummarizer(openai_client)
                                result_summary = await result_summarizer.summarize_results(
                                    question=request.question,
                                    sql=sql_query,
                                    data=rows,
                                )
                                logger.info(f"Generated result summary for thread {request.thread_id}")
                            except Exception as e:
                                logger.warning(f"Failed to generate result summary: {e}")

                        # Phase 5: Stream answer generation
                        yield f"data: {json.dumps({'type': 'thinking', 'step_id': 'answer', 'label': 'Generating answer', 'status': 'in_progress'})}\n\n"

                        answer_generator = AnswerGenerator(openai_client)
                        answer_chunks = []

                        async for chunk in answer_generator.generate_answer_streaming(
                            question=request.question,
                            sql=sql_query,
                            result_data=result_data,
                        ):
                            answer_chunks.append(chunk)
                            yield f"data: {json.dumps({'type': 'answer', 'content': chunk})}\n\n"

                        # Save to thread with result summary - use short-lived session
                        if request.thread_id:
                            async with get_async_session_context() as save_session:
                                repository = TTYDRepository(save_session)
                                full_answer = "".join(answer_chunks)
                                await repository.add_message(
                                    thread_id=request.thread_id,
                                    role="assistant",
                                    question=request.question,
                                    sql=sql_query,
                                    reasoning=reasoning_content,
                                    retrieved_tables=tables_content,
                                    answer_content=full_answer,
                                    answer_status="FINISHED",
                                    result_summary=result_summary,
                                    intent=intent_value or "TEXT_TO_SQL",
                                    dashboard_id=request.dashboard_id,
                                    tile_id=request.tile_id,
                                    scope=request.scope.value if request.scope else None,
                                )
                            logger.info(f"Saved message with result_summary to thread {request.thread_id}")

                        yield f"data: {json.dumps({'type': 'thinking', 'step_id': 'answer', 'label': 'Generating answer', 'status': 'completed'})}\n\n"
                        yield f"data: {json.dumps({'type': 'done'})}\n\n"
                        return

                    # Check if failed
                    if isinstance(result, TaskResponse):
                        if result.status.value == "FAILED":
                            yield f"data: {json.dumps({'type': 'thinking', 'step_id': 'execute', 'label': 'Running query', 'status': 'error', 'content': result.error_message})}\n\n"
                            yield f"data: {json.dumps({'type': 'error', 'message': result.error_message or 'Query execution failed', 'sql': sql_query})}\n\n"
                            return

                # Timeout
                yield f"data: {json.dumps({'type': 'thinking', 'step_id': 'execute', 'label': 'Running query', 'status': 'error', 'content': 'Timeout'})}\n\n"
                yield f"data: {json.dumps({'type': 'error', 'message': 'Query execution timed out', 'sql': sql_query})}\n\n"

            except Exception as e:
                logger.error(f"Error in answer stream: {e}", exc_info=True)
                yield f"data: {json.dumps({'type': 'error', 'message': str(e), 'error_type': type(e).__name__})}\n\n"

    return StreamingResponse(
        generate_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


@router.post("/index-mdl", status_code=status.HTTP_202_ACCEPTED)
async def index_mdl(
    request: IndexMDLRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: TTYDOrchestrator = Depends(get_ttyd_orchestrator),
):
    """
    Generate and index MDL from Foundation data products

    This is typically a one-time setup operation or run when schema changes.
    The operation runs asynchronously.
    """
    try:
        await orchestrator.ensure_mdl_indexed(
            current_user, request.organization, force_rebuild=request.force_rebuild
        )

        return {
            "message": f"MDL indexed for organization: {request.organization}",
            "status": "completed",
        }

    except Exception as e:
        logger.error(f"Error indexing MDL: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error indexing MDL: {str(e)}",
        )


@router.post("/upload-mdl", status_code=status.HTTP_202_ACCEPTED)
async def upload_mdl(
    organization: str = Form(..., description="Organization identifier", examples=["meshx"]),
    file: UploadFile = File(..., description="MDL JSON file"),
    current_user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: TTYDOrchestrator = Depends(get_ttyd_orchestrator),
):
    """
    Upload and index MDL from a JSON file

    This endpoint allows you to upload a pre-downloaded MDL JSON file
    instead of fetching from Foundation. Useful for faster re-indexing.

    - **organization**: Organization identifier
    - **file**: MDL JSON file (.json)
    """
    if not file.filename.endswith(".json"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File must be a JSON file (.json)",
        )

    try:
        content = await file.read()
        mdl_json = json.loads(content)
    except json.JSONDecodeError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid JSON file: {str(e)}",
        )

    try:
        await orchestrator.upload_mdl(organization, mdl_json)

        return {
            "message": f"MDL uploaded and indexed for organization: {organization}",
            "status": "completed",
        }

    except Exception as e:
        logger.error(f"Error uploading MDL: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error uploading MDL: {str(e)}",
        )


@router.post("/index-dashboards", status_code=status.HTTP_202_ACCEPTED)
async def index_dashboards(
    current_user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: TTYDOrchestrator = Depends(get_ttyd_orchestrator),
):
    """
    Index dashboard and tile metadata for RAG-based context search

    This indexes all dashboards and tiles in the organization into Qdrant,
    enabling semantic search for context-aware questions like:
    - "What dashboards show revenue metrics?"
    - "Which tiles have shipping data?"
    - "Tell me about the Aviation Cargo dashboard"

    Run this after creating or updating dashboards/tiles.
    """
    try:
        organization = config.foundation_organization
        await orchestrator.dashboard_tile_indexer.index_organization(organization)

        return {
            "message": f"Dashboard/tile metadata indexed for organization: {organization}",
            "status": "completed",
        }

    except Exception as e:
        logger.error(f"Error indexing dashboards: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error indexing dashboards: {str(e)}",
        )


@router.post("/index-dashboard/{dashboard_id}", status_code=status.HTTP_202_ACCEPTED)
async def index_single_dashboard(
    dashboard_id: int,
    current_user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: TTYDOrchestrator = Depends(get_ttyd_orchestrator),
):
    """
    Re-index a single dashboard and its tiles

    Use this after updating a specific dashboard to refresh its metadata
    in the vector store without re-indexing everything.
    """
    try:
        organization = config.foundation_organization
        await orchestrator.dashboard_tile_indexer.index_single_dashboard(
            dashboard_id, organization
        )

        return {
            "message": f"Dashboard {dashboard_id} re-indexed",
            "status": "completed",
        }

    except Exception as e:
        logger.error(f"Error indexing dashboard: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error indexing dashboard: {str(e)}",
        )


@router.get("/export-mdl")
async def export_mdl(
    organization: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
):
    """
    Export MDL as JSON

    Download the current MDL for an organization as JSON.
    This can be used for backup or to upload later via /upload-mdl.
    """
    try:
        repository = TTYDRepository(session)
        mdl_storage = await repository.get_mdl_storage(organization)

        if not mdl_storage:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"MDL not found for organization: {organization}",
            )

        return mdl_storage.mdl_json

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error exporting MDL: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error exporting MDL: {str(e)}",
        )


@router.get("/threads", response_model=ThreadListResponse)
async def list_threads(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    limit: int = 20,
) -> ThreadListResponse:
    """List user's conversation threads"""
    try:
        repository = TTYDRepository(session)
        threads = await repository.get_user_threads(current_user.id, limit=limit)

        return ThreadListResponse(threads=threads)

    except Exception as e:
        logger.error(f"Error listing threads: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error listing threads: {str(e)}",
        )


@router.get("/threads/{thread_id}/messages", response_model=MessageListResponse)
async def get_thread_messages(
    thread_id: int,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    limit: int = 50,
) -> MessageListResponse:
    """Get messages for a conversation thread"""
    try:
        repository = TTYDRepository(session)

        # Verify thread belongs to user
        thread = await repository.get_thread(thread_id)
        if not thread or thread.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Thread {thread_id} not found",
            )

        messages = await repository.get_thread_messages(thread_id, limit=limit)

        return MessageListResponse(messages=messages)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting thread messages: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving messages: {str(e)}",
        )


@router.post("/threads", status_code=status.HTTP_201_CREATED, response_model=ThreadResponse)
async def create_thread(
    request: CreateThreadRequest = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> ThreadResponse:
    """Create a new conversation thread"""
    try:
        repository = TTYDRepository(session)
        organization = config.foundation_organization

        title = request.title if request else None
        thread = await repository.create_thread(
            user_id=current_user.id, organization=organization, title=title
        )

        return ThreadResponse.model_validate(thread)

    except Exception as e:
        logger.error(f"Error creating thread: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error creating thread: {str(e)}",
        )

@router.delete("/threads/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_thread(
    thread_id: int,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
):
    """Delete a conversation thread"""
    try:
        repository = TTYDRepository(session)

        # Verify thread belongs to user
        thread = await repository.get_thread(thread_id)
        if not thread or thread.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Thread {thread_id} not found",
            )

        await repository.delete_thread(thread_id)
        return None

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting thread: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error deleting thread: {str(e)}",
        )


@router.patch("/threads/{thread_id}", response_model=ThreadResponse)
async def update_thread(
    thread_id: int,
    title: str = None,
    summary: str = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> ThreadResponse:
    """Update a conversation thread (title/summary)"""
    try:
        repository = TTYDRepository(session)

        # Verify thread belongs to user
        thread = await repository.get_thread(thread_id)
        if not thread or thread.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Thread {thread_id} not found",
            )

        updated_thread = await repository.update_thread(
            thread_id, title=title, summary=summary
        )
        return ThreadResponse.model_validate(updated_thread)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating thread: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error updating thread: {str(e)}",
        )


@router.post("/threads/{thread_id}/messages", response_model=CreateMessageResponse)
async def create_thread_message(
    thread_id: int,
    request: CreateMessageRequest,
    response: Response,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> CreateMessageResponse:
    """Add a message to a conversation thread (idempotent).

    If a user message with the same question already exists in the thread,
    returns the existing message with 200 OK instead of creating a duplicate.
    New messages return 201 Created.
    """
    try:
        repository = TTYDRepository(session)

        # Verify thread belongs to user
        thread = await repository.get_thread(thread_id)
        if not thread or thread.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Thread {thread_id} not found",
            )

        # Idempotent: find or create user message with context
        scope_value = request.scope.value if request.scope else None
        user_message, created = await repository.find_or_create_user_message(
            thread_id=thread_id,
            question=request.question,
            dashboard_id=request.dashboard_id,
            tile_id=request.tile_id,
            scope=scope_value,
        )

        # Set status code based on whether message was created or found
        response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK

        # If we have assistant response data, add assistant message too
        if request.sql or request.reasoning or request.data or request.error or request.answer_content:
            assistant_message = await repository.add_message(
                thread_id=thread_id,
                role="assistant",
                question=request.question,
                sql=request.sql,
                reasoning=request.reasoning,
                data=request.data,
                retrieved_tables=request.retrieved_tables,
                error=request.error,
                answer_content=request.answer_content,
                answer_status="FINISHED" if request.answer_content else None,
                dashboard_id=request.dashboard_id,
                tile_id=request.tile_id,
                scope=scope_value,
            )
            return CreateMessageResponse(
                user_message=MessageResponse.model_validate(user_message),
                assistant_message=MessageResponse.model_validate(assistant_message),
            )

        # Check if there's already an assistant response for this question
        existing_assistant = await repository.find_assistant_message_for_question(
            thread_id=thread_id,
            question=request.question,
        )
        if existing_assistant:
            return CreateMessageResponse(
                user_message=MessageResponse.model_validate(user_message),
                assistant_message=MessageResponse.model_validate(existing_assistant),
            )

        return CreateMessageResponse(user_message=MessageResponse.model_validate(user_message))

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating message: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error creating message: {str(e)}",
        )


@router.get("/threads/{thread_id}", response_model=ThreadDetailResponse)
async def get_thread(
    thread_id: int,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> ThreadDetailResponse:
    """Get a single thread with its messages"""
    try:
        repository = TTYDRepository(session)

        # Verify thread belongs to user
        thread = await repository.get_thread(thread_id)
        if not thread or thread.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Thread {thread_id} not found",
            )

        messages = await repository.get_thread_messages(thread_id)

        return ThreadDetailResponse(
            id=thread.id,
            title=thread.title,
            summary=thread.summary,
            created_at=thread.created_at,
            updated_at=thread.updated_at,
            messages=messages,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting thread: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving thread: {str(e)}",
        )


@router.get("/threads/{thread_id}/messages/{message_id}", response_model=MessageResponse)
async def get_thread_message(
    thread_id: int,
    message_id: int,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> MessageResponse:
    """Get a single message by ID"""
    try:
        repository = TTYDRepository(session)

        # Verify thread belongs to user
        thread = await repository.get_thread(thread_id)
        if not thread or thread.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Thread {thread_id} not found",
            )

        message = await repository.get_message(message_id)
        if not message or message.thread_id != thread_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Message {message_id} not found",
            )

        return MessageResponse.model_validate(message)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting message: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving message: {str(e)}",
        )


@router.post("/threads/{thread_id}/messages/{message_id}/preview", response_model=PreviewDataResponse)
async def preview_message_data(
    thread_id: int,
    message_id: int,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> PreviewDataResponse:
    """
    Re-execute the SQL from a message and return preview data.

    This is equivalent to the GraphQL previewData mutation.
    Returns the query results with columns and data.
    """
    try:
        # Use short-lived session for initial validation to avoid holding connections
        # during the 30-second polling window
        async with get_async_session_context() as session:
            repository = TTYDRepository(session)

            # Verify thread belongs to user
            thread = await repository.get_thread(thread_id)
            if not thread or thread.user_id != current_user.id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Thread {thread_id} not found",
                )

            message = await repository.get_message(message_id)
            if not message or message.thread_id != thread_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Message {message_id} not found",
                )

            if not message.sql:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Message has no SQL to execute",
                )

            # Capture SQL before session closes
            sql_to_execute = message.sql

        # Execute the SQL - create NATS service without session dependency
        # since execute_query_task doesn't need it
        nats_client = await get_nats_client()
        nats_service = NATSService(nats_client, session=None)

        def parse_callback(response):
            return response.data

        task = await nats_service.execute_query_task(
            user=current_user,
            sql_query=sql_to_execute,
            callback=parse_callback,
        )

        # Poll for results (with timeout) using short-lived sessions
        max_polls = 30
        poll_count = 0

        while poll_count < max_polls:
            await asyncio.sleep(1)
            poll_count += 1

            # Use short-lived session for each poll to avoid holding connections
            async with get_async_session_context() as poll_session:
                tasks_service = TasksService(poll_session)
                result = await tasks_service.get_task_result(current_user, task.task_id)

            if result:
                if isinstance(result, MetricValue):
                    return PreviewDataResponse(
                        columns=result.value.get("columns", []) if result.value else [],
                        data=result.value.get("rows", []) if result.value else [],
                    )
                elif isinstance(result, TaskResponse) and result.status.value == "FAILED":
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail=result.error_message or "Query execution failed",
                    )

        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Query execution timed out",
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error previewing data: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error previewing data: {str(e)}",
        )


@router.get("/threads/{thread_id}/messages/{message_id}/native-sql", response_model=NativeSqlResponse)
async def get_native_sql(
    thread_id: int,
    message_id: int,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> NativeSqlResponse:
    """
    Get the native SQL for a message.

    For TTYD, the SQL stored is already the native SQL,
    so this simply returns it.
    """
    try:
        repository = TTYDRepository(session)

        # Verify thread belongs to user
        thread = await repository.get_thread(thread_id)
        if not thread or thread.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Thread {thread_id} not found",
            )

        message = await repository.get_message(message_id)
        if not message or message.thread_id != thread_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Message {message_id} not found",
            )

        if not message.sql:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Message has no SQL",
            )

        return NativeSqlResponse(sql=message.sql)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting native SQL: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving native SQL: {str(e)}",
        )


# =============================================================================
# Feedback Endpoints (DAI-736)
# =============================================================================


@router.post(
    "/threads/{thread_id}/messages/{message_id}/feedback",
    response_model=FeedbackResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_feedback(
    thread_id: int,
    message_id: int,
    request: SubmitFeedbackRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> FeedbackResponse:
    """
    Submit feedback (thumbs up/down) on an AI response.

    One feedback per user per message. If feedback already exists, it will be updated.
    """
    try:
        repository = TTYDRepository(session)

        # Verify thread belongs to user
        thread = await repository.get_thread(thread_id)
        if not thread or thread.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Thread {thread_id} not found",
            )

        # Get the message
        message = await repository.get_message(message_id)
        if not message or message.thread_id != thread_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Message {message_id} not found",
            )

        # Verify it's an assistant message
        if message.role != "assistant":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Feedback can only be submitted for AI responses",
            )

        # Upsert feedback with snapshots
        feedback = await repository.upsert_feedback(
            message_id=message_id,
            user_id=current_user.id,
            organization=thread.organization,
            rating=request.rating.value,
            remarks=request.remarks,
            question_snapshot=message.question or "",
            response_snapshot=message.answer_content,
            sql_snapshot=message.sql,
        )

        return FeedbackResponse.model_validate(feedback)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error submitting feedback: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error submitting feedback: {str(e)}",
        )


@router.get(
    "/threads/{thread_id}/messages/{message_id}/feedback",
    response_model=FeedbackResponse,
    responses={204: {"description": "No feedback found"}},
)
async def get_feedback(
    thread_id: int,
    message_id: int,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
):
    """Get current user's feedback for a specific message."""
    try:
        repository = TTYDRepository(session)

        # Verify thread belongs to user
        thread = await repository.get_thread(thread_id)
        if not thread or thread.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Thread {thread_id} not found",
            )

        # Get the message
        message = await repository.get_message(message_id)
        if not message or message.thread_id != thread_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Message {message_id} not found",
            )

        feedback = await repository.get_feedback(message_id, current_user.id)
        if not feedback:
            return Response(status_code=status.HTTP_204_NO_CONTENT)

        return FeedbackResponse.model_validate(feedback)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting feedback: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error getting feedback: {str(e)}",
        )


@router.get("/suggested-questions", response_model=SuggestedQuestionsResponse)
async def get_suggested_questions(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    openai_client: AsyncOpenAI = Depends(get_openai_client),
    qdrant_client: QdrantClient = Depends(get_qdrant_client),
) -> SuggestedQuestionsResponse:
    """
    Get suggested questions for starting a new conversation.

    Returns a list of questions based on the available data schema.
    """
    try:
        repository = TTYDRepository(session)
        organization = config.foundation_organization

        # Get MDL for schema context
        mdl = await repository.get_mdl(organization)
        if not mdl:
            return SuggestedQuestionsResponse(questions=[])

        # Build schema context from MDL
        schema_parts = []
        for model in mdl.models[:10]:  # Limit to first 10 models
            columns = [f"{c.name} ({c.type})" for c in (model.columns or [])[:5]]
            schema_parts.append(f"Table: {model.name}\nColumns: {', '.join(columns)}")

        schema_context = "\n\n".join(schema_parts)

        # Generate questions
        question_generator = QuestionGenerator(openai_client, repository)
        question_data = await question_generator.generate_suggested_questions(
            schema_context=schema_context,
            max_questions=5,
        )

        # Extract question strings from the response dicts
        questions = [q["question"] for q in question_data if isinstance(q, dict) and "question" in q]

        return SuggestedQuestionsResponse(questions=questions)

    except Exception as e:
        logger.error(f"Error getting suggested questions: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error generating suggestions: {str(e)}",
        )


@router.get("/threads/{thread_id}/recommendations", response_model=RecommendationsResponse)
async def get_thread_recommendations(
    thread_id: int,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    openai_client: AsyncOpenAI = Depends(get_openai_client),
) -> RecommendationsResponse:
    """
    Get recommended follow-up questions for a thread.

    Based on the conversation history, generates relevant follow-up questions.
    """
    try:
        repository = TTYDRepository(session)

        # Verify thread belongs to user
        thread = await repository.get_thread(thread_id)
        if not thread or thread.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Thread {thread_id} not found",
            )

        # Generate recommendations
        question_generator = QuestionGenerator(openai_client, repository)
        recommendations = await question_generator.generate_thread_recommendations(
            thread_id=thread_id,
            max_questions=3,
        )
        # Extract just the question strings from the response dicts
        questions = [r["question"] for r in recommendations if isinstance(r, dict) and "question" in r]

        return RecommendationsResponse(status="FINISHED", questions=questions)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting thread recommendations: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error generating recommendations: {str(e)}",
        )


@router.post("/threads/{thread_id}/recommendations/generate", response_model=RecommendationsResponse)
async def generate_thread_recommendations(
    thread_id: int,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    openai_client: AsyncOpenAI = Depends(get_openai_client),
) -> RecommendationsResponse:
    """
    Trigger generation of recommended questions for a thread.

    This is a synchronous operation that returns the generated questions.
    """
    try:
        repository = TTYDRepository(session)

        # Verify thread belongs to user
        thread = await repository.get_thread(thread_id)
        if not thread or thread.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Thread {thread_id} not found",
            )

        # Generate recommendations
        question_generator = QuestionGenerator(openai_client, repository)
        recommendations = await question_generator.generate_thread_recommendations(
            thread_id=thread_id,
            max_questions=3,
        )
        # Extract just the question strings from the response dicts
        questions = [r["question"] for r in recommendations if isinstance(r, dict) and "question" in r]

        return RecommendationsResponse(status="FINISHED", questions=questions)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating thread recommendations: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error generating recommendations: {str(e)}",
        )


@router.post("/instant-recommendations", response_model=RecommendationsResponse)
async def create_instant_recommendations(
    request: InstantRecommendationsRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    openai_client: AsyncOpenAI = Depends(get_openai_client),
) -> RecommendationsResponse:
    """
    Generate instant question recommendations based on previous questions.

    This is useful for suggesting related questions without a full thread context.
    """
    try:
        repository = TTYDRepository(session)

        # Generate recommendations
        question_generator = QuestionGenerator(openai_client, repository)
        recommendations = await question_generator.generate_instant_recommendations(
            previous_questions=request.previous_questions,
            max_questions=3,
        )
        # Extract just the question strings from the response dicts
        questions = [r["question"] for r in recommendations if isinstance(r, dict) and "question" in r]

        return RecommendationsResponse(status="FINISHED", questions=questions)

    except Exception as e:
        logger.error(f"Error generating instant recommendations: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error generating recommendations: {str(e)}",
        )
