"""Result Summarizer Service - Extract key findings from query results for follow-up context."""
import logging
from typing import Any, Dict, List, Optional

from openai import AsyncOpenAI

from src.config import config

logger = logging.getLogger(__name__)


class ResultSummarizer:
    """
    Summarizes query results into concise findings for conversation context.

    When a user asks a follow-up question like "what are the reasons behind?",
    the system needs to know WHAT the previous results showed. This service
    extracts key findings like:
    - "Headcount increased from 45 to 59 over 6 months"
    - "Largest spike was in November (+8) and December (+6)"
    - "Total revenue was $1.2M, down 15% from last quarter"

    These summaries are stored with the message and fed to subsequent queries
    to provide rich context for follow-up questions.
    """

    def __init__(self, openai_client: AsyncOpenAI):
        self.openai = openai_client

    async def summarize_results(
        self,
        question: str,
        sql: str,
        data: List[Dict[str, Any]],
        max_rows_to_analyze: int = 50,
    ) -> str:
        """
        Generate a concise summary of query results.

        Args:
            question: The original user question
            sql: The SQL that was executed
            data: Query result rows (list of dicts)
            max_rows_to_analyze: Maximum rows to include in analysis

        Returns:
            A concise summary string capturing key findings
        """
        if not data:
            return "Query returned no results."

        # Limit data for analysis
        rows_to_analyze = data[:max_rows_to_analyze]
        total_rows = len(data)

        # Format data for LLM
        data_str = self._format_data_for_analysis(rows_to_analyze, total_rows)

        prompt = f"""Analyze these query results and provide a concise summary of key findings.

QUESTION: {question}

SQL: {sql}

DATA:
{data_str}

Provide a summary that captures:
1. Main metric values and their context
2. Notable trends or patterns (increases, decreases, spikes)
3. Key comparisons if applicable
4. Any outliers or significant data points

FORMAT: Write 1-3 sentences that would help someone understand the results without seeing the data.
Focus on WHAT the data shows, including specific numbers when relevant.

Example summaries:
- "Headcount increased from 45 (June) to 59 (December), with the largest jump in November (+8)."
- "Top 3 hubs by volume: Singapore (45%), Hong Kong (28%), Dubai (15%). Singapore dominates."
- "Revenue declined 15% from $1.4M to $1.2M over the quarter, primarily in Q3."

SUMMARY:"""

        try:
            model_name = config.azure_openai_deployment_name or config.openai_model
            response = await self.openai.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "system", "content": "You are a data analyst who provides concise, factual summaries of query results."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
                max_tokens=200,
                timeout=30.0,
            )
            summary = response.choices[0].message.content.strip()
            logger.info(f"Generated result summary: {summary[:100]}...")
            return summary
        except Exception as e:
            logger.error(f"Error generating result summary: {e}")
            # Fallback: generate basic summary from data
            return self._generate_basic_summary(data, total_rows)

    def _format_data_for_analysis(
        self,
        data: List[Dict[str, Any]],
        total_rows: int,
    ) -> str:
        """Format query results for LLM analysis."""
        if not data:
            return "No data"

        # Get column names
        columns = list(data[0].keys())
        lines = []

        # Header
        lines.append(" | ".join(columns))
        lines.append("-" * 50)

        # Data rows
        for row in data:
            values = [str(row.get(col, "")) for col in columns]
            lines.append(" | ".join(values))

        # Add note if truncated
        if total_rows > len(data):
            lines.append(f"... ({total_rows - len(data)} more rows)")

        return "\n".join(lines)

    def _generate_basic_summary(
        self,
        data: List[Dict[str, Any]],
        total_rows: int,
    ) -> str:
        """Generate a basic summary without LLM (fallback)."""
        if not data:
            return "Query returned no results."

        columns = list(data[0].keys())
        summary_parts = [f"Query returned {total_rows} row(s)"]

        # Try to identify numeric columns and their ranges
        for col in columns:
            values = [row.get(col) for row in data if row.get(col) is not None]
            if values and all(isinstance(v, (int, float)) for v in values):
                min_val = min(values)
                max_val = max(values)
                if min_val != max_val:
                    summary_parts.append(f"{col} ranges from {min_val} to {max_val}")

        return ". ".join(summary_parts) + "."

    async def summarize_from_answer(
        self,
        question: str,
        answer_content: str,
    ) -> str:
        """
        Extract key findings from a natural language answer.

        Used when we have answer_content but no structured data.
        """
        if not answer_content:
            return ""

        prompt = f"""Extract the key factual findings from this answer.

QUESTION: {question}

ANSWER: {answer_content}

Extract ONLY the key data points and findings in 1-2 sentences.
Include specific numbers, trends, and comparisons mentioned.

KEY FINDINGS:"""

        try:
            model_name = config.azure_openai_deployment_name or config.openai_model
            response = await self.openai.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "system", "content": "Extract key factual findings concisely."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
                max_tokens=150,
                timeout=30.0,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            logger.error(f"Error extracting findings from answer: {e}")
            # Return truncated answer as fallback
            return answer_content[:200] + "..." if len(answer_content) > 200 else answer_content
