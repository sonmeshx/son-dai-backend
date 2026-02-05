"""
Compatibility layer for TTYD evaluation tests.

Provides mock infrastructure for DB-free testing, similar to v1-spike's compat.py.
"""
import os
import logging
from typing import Dict, List, Optional, Any, Callable
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchValue, MatchAny, PointStruct
from openai import AsyncOpenAI

from src.models.sql_users import AuthenticatedUser
from src.models.sql_task_registry import TaskResponse, TaskStatus
from src.ttyd.database.models import MDLStorage, TTYDConversationThread, TTYDConversationMessage, TTYDAuditLog
from src.ttyd.models.mdl import MDL
from src.sources.nats import NATSService
from src.ttyd.services.ttyd_orchestrator import TTYDOrchestrator

logger = logging.getLogger(__name__)


# =============================================================================
# Mock Database Session
# =============================================================================

class InMemorySession:
    """Mock SQLAlchemy AsyncSession for testing."""
    
    def __init__(self):
        self.mdl_storage: Dict[str, MDLStorage] = {}  # organization → MDLStorage
        self.threads: Dict[int, TTYDConversationThread] = {}  # thread_id → Thread
        self.messages: Dict[int, TTYDConversationMessage] = {}  # message_id → Message
        self.audit_logs: Dict[str, TTYDAuditLog] = {}  # request_id → AuditLog
        self._next_thread_id = 1
        self._next_message_id = 1
        self._last_query_context: Optional[str] = None
    
    async def execute(self, stmt):
        """Mock execute - returns results from in-memory storage based on query type."""
        session = self
        # Use 'is not None' to avoid SQLAlchemy's __bool__ error on clause objects
        stmt_str = str(stmt) if stmt is not None else ""
        
        # Track what was queried for smarter responses
        self._last_query_context = stmt_str
        
        class MockScalar:
            def __init__(self, value):
                self._value = value
            
            def scalar_one_or_none(self):
                # If value is a list, return the first item (for single-item queries)
                if isinstance(self._value, list):
                    return self._value[0] if self._value else None
                return self._value
            
            def scalars(self):
                class ScalarList:
                    def __init__(self, items):
                        self._items = items
                    
                    def all(self):
                        return self._items
                    
                    def __iter__(self):
                        return iter(self._items)
                
                # If value is already a list, use it directly (not wrapped)
                if isinstance(self._value, list):
                    return ScalarList(self._value)
                elif self._value is not None:
                    return ScalarList([self._value])
                return ScalarList([])
            
            def all(self):
                # If value is already a list, return it directly
                if isinstance(self._value, list):
                    return self._value
                elif self._value is not None:
                    return [self._value]
                return []
        
        # Try to match query to stored data (check table names in SQL string)
        stmt_lower = stmt_str.lower()
        
        if "mdl_storage" in stmt_lower:
            # Return MDL storage if available
            for org, mdl_store in session.mdl_storage.items():
                if org in stmt_str or len(session.mdl_storage) == 1:
                    return MockScalar(mdl_store)
            return MockScalar(None)
        
        elif "ttyd_conversation_threads" in stmt_lower:
            # Return thread if available
            import re
            
            # Check for WHERE user_id filter (get_user_threads query)
            # Must check for WHERE clause to avoid matching the SELECT column list
            if re.search(r'where\s+.*user_id\s*=', stmt_lower):
                # Return all threads (mock doesn't filter, tests handle it)
                return MockScalar(list(session.threads.values()))
            
            # Check for WHERE id = (single thread lookup)
            id_match = re.search(r'where\s+.*\.id\s*=\s*:id_\d+', stmt_lower)
            if id_match and len(session.threads) == 1:
                # If only one thread exists and we're looking up by id, return it
                return MockScalar(list(session.threads.values())[0])
            
            # Try to find thread by id if numeric id is in string
            for thread_id, thread in session.threads.items():
                if f".id = {thread_id}" in stmt_str:
                    return MockScalar(thread)
            
            # Return first thread if any (for single-thread test scenarios)
            if session.threads:
                return MockScalar(list(session.threads.values())[0])
            return MockScalar(None)
        
        elif "ttyd_conversation_messages" in stmt_lower:
            # Return messages - filter by thread_id if present in query
            messages = list(session.messages.values())
            # Try to extract thread_id from query for filtering
            import re
            thread_match = re.search(r'thread_id\s*=\s*(\d+)', stmt_str)
            if thread_match:
                filter_thread_id = int(thread_match.group(1))
                messages = [m for m in messages if int(m.thread_id) == filter_thread_id]
            return MockScalar(messages)
        
        elif "ttyd_audit_logs" in stmt_lower:
            # Return audit logs
            if session.audit_logs:
                return MockScalar(list(session.audit_logs.values())[0])
            return MockScalar(None)
        
        # Default: return empty result
        return MockScalar(None)
    
    def add(self, obj):
        """Add object to in-memory storage."""
        if isinstance(obj, MDLStorage):
            self.mdl_storage[obj.organization] = obj
        elif isinstance(obj, TTYDConversationThread):
            if obj.id is None:
                obj.id = self._next_thread_id
                self._next_thread_id += 1
            # Ensure id is a plain int, not SQLAlchemy expression
            thread_id = int(obj.id) if obj.id is not None else self._next_thread_id
            obj.id = thread_id
            self.threads[thread_id] = obj
        elif isinstance(obj, TTYDConversationMessage):
            if obj.id is None:
                obj.id = self._next_message_id
                self._next_message_id += 1
            # Ensure ids are plain ints, not SQLAlchemy expressions
            msg_id = int(obj.id) if obj.id is not None else self._next_message_id
            obj.id = msg_id
            if obj.thread_id is not None:
                obj.thread_id = int(obj.thread_id)
            self.messages[msg_id] = obj
        elif isinstance(obj, TTYDAuditLog):
            self.audit_logs[obj.request_id] = obj
    
    async def commit(self):
        """Mock commit - no-op."""
        pass
    
    async def refresh(self, obj):
        """Mock refresh - no-op."""
        pass
    
    async def delete(self, obj):
        """Remove object from in-memory storage."""
        if isinstance(obj, TTYDConversationThread):
            self.threads.pop(obj.id, None)
        elif isinstance(obj, TTYDConversationMessage):
            self.messages.pop(obj.id, None)
    
    def get_mdl(self, organization: str) -> Optional[MDL]:
        """Get MDL for organization."""
        storage = self.mdl_storage.get(organization)
        if storage:
            return MDL.model_validate(storage.mdl_json)
        return None
    
    def get_thread(self, thread_id: int) -> Optional[TTYDConversationThread]:
        """Get thread by ID."""
        return self.threads.get(thread_id)
    
    def get_messages(self, thread_id: int) -> List[TTYDConversationMessage]:
        """Get messages for thread."""
        # Use int() to avoid SQLAlchemy expression comparison issues
        target_id = int(thread_id)
        return [msg for msg in self.messages.values() if int(msg.thread_id) == target_id]


