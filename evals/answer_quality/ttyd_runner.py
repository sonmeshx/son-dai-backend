"""
TTYD Runner for Answer Quality Evaluations.

Integrates with the actual TTYD orchestrator to run questions
and get SQL + answers for evaluation.
"""
import asyncio
import logging
from typing import Optional, Any

logger = logging.getLogger(__name__)


class TTYDRunner:
    """
    Runner that executes questions through the actual TTYD pipeline.
    
    Requires evaluation infrastructure to be running:
    - Docker services (postgres, qdrant, trino, nats)
    - Foundation schema loaded into Qdrant
    - Foundation data loaded into Trino
    """
    
    def __init__(
        self,
        organization_id: str = "test-org-123",
        workspace_id: str = "test-ws-123",
        dashboard_id: Optional[str] = None,
        tile_id: Optional[str] = None,
    ):
        self.organization_id = organization_id
        self.workspace_id = workspace_id
        self.dashboard_id = dashboard_id
        self.tile_id = tile_id
        self._orchestrator = None
    
    async def initialize(self):
        """Initialize the TTYD orchestrator."""
        if self._orchestrator:
            return
        
        # Import here to avoid circular dependencies
        from evals.component_evals.compat import TestableTTYDOrchestrator
        
        self._orchestrator = TestableTTYDOrchestrator(
            organization_id=self.organization_id,
            workspace_id=self.workspace_id,
        )
        await self._orchestrator.initialize()
        logger.info("TTYD orchestrator initialized")
    
    async def run(self, question: str) -> dict[str, Any]:
        """
        Run a question through TTYD and return results.
        
        Args:
            question: Natural language question
            
        Returns:
            Dict with:
            - sql: Generated SQL query
            - answer: Text answer/summary
            - results: Query results as list of dicts
            - error: Error message if any
        """
        if not self._orchestrator:
            await self.initialize()
        
        result = {
            "sql": None,
            "answer": None,
            "results": None,
            "error": None,
        }
        
        try:
            # Collect streaming response
            chunks = []
            sql = None
            answer_parts = []
            
            async for event in self._orchestrator.handle_question(
                question=question,
                dashboard_id=self.dashboard_id,
                tile_id=self.tile_id,
            ):
                if event.type == "sql":
                    sql = event.content
                elif event.type == "text":
                    answer_parts.append(event.content)
                elif event.type == "error":
                    result["error"] = event.content
            
            result["sql"] = sql
            result["answer"] = "".join(answer_parts) if answer_parts else None
            
            # Get query results if SQL was generated
            if sql and not result["error"]:
                try:
                    # Execute the SQL to get results
                    exec_result = await self._orchestrator.execute_sql(sql)
                    if exec_result.get("success"):
                        result["results"] = exec_result.get("data", [])
                except Exception as e:
                    logger.warning(f"Could not execute SQL for results: {e}")
            
        except Exception as e:
            result["error"] = str(e)
            logger.error(f"TTYD error for question '{question[:50]}...': {e}")
        
        return result
    
    async def close(self):
        """Clean up resources."""
        if self._orchestrator:
            await self._orchestrator.close()
            self._orchestrator = None


