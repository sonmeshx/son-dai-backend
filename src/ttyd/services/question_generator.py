"""Question Generator Service - Generates suggested and recommended questions"""
import logging
from typing import List, Optional
from openai import AsyncOpenAI

from src.ttyd.database.repository import TTYDRepository
from src.config import config

logger = logging.getLogger(__name__)


class QuestionGenerator:
    """Generate suggested and recommended questions based on context"""

    def __init__(self, openai_client: AsyncOpenAI, repository: TTYDRepository):
        self.openai = openai_client
        self.repository = repository

    async def generate_suggested_questions(
        self,
        schema_context: str,
        dashboard_context: Optional[str] = None,
        max_questions: int = 5,
    ) -> List[dict]:
        """
        Generate suggested questions for a new conversation.

        Args:
            schema_context: Available database schema/tables
            dashboard_context: Optional context about dashboards/tiles
            max_questions: Maximum number of questions to generate

        Returns:
            List of {question, category, sql} dicts
        """
        context_parts = [f"Available data:\n{schema_context}"]
        if dashboard_context:
            context_parts.append(f"\nDashboard context:\n{dashboard_context}")

        prompt = f"""Based on the available data schema, generate {max_questions} insightful questions
that a business user might want to ask.

{chr(10).join(context_parts)}

Generate questions that:
1. Are relevant to the data available
2. Would provide useful business insights
3. Are varied in complexity (mix of simple counts and complex analysis)
4. Cover different aspects of the data

Return as JSON array with format:
[
  {{"question": "...", "category": "overview|trend|comparison|detail", "sql": "optional SQL hint"}}
]

Return ONLY the JSON array, no other text."""

        try:
            model_name = config.azure_openai_deployment_name or config.openai_model
            response = await self.openai.chat.completions.create(
                model=model_name,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7,
                max_tokens=1000,
            )

            content = response.choices[0].message.content.strip()
            # Parse JSON response
            import json
            questions = json.loads(content)
            return questions[:max_questions]

        except Exception as e:
            logger.error(f"Error generating suggested questions: {e}")
            return []

    async def generate_thread_recommendations(
        self,
        thread_id: int,
        max_questions: int = 3,
    ) -> List[dict]:
        """
        Generate follow-up question recommendations based on conversation history.

        Args:
            thread_id: Thread to generate recommendations for
            max_questions: Maximum number of questions to generate

        Returns:
            List of {question, category} dicts
        """
        # Get conversation history
        history = await self.repository.get_conversation_history(thread_id, limit=10)
        if not history:
            return []

        # Build conversation context
        conversation = []
        for turn in history:
            conversation.append(f"Q: {turn['question']}")
            if turn.get('result_summary'):
                conversation.append(f"Result: {turn['result_summary']}")
            elif turn.get('sql'):
                conversation.append(f"SQL: {turn['sql'][:200]}...")

        prompt = f"""Based on this conversation history, suggest {max_questions} relevant follow-up questions:

{chr(10).join(conversation)}

Generate questions that:
1. Build on previous questions and answers
2. Dig deeper into interesting findings
3. Explore related aspects of the data
4. Are natural follow-ups to the conversation

Return as JSON array with format:
[
  {{"question": "...", "category": "follow-up|drill-down|related|comparison"}}
]

Return ONLY the JSON array, no other text."""

        try:
            model_name = config.azure_openai_deployment_name or config.openai_model
            response = await self.openai.chat.completions.create(
                model=model_name,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7,
                max_tokens=500,
            )

            content = response.choices[0].message.content.strip()
            import json
            questions = json.loads(content)
            return questions[:max_questions]

        except Exception as e:
            logger.error(f"Error generating thread recommendations: {e}")
            return []

    async def generate_instant_recommendations(
        self,
        previous_questions: List[str],
        schema_context: Optional[str] = None,
        max_questions: int = 3,
    ) -> List[dict]:
        """
        Generate instant question recommendations based on previous questions.

        Args:
            previous_questions: List of previously asked questions
            schema_context: Optional schema context
            max_questions: Maximum number of questions

        Returns:
            List of {question, category} dicts
        """
        prev_q = "\n".join([f"- {q}" for q in previous_questions[-5:]])

        context = ""
        if schema_context:
            context = f"\nAvailable data context:\n{schema_context}\n"

        prompt = f"""Based on these previously asked questions:
{prev_q}
{context}
Suggest {max_questions} related questions the user might want to ask next.

Generate questions that:
1. Are related to the previous questions
2. Explore different angles or dimensions
3. Provide complementary insights

Return as JSON array with format:
[
  {{"question": "...", "category": "related|alternative|deeper"}}
]

Return ONLY the JSON array, no other text."""

        try:
            model_name = config.azure_openai_deployment_name or config.openai_model
            response = await self.openai.chat.completions.create(
                model=model_name,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7,
                max_tokens=500,
            )

            content = response.choices[0].message.content.strip()
            import json
            questions = json.loads(content)
            return questions[:max_questions]

        except Exception as e:
            logger.error(f"Error generating instant recommendations: {e}")
            return []