# =============================================================================
# Mock NATS Service
# =============================================================================

class MockNATSService:
    """Mock NATS service for testing."""
    
    def __init__(self):
        self.executed_queries: List[str] = []
        self.query_results: Dict[str, Any] = {}  # sql → result
    
    async def execute_query_task(
        self,
        user: AuthenticatedUser,
        sql_query: str,
        callback: Callable[[Any], Any],
    ) -> TaskResponse:
        """Mock query execution - returns mock task response."""
        self.executed_queries.append(sql_query)
        
        # Generate mock task ID
        task_id = str(uuid4())
        
        # If we have a predefined result, use it
        if sql_query in self.query_results:
            result_data = self.query_results[sql_query]
        else:
            # Default mock result
            result_data = [
                {"hub": "JFK", "volume": 1000},
                {"hub": "LAX", "volume": 800},
            ]
        
        # Create mock response
        class MockQueryResponse:
            def __init__(self, data):
                self.status = "success"
                self.data = data
                self.error_message = None
        
        # Call callback with mock response
        try:
            callback(MockQueryResponse(result_data))
        except Exception as e:
            logger.warning(f"Callback error: {e}")
        
        return TaskResponse(
            task_id=task_id,
            user_id=user.id,
            status=TaskStatus.COMPLETED,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            completed_at=datetime.now(timezone.utc),
            error_message=None,
            expires_at=datetime.now(timezone.utc),
        )
    
    async def execute_query(
        self,
        user: AuthenticatedUser,
        sql_query: str,
    ) -> Any:
        """Mock synchronous query execution."""
        self.executed_queries.append(sql_query)
        
        if sql_query in self.query_results:
            return self.query_results[sql_query]
        
        # Default mock result
        return [
            {"hub": "JFK", "volume": 1000},
            {"hub": "LAX", "volume": 800},
        ]
    
    def set_query_result(self, sql: str, result: Any):
        """Set predefined result for a SQL query."""
        self.query_results[sql] = result


# =============================================================================
# Mock Qdrant Client
# =============================================================================

class MockQdrantPoint:
    """Mock Qdrant point."""
    
    def __init__(self, id: str, vector: List[float], payload: Dict[str, Any], score: float = 0.9):
        self.id = id
        self.vector = vector
        self.payload = payload
        self.score = score