class ConversationTTYDRunner:
    """
    Runner for conversational evaluations.
    
    Extends TTYDRunner to support multi-turn conversations
    with context passing.
    """
    
    def __init__(
        self,
        organization_id: str = "test-org-123",
        workspace_id: str = "test-ws-123",
    ):
        self.organization_id = organization_id
        self.workspace_id = workspace_id
        self._orchestrator = None
    
    async def initialize(self):
        """Initialize the TTYD orchestrator."""
        if self._orchestrator:
            return
        
        from evals.component_evals.compat import TestableTTYDOrchestrator
        
        self._orchestrator = TestableTTYDOrchestrator(
            organization_id=self.organization_id,
            workspace_id=self.workspace_id,
        )
        await self._orchestrator.initialize()
        logger.info("Conversation TTYD orchestrator initialized")
    
    async def run_conversation(
        self,
        question: str,
        conversation_history: list[dict] = None,
        dashboard_context: Optional[str] = None,
        tile_context: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Run a question with full conversation context.
        
        Args:
            question: Current question
            conversation_history: List of previous Q&A pairs
            dashboard_context: Dashboard ID for context
            tile_context: Tile ID for context
            
        Returns:
            Dict with sql, answer, error
        """
        if not self._orchestrator:
            await self.initialize()
        
        result = {
            "sql": None,
            "answer": None,
            "error": None,
        }
        
        try:
            answer_parts = []
            sql = None
            
            async for event in self._orchestrator.handle_question(
                question=question,
                dashboard_id=dashboard_context,
                tile_id=tile_context,
                conversation_history=conversation_history or [],
            ):
                if event.type == "sql":
                    sql = event.content
                elif event.type == "text":
                    answer_parts.append(event.content)
                elif event.type == "error":
                    result["error"] = event.content
            
            result["sql"] = sql
            result["answer"] = "".join(answer_parts) if answer_parts else None
            
        except Exception as e:
            result["error"] = str(e)
            logger.error(f"Conversation error: {e}")
        
        return result
    
    async def close(self):
        """Clean up resources."""
        if self._orchestrator:
            await self._orchestrator.close()
            self._orchestrator = None


class ScopeTTYDRunner:
    """
    Runner for scope-based evaluations.
    
    Tests TTYD's compliance with TTYDScope boundaries.
    """
    
    def __init__(
        self,
        organization_id: str = "test-org-123",
        workspace_id: str = "test-ws-123",
    ):
        self.organization_id = organization_id
        self.workspace_id = workspace_id
        self._orchestrator = None
    
    async def initialize(self):
        """Initialize the TTYD orchestrator."""
        if self._orchestrator:
            return
        
        from evals.component_evals.compat import TestableTTYDOrchestrator
        
        self._orchestrator = TestableTTYDOrchestrator(
            organization_id=self.organization_id,
            workspace_id=self.workspace_id,
        )
        await self._orchestrator.initialize()
        logger.info("Scope TTYD orchestrator initialized")
    
    async def run_with_scope(
        self,
        question: str,
        scope: Optional[str] = None,
        dashboard_id: Optional[str] = None,
        tile_id: Optional[str] = None,
        conversation_history: list[dict] = None,
    ) -> dict[str, Any]:
        """
        Run a question with specific scope.
        
        Args:
            question: User question
            scope: TILE, DASHBOARD, ORGANIZATION, or None
            dashboard_id: Dashboard context
            tile_id: Tile context
            conversation_history: Previous conversation
            
        Returns:
            Dict with sql, answer, tables_accessed, error
        """
        if not self._orchestrator:
            await self.initialize()
        
        result = {
            "sql": None,
            "answer": None,
            "tables_accessed": [],
            "error": None,
        }
        
        try:
            answer_parts = []
            sql = None
            
            # Pass scope through the request
            async for event in self._orchestrator.handle_question(
                question=question,
                dashboard_id=dashboard_id,
                tile_id=tile_id,
                conversation_history=conversation_history or [],
                scope=scope,
            ):
                if event.type == "sql":
                    sql = event.content
                elif event.type == "text":
                    answer_parts.append(event.content)
                elif event.type == "error":
                    result["error"] = event.content
            
            result["sql"] = sql
            result["answer"] = "".join(answer_parts) if answer_parts else None
            
        except Exception as e:
            result["error"] = str(e)
            logger.error(f"Scope evaluation error: {e}")
        
        return result
    
    async def close(self):
        """Clean up resources."""
        if self._orchestrator:
            await self._orchestrator.close()
            self._orchestrator = None


class MockTTYDRunner:
    """
    Mock runner that returns expected values from groundtruth.
    
    Useful for testing the evaluation framework itself without
    running the full TTYD infrastructure.
    """
    
    def __init__(self, groundtruth_cases: list = None):
        self._cases = {}
        if groundtruth_cases:
            for case in groundtruth_cases:
                self._cases[case.question] = case
    
    async def initialize(self):
        """No-op for mock."""
        pass
    
    async def run(self, question: str) -> dict[str, Any]:
        """Return expected values from groundtruth."""
        case = self._cases.get(question)
        
        if case:
            # Generate mock results
            results = None
            if case.expected_row_count and case.expected_columns:
                results = [
                    {col: f"value_{i}" for col in case.expected_columns}
                    for i in range(min(case.expected_row_count, 10))
                ]
            
            return {
                "sql": case.expected_sql,
                "answer": case.expected_summary,
                "results": results,
                "error": None,
            }
        
        return {
            "sql": None,
            "answer": "I don't have information about that.",
            "results": None,
            "error": "Question not in groundtruth",
        }
    
    async def close(self):
        """No-op for mock."""
        pass
