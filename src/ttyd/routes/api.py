"""TTYD REST API Endpoints"""
import asyncio
import logging
import json
import os
import tempfile
from typing import Union

# Fix for Alpine Linux tempfile issue with qdrant-client/portalocker
# Use /app/tmp which is owned by app user
_tmp_dir = '/app/tmp'
os.makedirs(_tmp_dir, mode=0o755, exist_ok=True)
os.environ['TMPDIR'] = _tmp_dir
tempfile.tempdir = _tmp_dir

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from qdrant_client import QdrantClient
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.sql_users import AuthenticatedUser
from src.models.sql_task_registry import TaskResponse
from src.models.sql_metric_value import MetricValue
from src.sources.nats import NATSService
from src.sources.nats.singleton import get_nats_client
from src.db.database import get_async_session
from src.utils.auth import get_current_user
from src.services.service_tasks import TasksService
from src.config import config
from src.ttyd.models.requests import AskRequest, ExecuteRequest, IndexMDLRequest, UploadMDLRequest
from src.ttyd.models.responses import AskResponse, ExecuteResponse, TaskStatus
from src.ttyd.services.ttyd_orchestrator import TTYDOrchestrator
from src.ttyd.services.answer_generator import AnswerGenerator
from src.ttyd.database.repository import TTYDRepository

router = APIRouter(prefix="/ttyd", tags=["ttyd"])
logger = logging.getLogger(__name__)


async def get_nats_service(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> NATSService:
    """Dependency to get NATS service instance"""
    access_token = current_user.access_token
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token is required",
        )
    nats_client = await get_nats_client()
    return NATSService(nats_client, session)


def get_qdrant_client() -> QdrantClient:
    """Dependency to get Qdrant client"""
    return QdrantClient(
        host=config.qdrant_host,
        port=config.qdrant_port,
        prefer_grpc=False  # Use HTTP to avoid local storage dependencies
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
    session: AsyncSession = Depends(get_async_session),
    nats_service: NATSService = Depends(get_nats_service),
    qdrant_client: QdrantClient = Depends(get_qdrant_client),
    openai_client: AsyncOpenAI = Depends(get_openai_client),
) -> TTYDOrchestrator:
    """Dependency to get TTYD orchestrator"""
    return TTYDOrchestrator(session, nats_service, qdrant_client, openai_client)