class MockQdrantClient:
    """Mock Qdrant client for testing."""
    
    def __init__(self):
        self.collections: Dict[str, List[MockQdrantPoint]] = {}
        self._next_point_id = 1
    
    def get_collections(self):
        """Get all collections."""
        class MockCollections:
            def __init__(self, collection_names):
                self.collections = [type('Collection', (), {'name': name})() for name in collection_names]
        
        return MockCollections(list(self.collections.keys()))
    
    def create_collection(self, collection_name: str, vectors_config):
        """Create a collection."""
        if collection_name not in self.collections:
            self.collections[collection_name] = []
    
    def query_points(
        self,
        collection_name: str,
        query: List[float],
        query_filter: Optional[Filter] = None,
        limit: int = 10,
        score_threshold: float = 0.0,
    ):
        """Mock vector search."""
        points = self.collections.get(collection_name, [])
        
        # Apply filter if provided
        if query_filter:
            filtered_points = []
            for point in points:
                # Simple filter matching (in real implementation would parse Filter)
                if self._matches_filter(point, query_filter):
                    filtered_points.append(point)
            points = filtered_points
        
        # Sort by score (descending) and limit
        sorted_points = sorted(points, key=lambda p: p.score, reverse=True)
        filtered_by_threshold = [p for p in sorted_points if p.score >= score_threshold]
        
        class MockQueryResult:
            def __init__(self, points):
                self.points = filtered_by_threshold[:limit]
        
        return MockQueryResult(filtered_by_threshold)
    
    def scroll(
        self,
        collection_name: str,
        scroll_filter: Optional[Filter] = None,
        limit: int = 100,
    ):
        """Mock scroll operation."""
        points = self.collections.get(collection_name, [])
        
        # Apply filter if provided
        if scroll_filter:
            filtered_points = []
            for point in points:
                if self._matches_filter(point, scroll_filter):
                    filtered_points.append(point)
            points = filtered_points
        
        return (points[:limit], None)
    
    def upsert(self, collection_name: str, points: List[PointStruct]):
        """Add points to collection."""
        if collection_name not in self.collections:
            self.collections[collection_name] = []
        
        for point in points:
            mock_point = MockQdrantPoint(
                id=point.id,
                vector=point.vector,
                payload=point.payload,
                score=0.9,  # Default score
            )
            self.collections[collection_name].append(mock_point)
    
    def delete(self, collection_name: str, points_selector: Filter):
        """Delete points matching filter."""
        if collection_name not in self.collections:
            return
        
        # Simple implementation - in real would parse filter properly
        # For now, just clear if filter matches organization
        points = self.collections[collection_name]
        self.collections[collection_name] = [
            p for p in points if not self._matches_filter(p, points_selector)
        ]
    
    def _matches_filter(self, point: MockQdrantPoint, filter_obj: Filter) -> bool:
        """Check if point matches filter (simplified)."""
        if not filter_obj or not hasattr(filter_obj, 'must'):
            return True
        
        # Check each filter condition
        for condition in filter_obj.must:
            if hasattr(condition, 'key') and hasattr(condition, 'match'):
                field_name = condition.key
                match_obj = condition.match
                
                # Skip if field not in payload
                if field_name not in point.payload:
                    return False
                
                payload_value = point.payload[field_name]
                
                # Handle MatchValue (exact match)
                if hasattr(match_obj, 'value') and match_obj.value is not None:
                    if payload_value != match_obj.value:
                        return False
                
                # Handle MatchAny (match any value in list)
                elif hasattr(match_obj, 'any') and match_obj.any is not None:
                    if payload_value not in match_obj.any:
                        return False
        
        return True
    
    def add_mock_points(self, collection_name: str, points: List[Dict[str, Any]]):
        """Add mock points to collection for testing."""
        if collection_name not in self.collections:
            self.collections[collection_name] = []
        
        for point_data in points:
            mock_point = MockQdrantPoint(
                id=str(self._next_point_id),
                vector=point_data.get("vector", [0.0] * 3072),
                payload=point_data.get("payload", {}),
                score=point_data.get("score", 0.9),
            )
            self._next_point_id += 1
            self.collections[collection_name].append(mock_point)


# =============================================================================
# Testable Orchestrator Wrapper
# =============================================================================

