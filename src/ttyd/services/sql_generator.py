"""SQL Generator Service - Generate SQL using LLM (step 2 of 2-step generation)"""
import logging
import re
from typing import Tuple, List, Dict, Any

from openai import AsyncOpenAI

from src.ttyd.prompts.sql_generation import SQLGenerationPrompts
from src.config import config

logger = logging.getLogger(__name__)


class SQLGenerator:
    """Generate SQL queries using LLM with two-step generation"""

    def __init__(self, openai_client: AsyncOpenAI):
        self.openai = openai_client

    async def generate_sql(
        self,
        question: str,
        ddls: List[str],
        relationships: List[str],
        metadata: Dict[str, Any],
        reasoning_plan: str,
        conversation_history: List[Dict[str, str]] = None,
    ) -> Tuple[str, str]:
        """
        Generate SQL from natural language question using reasoning plan (step 2 of two-step)

        Args:
            question: User's natural language question
            ddls: DDL statements for relevant tables
            relationships: Table relationships
            metadata: Metadata about tables (quality scores, etc.)
            reasoning_plan: Step-by-step reasoning plan (from step 1)
            conversation_history: Previous Q&A pairs for context

        Returns: (sql, reasoning_plan)
        """
        logger.info(f"Generating SQL for question: {question}")
        logger.debug(f"Using reasoning plan:\n{reasoning_plan}")

        system_prompt = SQLGenerationPrompts.SYSTEM_PROMPT
        user_prompt = SQLGenerationPrompts.build_user_prompt(
            question=question,
            ddls=ddls,
            relationships=relationships,
            reasoning_plan=reasoning_plan,
            conversation_history=conversation_history,
        )

        # Use Azure deployment name if configured, otherwise use model name
        model_name = config.azure_openai_deployment_name or config.openai_model

        try:
            logger.info(f"Calling OpenAI API with model: {model_name}")
            response = await self.openai.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0,  # Deterministic SQL generation
                max_tokens=4096,
                timeout=120.0,  # 2 minute timeout
            )
            logger.info(f"Received response from OpenAI API")

            content = response.choices[0].message.content
            sql = self._parse_sql_response(content)

            logger.info(f"Generated SQL: {len(sql)} characters")
            logger.debug(f"SQL:\n{sql}")
        except Exception as e:
            logger.error(f"Error calling OpenAI API for SQL generation: {e}", exc_info=True)
            raise

        # Return SQL and the reasoning plan (not LLM response since it's just SQL)
        return sql, reasoning_plan

    def _parse_sql_response(self, content: str) -> str:
        """Extract SQL from LLM response (markdown code block format)"""
        content_stripped = content.strip()
        logger.debug(f"Parsing SQL response, content length: {len(content_stripped)}")
        logger.debug(f"Content preview: {content_stripped[:200]}...")

        # First check if LLM returned an ERROR response (can't generate SQL)
        if content_stripped.upper().startswith("ERROR:"):
            error_msg = content_stripped[6:].strip()
            raise ValueError(f"Cannot generate SQL: {error_msg}")

        sql = ""

        # Extract SQL from ```sql ... ``` block - find the LAST occurrence
        sql_pattern = r"```sql\s*(.*?)\s*```"
        sql_matches = list(re.finditer(sql_pattern, content, re.DOTALL | re.IGNORECASE))

        if sql_matches:
            sql = sql_matches[-1].group(1).strip()
            logger.debug(f"Extracted SQL from ```sql block, length: {len(sql)}")
            # Check if extracted content is an ERROR message (LLM put error in code block)
            if sql.upper().startswith("ERROR:"):
                error_msg = sql[6:].strip()
                raise ValueError(f"Cannot generate SQL: {error_msg}")
        elif "```" in content:
            # Try generic code block - find the LAST occurrence
            code_pattern = r"```\s*(.*?)\s*```"
            code_matches = list(re.finditer(code_pattern, content, re.DOTALL))
            if code_matches:
                sql = code_matches[-1].group(1).strip()
                logger.debug(f"Extracted SQL from generic code block, length: {len(sql)}")
                # Check if extracted content is an ERROR message
                if sql.upper().startswith("ERROR:"):
                    error_msg = sql[6:].strip()
                    raise ValueError(f"Cannot generate SQL: {error_msg}")
        elif "SQL:" in content:
            # Fallback: extract after SQL: marker
            sql_part = content.split("SQL:")[-1]
            sql = sql_part.strip().replace("```sql", "").replace("```", "").strip()
            logger.debug(f"Extracted SQL after 'SQL:' marker, length: {len(sql)}")
        else:
            # Last resort: use entire content - but warn about it
            logger.warning(f"No SQL format detected, using entire content as SQL")
            sql = content_stripped

        # Final cleanup: remove any remaining markdown artifacts
        sql = self._clean_sql_artifacts(sql)

        # Final check for ERROR message after all extraction and cleanup
        if sql.upper().startswith("ERROR:"):
            error_msg = sql[6:].strip()
            raise ValueError(f"Cannot generate SQL: {error_msg}")

        # Detect fake "message" queries that just return an error explanation as text
        # Pattern: SELECT '...' AS message or SELECT "..." AS message
        sql_upper = sql.upper().strip()
        if re.match(r"^SELECT\s+['\"].*['\"]\s+AS\s+MESSAGE\s*$", sql_upper, re.IGNORECASE | re.DOTALL):
            # Extract the message content
            match = re.search(r"SELECT\s+['\"](.+?)['\"]\s+AS\s+MESSAGE", sql, re.IGNORECASE | re.DOTALL)
            if match:
                error_msg = match.group(1).strip()
                raise ValueError(f"Cannot generate SQL: {error_msg}")

        # Validate that we got actual SQL, not JSON or other formats
        if sql.startswith("{") or sql.startswith("["):
            logger.error(f"Extracted content appears to be JSON, not SQL: {sql[:100]}...")
            raise ValueError(f"Failed to extract SQL from LLM response - received JSON instead of SQL")

        logger.debug(f"Final SQL preview: {sql[:100]}...")
        return sql

    def _clean_sql_artifacts(self, sql: str) -> str:
        """Remove common artifacts that may remain after extraction."""
        # Remove any remaining backticks (markdown code fence remnants)
        sql = sql.replace("```", "")

        # Remove sql/SQL language identifier if at start
        sql = re.sub(r"^sql\s*\n", "", sql, flags=re.IGNORECASE)

        # Remove trailing semicolons (Trino via NATS doesn't like them)
        sql = sql.rstrip(";").rstrip()

        # Remove any "SQL:" prefix if still present
        if sql.upper().startswith("SQL:"):
            sql = sql[4:].strip()

        return sql
