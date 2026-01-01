"""Intent Classification Service - Classify user intent and rephrase questions"""
import logging
import json
from typing import Dict, List, Optional
from enum import Enum

from openai import AsyncOpenAI

from src.ttyd.prompts.intent_classification import IntentClassificationPrompts

logger = logging.getLogger(__name__)


class UserIntent(str, Enum):
    """User intent categories"""

    # Data query intents
    TEXT_TO_SQL = "TEXT_TO_SQL"
    TILE_DATA = "TILE_DATA"  # Get current tile values and explain
    DASHBOARD_DATA = "DASHBOARD_DATA"  # Get all tiles data in dashboard

    # RAG intents
    DASHBOARD_INFO = "DASHBOARD_INFO"  # Questions about dashboards
    SCHEMA_QUESTION = "SCHEMA_QUESTION"  # Questions about data structure
    CONTEXT_EXPLANATION = "CONTEXT_EXPLANATION"  # Explain current context

    # Simple intents
    GENERAL = "GENERAL"
    GREETING = "GREETING"
    MISLEADING_QUERY = "MISLEADING_QUERY"


class IntentClassificationResult:
    """Result of intent classification - supports multiple intents for compound questions"""

    def __init__(
        self,
        intent: UserIntent,
        rephrased_question: str,
        reasoning: str,
        secondary_intents: List[UserIntent] = None,
        sub_questions: List[str] = None,
    ):
        self.intent = intent  # Primary intent
        self.rephrased_question = rephrased_question
        self.reasoning = reasoning
        self.secondary_intents = secondary_intents or []  # Additional intents for compound questions
        self.sub_questions = sub_questions or []  # Broken down sub-questions if compound

    @property
    def all_intents(self) -> List[UserIntent]:
        """Get all intents (primary + secondary) in execution order"""
        return [self.intent] + self.secondary_intents

    @property
    def is_compound(self) -> bool:
        """Check if this is a compound question with multiple intents"""
        return len(self.secondary_intents) > 0


class IntentClassifier:
    """Classify user intent and rephrase follow-up questions"""

    def __init__(self, openai_client: AsyncOpenAI):
        self.openai = openai_client

    async def classify_intent(
        self,
        question: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        tile_context: Optional[Dict[str, str]] = None,
        dashboard_context: Optional[Dict[str, str]] = None,
    ) -> IntentClassificationResult:
        """
        Classify user intent and rephrase question if needed

        Args:
            question: User's current question
            conversation_history: Previous Q&A pairs for context
            tile_context: Optional tile context (tile_name, product_name, metrics)
            dashboard_context: Optional dashboard context (dashboard_name)

        Returns:
            IntentClassificationResult with intent, rephrased question, and reasoning
        """
        logger.info(f"Classifying intent for question: {question}")

        # Build prompts
        system_prompt = IntentClassificationPrompts.SYSTEM_PROMPT
        user_prompt = IntentClassificationPrompts.build_user_prompt(
            question=question,
            conversation_history=conversation_history,
            tile_context=tile_context,
            dashboard_context=dashboard_context,
        )

        try:
            # Use Azure deployment name if configured, otherwise use model name
            from src.config import config
            model_name = config.azure_openai_deployment_name or config.openai_model

            # Call LLM for classification
            response = await self.openai.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.1,  # Low temperature for consistent classification
                response_format={"type": "json_object"},  # Force JSON output
            )

            # Parse response
            content = response.choices[0].message.content
            result = json.loads(content)

            # Extract fields
            intent_str = result.get("intent", "GENERAL")
            rephrased_question = result.get("rephrased_question", question)
            reasoning = result.get("reasoning", "")
            secondary_intents_str = result.get("secondary_intents", [])
            sub_questions = result.get("sub_questions", [])

            # Validate primary intent
            try:
                intent = UserIntent(intent_str)
            except ValueError:
                logger.warning(f"Invalid intent: {intent_str}, defaulting to GENERAL")
                intent = UserIntent.GENERAL

            # Validate secondary intents
            secondary_intents = []
            for sec_intent_str in secondary_intents_str:
                try:
                    secondary_intents.append(UserIntent(sec_intent_str))
                except ValueError:
                    logger.warning(f"Invalid secondary intent: {sec_intent_str}, skipping")

            logger.info(
                f"Intent: {intent}, Secondary: {secondary_intents}, "
                f"Rephrased: {rephrased_question}"
            )

            return IntentClassificationResult(
                intent=intent,
                rephrased_question=rephrased_question,
                reasoning=reasoning,
                secondary_intents=secondary_intents,
                sub_questions=sub_questions,
            )

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse LLM response as JSON: {e}")
            # Fallback: assume TEXT_TO_SQL, use original question
            return IntentClassificationResult(
                intent=UserIntent.TEXT_TO_SQL,
                rephrased_question=question,
                reasoning="JSON parse error, using original question",
            )

        except Exception as e:
            logger.error(f"Error in intent classification: {e}", exc_info=True)
            # Fallback: assume TEXT_TO_SQL, use original question
            return IntentClassificationResult(
                intent=UserIntent.TEXT_TO_SQL,
                rephrased_question=question,
                reasoning=f"Error: {str(e)}",
            )
