"""Simple Capability - Handles GREETING and MISLEADING intents with static responses."""

import logging
from typing import List

from src.ttyd.capabilities.base import (
    Capability,
    CapabilityResult,
    IntentType,
)
from src.ttyd.context.models import TTYDContext

logger = logging.getLogger(__name__)


# Response messages
GREETING_RESPONSE = (
    "Hello! I'm your data assistant. I can help you explore and analyze your data. "
    "Try asking questions like:\n\n"
    "- \"Show me the top 10 customers by revenue\"\n"
    "- \"What were our total sales last month?\"\n"
    "- \"How many orders do we have by status?\"\n"
    "- \"What dashboards show sales data?\"\n"
    "- \"What does this tile measure?\"\n\n"
    "What would you like to know about your data?"
)

MISLEADING_RESPONSE = (
    "I'm designed to help you with data-related questions. "
    "I can help you analyze your data, explain what tiles and dashboards show, "
    "or explore your database structure. "
    "Try asking something like \"What were our top products last month?\" "
    "or \"What does this tile measure?\""
)


class SimpleCapability(Capability):
    """
    Handles simple intents that don't require data fetching.

    Intents handled:
    - GREETING: Returns a friendly welcome message
    - MISLEADING: Returns guidance for data-related questions
    """

    @property
    def name(self) -> str:
        return "simple"

    @property
    def supported_intents(self) -> List[IntentType]:
        return [IntentType.GREETING, IntentType.MISLEADING]

    async def can_handle(
        self,
        context: TTYDContext,
        intent: IntentType,
        question: str,
    ) -> bool:
        """Simple capability can always handle its supported intents."""
        return intent in self.supported_intents

    async def execute(
        self,
        context: TTYDContext,
        question: str,
        intent: IntentType,
    ) -> CapabilityResult:
        """Return appropriate static response based on intent."""
        logger.info(f"SimpleCapability handling {intent.value}")

        if intent == IntentType.GREETING:
            return CapabilityResult(
                success=True,
                intent=intent,
                answer=GREETING_RESPONSE,
                reasoning="Greeting detected, returning welcome message",
            )

        if intent == IntentType.MISLEADING:
            return CapabilityResult(
                success=True,
                intent=intent,
                answer=MISLEADING_RESPONSE,
                reasoning="Off-topic question detected, returning guidance",
            )

        # Fallback (shouldn't happen if can_handle is correct)
        return CapabilityResult(
            success=False,
            intent=intent,
            error=f"SimpleCapability cannot handle intent: {intent.value}",
        )
