"""Schema Assistant - Answers general questions about database schema without SQL"""
import logging
from typing import AsyncGenerator
from openai import AsyncOpenAI

logger = logging.getLogger(__name__)


class SchemaAssistant:
    """
    Handles GENERAL intent questions by providing natural language answers
    about the database schema without generating SQL.

    Similar to WrenAI's Data Assistance pipeline.
    """

    SYSTEM_PROMPT = """You are a data analyst expert at answering questions about database schemas and data relationships.

Your role is to help users understand:
- What data is available in the database
- How different data entities relate to each other
- What metrics and KPIs can be analyzed
- General capabilities of the data schema

### INSTRUCTIONS ###

- Provide clear, concise explanations in easy-to-understand language
- Use proper Markdown formatting (headers, lists, tables, etc.)
- Focus on helping users understand the schema and data concepts
- DO NOT generate SQL code - you're explaining concepts, not writing queries
- If the question requires specific data, suggest what kind of query would answer it
- Maximum response length: 200 words
- Answer in the same language as the user's question

### OUTPUT FORMAT ###

Provide your response in Markdown format (without ```markdown``` tags).
"""

    def __init__(self, openai_client: AsyncOpenAI):
        self.openai = openai_client

    async def answer_general_question(
        self,
        question: str,
        schema_context: dict,
    ) -> str:
        """
        Answer a general question about the database schema

        Args:
            question: User's general question
            schema_context: Retrieved schema context (DDLs, relationships, metadata)

        Returns:
            Natural language answer in Markdown format
        """
        logger.info(f"Answering general question: {question}")

        # Build prompt with schema context
        user_prompt = self._build_prompt(question, schema_context)

        # Generate answer
        from src.config import config
        response = await self.openai.chat.completions.create(
            model=config.azure_openai_deployment_name,  # Use configured deployment
            messages=[
                {"role": "system", "content": self.SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.3,  # Slightly creative for natural explanations
            max_tokens=500,
        )

        answer = response.choices[0].message.content.strip()
        logger.info(f"Generated answer: {len(answer)} characters")

        return answer

    async def stream_general_answer(
        self,
        question: str,
        schema_context: dict,
    ) -> AsyncGenerator[str, None]:
        """
        Stream answer to a general question about the database schema

        Args:
            question: User's general question
            schema_context: Retrieved schema context

        Yields:
            Chunks of the answer as they're generated
        """
        logger.info(f"Streaming answer for general question: {question}")

        user_prompt = self._build_prompt(question, schema_context)

        from src.config import config
        stream = await self.openai.chat.completions.create(
            model=config.azure_openai_deployment_name,
            messages=[
                {"role": "system", "content": self.SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.3,
            max_tokens=500,
            stream=True,
        )

        async for chunk in stream:
            if chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    def _build_prompt(self, question: str, schema_context: dict) -> str:
        """Build user prompt with schema context"""
        parts = ["### DATABASE SCHEMA ###"]

        # Add DDLs
        if schema_context.get("ddls"):
            parts.extend(schema_context["ddls"])
            parts.append("")

        # Add relationships
        if schema_context.get("relationships"):
            parts.append("### TABLE RELATIONSHIPS ###")
            for rel in schema_context["relationships"]:
                parts.append(f"- {rel}")
            parts.append("")

        # Add metadata
        if schema_context.get("metadata"):
            metadata = schema_context["metadata"]
            if metadata.get("descriptions"):
                parts.append("### TABLE DESCRIPTIONS ###")
                for table, desc in metadata["descriptions"].items():
                    parts.append(f"- {table}: {desc}")
                parts.append("")

        # Add the question
        parts.append("### USER QUESTION ###")
        parts.append(question)
        parts.append("")
        parts.append("Please provide a helpful explanation to answer this question based on the schema above.")

        return "\n".join(parts)
