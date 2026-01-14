"""TTYD Capability Base - Abstract base class for all capabilities."""

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

from src.ttyd.context.models import TTYDContext

logger = logging.getLogger(__name__)


class IntentType(str, Enum):
    """
    Types of user intents that TTYD can handle.

    Each intent type maps to one or more Capabilities that can handle it.
    """

    # Data query intents
    TEXT_TO_SQL = "text_to_sql"  # Convert question to SQL and execute
    TILE_DATA = "tile_data"  # Get current tile values and explain
    DASHBOARD_DATA = "dashboard_data"  # Get all tiles data in dashboard and overview

    # RAG intents (answer from indexed knowledge)
    DASHBOARD_INFO = "dashboard_info"  # Questions about dashboards
    SCHEMA_QUESTION = "schema_question"  # Questions about data structure
    CONTEXT_EXPLANATION = "context_explanation"  # Explain current tile/dashboard

    # Simple intents
    GENERAL = "general"  # General questions about the system or help
    GREETING = "greeting"  # Greetings and social interactions
    MISLEADING = "misleading"  # Off-topic or unanswerable questions

    # Future capability intents
    TREND_ANALYSIS = "trend_analysis"  # "What's the trend for X?"
    COMPARISON = "comparison"  # "Compare X vs Y"
    ANOMALY_DETECTION = "anomaly"  # "Any unusual patterns?"
    FORECAST = "forecast"  # "Predict next month"
    INSIGHT = "insight"  # "Tell me something interesting"
    ACTION = "action"  # "Create an alert when..."
    CLARIFICATION = "clarification"  # "What do you mean by X?"
    FOLLOW_UP = "follow_up"  # Continue previous context

    # Meta intents
    UNKNOWN = "unknown"  # Could not classify


@dataclass
class CapabilityResult:
    """
    Result from a capability execution.

    This is a unified result format that all capabilities return.
    Different capabilities populate different fields.
    """

    # Core result fields
    success: bool = True
    intent: IntentType = IntentType.UNKNOWN

    # SQL capability fields
    sql: Optional[str] = None
    reasoning: Optional[str] = None
    retrieved_tables: List[str] = field(default_factory=list)

    # Execution fields
    task_id: Optional[str] = None
    data: Optional[Dict[str, Any]] = None  # Query results

    # Answer fields
    answer: Optional[str] = None
    answer_streaming: bool = False

    # Analysis capability fields (future)
    trend: Optional[Dict[str, Any]] = None
    comparison: Optional[Dict[str, Any]] = None
    anomalies: List[Dict[str, Any]] = field(default_factory=list)
    forecast: Optional[Dict[str, Any]] = None
    insights: List[str] = field(default_factory=list)

    # Action capability fields (future)
    action_type: Optional[str] = None
    action_result: Optional[Dict[str, Any]] = None

    # Error handling
    error: Optional[str] = None
    error_code: Optional[str] = None

    # Metadata
    metadata: Dict[str, Any] = field(default_factory=dict)


class Capability(ABC):
    """
    Abstract base class for TTYD capabilities.

    A Capability is a pluggable handler for specific intent types.
    Each capability:
    - Declares which intents it can handle
    - Implements the execute() method to process requests
    - Returns a CapabilityResult with the outcome

    Example capabilities:
    - SQLCapability: Handles TEXT_TO_SQL intent
    - TrendAnalysisCapability: Handles TREND_ANALYSIS intent
    - ActionCapability: Handles ACTION intent
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique name for this capability."""
        pass

    @property
    @abstractmethod
    def supported_intents(self) -> List[IntentType]:
        """List of intent types this capability can handle."""
        pass

    @abstractmethod
    async def can_handle(
        self,
        context: TTYDContext,
        intent: IntentType,
        question: str,
    ) -> bool:
        """
        Check if this capability can handle the request.

        This allows for dynamic capability selection based on
        context and question content, not just intent type.

        Args:
            context: The TTYD context
            intent: Classified intent type
            question: The user's question

        Returns:
            True if this capability should handle the request
        """
        pass

    @abstractmethod
    async def execute(
        self,
        context: TTYDContext,
        question: str,
        intent: IntentType,
    ) -> CapabilityResult:
        """
        Execute the capability.

        Args:
            context: The TTYD context (includes dashboard/tile info)
            question: The user's question
            intent: The classified intent

        Returns:
            CapabilityResult with the outcome
        """
        pass

    async def cleanup(self) -> None:
        """Optional cleanup when capability is being removed."""
        pass


class CapabilityRegistry:
    """
    Registry for TTYD capabilities.

    Manages capability registration, lookup, and selection.
    Supports priority-based capability selection when multiple
    capabilities can handle the same intent.
    """

    def __init__(self):
        self._capabilities: Dict[str, Capability] = {}
        self._intent_map: Dict[IntentType, List[str]] = {}

    def register(self, capability: Capability, _priority: int = 0) -> None:
        """
        Register a capability.

        Args:
            capability: The capability to register
            _priority: Higher priority capabilities are checked first (not yet implemented)
        """
        name = capability.name

        if name in self._capabilities:
            logger.warning(f"Replacing existing capability: {name}")

        self._capabilities[name] = capability

        # Update intent mapping
        for intent in capability.supported_intents:
            if intent not in self._intent_map:
                self._intent_map[intent] = []

            if name not in self._intent_map[intent]:
                self._intent_map[intent].append(name)

        logger.info(
            f"Registered capability '{name}' for intents: "
            f"{[i.value for i in capability.supported_intents]}"
        )

    def unregister(self, name: str) -> None:
        """Remove a capability from the registry."""
        if name in self._capabilities:
            capability = self._capabilities.pop(name)

            # Remove from intent map
            for intent in capability.supported_intents:
                if intent in self._intent_map:
                    self._intent_map[intent] = [
                        n for n in self._intent_map[intent] if n != name
                    ]

            logger.info(f"Unregistered capability: {name}")

    def get(self, name: str) -> Optional[Capability]:
        """Get a capability by name."""
        return self._capabilities.get(name)

    def get_for_intent(self, intent: IntentType) -> List[Capability]:
        """Get all capabilities that support an intent."""
        names = self._intent_map.get(intent, [])
        return [self._capabilities[n] for n in names if n in self._capabilities]

    async def find_handler(
        self,
        context: TTYDContext,
        intent: IntentType,
        question: str,
    ) -> Optional[Capability]:
        """
        Find the best capability to handle a request.

        Iterates through capabilities for the intent and returns
        the first one that can handle the specific request.

        Args:
            context: The TTYD context
            intent: The classified intent
            question: The user's question

        Returns:
            The capability to handle the request, or None
        """
        capabilities = self.get_for_intent(intent)

        for capability in capabilities:
            if await capability.can_handle(context, intent, question):
                return capability

        logger.warning(f"No capability found for intent: {intent.value}")
        return None

    def list_capabilities(self) -> List[str]:
        """List all registered capability names."""
        return list(self._capabilities.keys())

    def list_supported_intents(self) -> List[IntentType]:
        """List all intents with registered capabilities."""
        return [i for i, caps in self._intent_map.items() if caps]
