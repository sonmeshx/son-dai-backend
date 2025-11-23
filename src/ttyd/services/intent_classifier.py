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

    TEXT_TO_SQL = "TEXT_TO_SQL"
    GENERAL = "GENERAL"
    MISLEADING_QUERY = "MISLEADING_QUERY"


class IntentClassificationResult:
    """Result of intent classification"""

    def __init__(self, intent: UserIntent, rephrased_question: str, reasoning: str):
        self.intent = intent
        self.rephrased_question = rephrased_question
        self.reasoning = reasoning


class IntentClassifier:
    """Classify user intent and rephrase follow-up questions"""

    def __init__(self, openai_client: AsyncOpenAI):
        self.openai = openai_client

    async def classify_intent(
        self,
        question: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
    ) -> IntentClassificationResult:
        """
        Classify user intent and rephrase question if needed

        Args:
            question: User's current question
            conversation_history: Previous Q&A pairs for context

        Returns:
            IntentClassificationResult with intent, rephrased question, and reasoning
        """
        logger.info(f"Classifying intent for question: {question}")

        # Build prompts
        system_prompt = IntentClassificationPrompts.SYSTEM_PROMPT
        user_prompt = IntentClassificationPrompts.build_user_prompt(
            question=question,
            conversation_history=conversation_history,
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

            # Validate intent
            try:
                intent = UserIntent(intent_str)
            except ValueError:
                logger.warning(f"Invalid intent: {intent_str}, defaulting to GENERAL")
                intent = UserIntent.GENERAL

            logger.info(f"Intent: {intent}, Rephrased: {rephrased_question}")

            return IntentClassificationResult(
                intent=intent,
                rephrased_question=rephrased_question,
                reasoning=reasoning,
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