class TestableTTYDOrchestrator:
    """Wrapper around TTYDOrchestrator with mock dependencies.
    
    By default uses MockNATSService for isolated testing.
    Set use_real_nats=True for execution validation tests that need real NATS infrastructure.
    """
    
    def __init__(self, use_real_openai: bool = True, use_real_nats: bool = False):
        """Initialize testable orchestrator.
        
        Args:
            use_real_openai: If True, use real OpenAI client. If False, would need mock (not implemented).
            use_real_nats: If True, use real NATSService (requires NATS infrastructure).
                          If False (default), use MockNATSService for isolated testing.
        """
        self.session = InMemorySession()
        self.qdrant = MockQdrantClient()
        self._nats_client = None  # For cleanup
        self._db_session = None  # For cleanup
        self._use_real_nats = use_real_nats
        
        # Use real or mock NATS based on parameter
        if use_real_nats:
            self.nats = self._create_real_nats_service()
        else:
            self.nats = MockNATSService()
        
        if use_real_openai:
            api_key = os.getenv("OPENAI_API_KEY") or os.getenv("MX_OPENAI_API_KEY")
            if not api_key:
                raise ValueError("OPENAI_API_KEY or MX_OPENAI_API_KEY must be set for eval tests")
            
            # Check if Azure OpenAI is configured
            azure_endpoint = os.getenv("MX_AZURE_OPENAI_ENDPOINT")
            if azure_endpoint:
                from openai import AsyncAzureOpenAI
                self.openai = AsyncAzureOpenAI(
                    api_key=api_key,
                    api_version=os.getenv("MX_AZURE_OPENAI_API_VERSION", "2024-02-15-preview"),
                    azure_endpoint=azure_endpoint,
                )
            else:
                self.openai = AsyncOpenAI(api_key=api_key)
        else:
            raise NotImplementedError("Mock OpenAI client not yet implemented")
        
        # Create orchestrator with mocks
        self.orchestrator = TTYDOrchestrator(
            nats_service=self.nats,
            qdrant_client=self.qdrant,
            openai_client=self.openai,
        )
        
        # When using MockNATSService, patch sql_validator to skip DB polling
        if not use_real_nats:
            self._patch_sql_validator_for_mock()
    
    def _patch_sql_validator_for_mock(self):
        """Patch sql_validator to skip database polling when using MockNATSService.
        
        MockNATSService returns a completed task immediately, so we don't need
        to poll the database. This avoids event loop issues in tests.
        """
        from src.models.sql_task_registry import TaskStatus
        
        class SimpleTaskResult:
            def __init__(self, status, error_message=None):
                self.status = status
                self.error_message = error_message
        
        async def mock_wait_for_task_completion(user, task_id, timeout=30):
            """Mock that returns success immediately - MockNATSService already completed."""
            return SimpleTaskResult(status=TaskStatus.COMPLETED, error_message=None)
        
        # Patch the method on the sql_validator instance
        self.orchestrator.sql_validator._wait_for_task_completion = mock_wait_for_task_completion
    
    def _create_real_nats_service(self):
        """Create a real NATSService for execution validation."""
        from src.sources.nats import NATSClient, NATSService
        
        nats_url = os.getenv("NATS_URL", "nats://localhost:4222")
        database_url = os.getenv("DATABASE_URL")
        
        logger.info(f"Creating real NATSService connecting to {nats_url}")
        
        # Create NATS client
        self._nats_client = NATSClient(server_url=nats_url)
        
        # Create database session for task tracking (optional)
        db_session = None
        if database_url:
            try:
                from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
                from sqlalchemy.orm import sessionmaker
                
                engine = create_async_engine(database_url, echo=False)
                async_session_maker = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
                # Note: We can't await here, so session will be created per-call
                logger.info("Database session configured for task tracking")
            except Exception as e:
                logger.warning(f"Could not create database session: {e}")
        
        return NATSService(nats_client=self._nats_client, session=db_session)
    
    async def close(self):
        """Cleanup resources."""
        # Close OpenAI client
        if hasattr(self.openai, 'close'):
            await self.openai.close()
        
        # Close NATS client if using real NATS
        if self._nats_client is not None:
            try:
                await self._nats_client.disconnect()
                logger.info("Closed real NATS connection")
            except Exception as e:
                logger.warning(f"Error closing NATS client: {e}")
        
        # Dispose the global async engine to close all connections
        # This prevents "coroutine 'Connection._cancel' was never awaited" warnings
        try:
            from src.db.database import async_engine
            await async_engine.dispose()
            logger.debug("Disposed async database engine")
        except Exception as e:
            logger.debug(f"Could not dispose async engine: {e}")
    
    def setup_mdl(self, organization: str, mdl: MDL):
        """Set up MDL in mock storage."""
        mdl_storage = MDLStorage(
            organization=organization,
            mdl_json=mdl.model_dump(by_alias=True, mode="json"),
            version=1,
            indexed_at=datetime.now(timezone.utc),
        )
        self.session.mdl_storage[organization] = mdl_storage
    
    def setup_qdrant_collection(self, collection_name: str, points: List[Dict[str, Any]]):
        """Set up Qdrant collection with mock points."""
        self.qdrant.add_mock_points(collection_name, points)