@router.post("/ask", response_model=AskResponse)
async def ask_question(
    request: AskRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: TTYDOrchestrator = Depends(get_ttyd_orchestrator),
) -> AskResponse:
    """
    Convert natural language question to SQL

    This endpoint:
    1. Retrieves relevant database schema using vector search
    2. Generates SQL using GPT-4
    3. Validates SQL via NATS dry-run
    4. Returns SQL with reasoning (not executed yet)
    """
    try:
        organization = config.foundation_organization

        response = await orchestrator.ask_question(
            user=current_user, organization=organization, request=request
        )

        return response

    except Exception as e:
        logger.error(f"Error in ask_question: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error processing question: {str(e)}",
        )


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
    session: AsyncSession = Depends(get_async_session),
):
    """
    Complete pipeline: Question → Reasoning → SQL → Execution → Answer (Streamed)

    This endpoint handles the full flow:
    1. Classify intent and retrieve relevant schema
    2. Generate reasoning plan
    3. Generate and validate SQL
    4. Execute SQL via NATS
    5. Stream natural language answer from results

    Request Body:
    - question: User's natural language question
    - organization: Organization context
    - max_tables: Max tables to retrieve (optional)
    - thread_id: Conversation thread ID (optional)

    Returns: Server-Sent Events (SSE) stream with:
    - Progress updates (reasoning, SQL generation, execution)
    - Final answer streamed token by token
    """
    organization = config.foundation_organization

    async def generate_stream():
        try:
            # Step 1: Send progress - Starting
            yield f"data: {json.dumps({'type': 'progress', 'step': 'intent_classification', 'message': 'Analyzing question...'})}\n\n"

            # Step 2: Generate SQL (intent classification, schema retrieval, reasoning, SQL generation)
            ask_response = await orchestrator.ask_question(
                user=current_user, organization=organization, request=request
            )

            if ask_response.status == TaskStatus.FAILED:
                yield f"data: {json.dumps({'type': 'error', 'message': ask_response.error})}\n\n"
                return

            # Send reasoning
            yield f"data: {json.dumps({'type': 'reasoning', 'content': ask_response.reasoning})}\n\n"

            # Send retrieved tables
            yield f"data: {json.dumps({'type': 'tables', 'content': ask_response.retrieved_tables})}\n\n"

            # If no SQL (e.g., GENERAL intent), just return the reasoning as the answer
            if not ask_response.sql:
                # For GENERAL questions, reasoning contains the natural language answer
                yield f"data: {json.dumps({'type': 'answer', 'content': ask_response.reasoning})}\n\n"
                yield f"data: {json.dumps({'type': 'done'})}\n\n"
                return

            # Send SQL
            yield f"data: {json.dumps({'type': 'sql', 'content': ask_response.sql})}\n\n"

            # Step 3: Execute SQL
            yield f"data: {json.dumps({'type': 'progress', 'step': 'execution', 'message': 'Executing query...'})}\n\n"

            task_id = await orchestrator.execute_sql(user=current_user, sql=ask_response.sql)

            # Step 4: Poll for results
            tasks_service = TasksService(session)
            max_polls = 60
            poll_count = 0

            while poll_count < max_polls:
                await asyncio.sleep(1)
                poll_count += 1

                result = await tasks_service.get_task_result(current_user, task_id)
                if not result:
                    continue

                # Check if completed (result is MetricValue)
                if isinstance(result, MetricValue):
                    # MetricValue.value contains the query result directly
                    # Structure: {"columns": [...], "rows": [...]}
                    result_data = result.value

                    # Step 5: Stream answer generation
                    yield f"data: {json.dumps({'type': 'progress', 'step': 'answering', 'message': 'Generating answer...'})}\n\n"

                    answer_generator = AnswerGenerator(openai_client)

                    async for chunk in answer_generator.generate_answer_streaming(
                        question=request.question,
                        sql=ask_response.sql,
                        result_data=result_data,
                    ):
                        yield f"data: {json.dumps({'type': 'answer', 'content': chunk})}\n\n"

                    # Send completion
                    yield f"data: {json.dumps({'type': 'done'})}\n\n"
                    return

                # Check if failed (result is TaskResponse with FAILED status)
                if isinstance(result, TaskResponse):
                    if result.status.value == "FAILED":
                        # Provide detailed error information
                        error_detail = {
                            'type': 'error',
                            'message': result.error_message or 'Query execution failed',
                            'sql': ask_response.sql,  # Include failing SQL for debugging
                        }
                        yield f"data: {json.dumps(error_detail)}\n\n"
                        return

            # Timeout
            yield f"data: {json.dumps({'type': 'error', 'message': 'Query execution timed out', 'sql': ask_response.sql})}\n\n"

        except Exception as e:
            logger.error(f"Error in answer stream: {e}", exc_info=True)
            # Provide detailed error for debugging
            error_detail = {
                'type': 'error',
                'message': str(e),
                'error_type': type(e).__name__,
            }
            yield f"data: {json.dumps(error_detail)}\n\n"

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
    request: UploadMDLRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: TTYDOrchestrator = Depends(get_ttyd_orchestrator),
):
    """
    Upload and index MDL from JSON file

    This endpoint allows you to upload a pre-downloaded MDL JSON file
    instead of fetching from Foundation. Useful for faster re-indexing.
    """
    try:
        await orchestrator.upload_mdl(request.organization, request.mdl_json)

        return {
            "message": f"MDL uploaded and indexed for organization: {request.organization}",
            "status": "completed",
        }

    except Exception as e:
        logger.error(f"Error uploading MDL: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error uploading MDL: {str(e)}",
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


@router.get("/threads")
async def list_threads(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    limit: int = 20,
):
    """List user's conversation threads"""
    try:
        repository = TTYDRepository(session)
        threads = await repository.get_user_threads(current_user.id, limit=limit)

        return {"threads": threads}

    except Exception as e:
        logger.error(f"Error listing threads: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error listing threads: {str(e)}",
        )


@router.get("/threads/{thread_id}/messages")
async def get_thread_messages(
    thread_id: int,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    limit: int = 50,
):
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

        return {"messages": messages}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting thread messages: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving messages: {str(e)}",
        )


@router.post("/threads", status_code=status.HTTP_201_CREATED)
async def create_thread(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    title: str = None,
):
    """Create a new conversation thread"""
    try:
        repository = TTYDRepository(session)
        organization = config.foundation_organization

        thread = await repository.create_thread(
            user_id=current_user.id, organization=organization, title=title
        )

        return thread

    except Exception as e:
        logger.error(f"Error creating thread: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error creating thread: {str(e)}",
        )
