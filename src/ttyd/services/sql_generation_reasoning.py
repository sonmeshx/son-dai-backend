"""SQL Generation Reasoning Service - Generate reasoning plan (step 1 of 2-step)"""
import logging
from typing import List, Dict, Any

from openai import AsyncOpenAI

from src.ttyd.prompts.sql_generation_reasoning import SQLGenerationReasoningPrompts
from src.config import config

logger = logging.getLogger(__name__)


class SQLReasoningGenerator:
    """Generate reasoning plans for SQL generation (step 1 of two-step)"""

    def __init__(self, openai_client: AsyncOpenAI):
        self.openai = openai_client

    async def generate_reasoning(
        self,
        question: str,
        ddls: List[str],
        relationships: List[str],
        metadata: Dict[str, Any],
        conversation_history: List[Dict[str, str]] = None,
        additional_context: str = None,
    ) -> str:
        """
        Generate step-by-step reasoning plan for SQL generation

        Args:
            question: The user's question
            ddls: DDL statements for relevant tables
            relationships: Table relationships
            metadata: Table metadata (quality scores, owners)
            conversation_history: Previous conversation for context
            additional_context: Additional context (e.g., dashboard/tile info)

        Returns: reasoning plan as markdown text
        """
        logger.info(f"Generating reasoning plan for question: {question}")

        system_prompt = SQLGenerationReasoningPrompts.SYSTEM_PROMPT
        user_prompt = SQLGenerationReasoningPrompts.build_user_prompt(
            question=question,
            ddls=ddls,
            relationships=relationships,
            metadata=metadata,
            conversation_history=conversation_history,
        )

        # Append additional context if provided
        if additional_context:
            user_prompt += f"\n\nAdditional context:\n{additional_context}"

        # Use Azure deployment name if configured, otherwise use model name
        model_name = config.azure_openai_deployment_name or config.openai_model

        try:
            logger.info(f"Calling OpenAI API with model: {model_name} for reasoning")
            response = await self.openai.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.1,  # Low temperature for consistent reasoning
                max_tokens=2000,
                timeout=120.0,  # 2 minute timeout
            )
            logger.info(f"Received reasoning response from OpenAI API")

            reasoning_plan = response.choices[0].message.content.strip()

            logger.info(f"Generated reasoning plan with {len(reasoning_plan)} characters")
            logger.debug(f"Reasoning plan:\n{reasoning_plan}")

            return reasoning_plan
        except Exception as e:
            logger.error(f"Error calling OpenAI API for reasoning generation: {e}", exc_info=True)
            raise
