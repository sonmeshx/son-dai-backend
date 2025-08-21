import re
import logging
from typing import List, Dict, Any, Optional, Tuple
from models.data import Product
from config import config
from text2sql.llm_provider import LLMProvider, create_llm_provider, LLMRequestError
from services.trino_runner import TrinoRunner
from text2sql.prompts import sqlcoder_prompt, claude_prompt, default_prompt
import datetime
import time
import uuid
import asyncio
import json
from collections import defaultdict
from utils.sql_validation import validate_table_name, validate_column_name
from fastapi import HTTPException
from services.conversation_service import conversation_service, MessageRole
from text2sql.conversation_utils import generate_table_title

# Set up logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Constants
DISTINCT_VALUES_LIMIT = 250  # Maximum number of distinct values to return
DISTINCT_VALUES_CACHE_TTL = 300  # Cache TTL in seconds (5 minutes)


class TextToSQL:
    def __init__(self, products: List[Product], llm_provider: LLMProvider = None):
        """
        Initialize the Text-to-SQL converter

        Args:
            products: List of Product objects
            llm_provider: LLM provider to use (default: create based on config)
        """
        self.products = products
        self.llm_provider = llm_provider or create_llm_provider(
            config.llm_provider_type
        )

        logger.info(
            f"Initializing TextToSQL with LLM provider: {type(self.llm_provider).__name__}"
        )

        # Create a schema description for the prompt
        self.schema_descriptions = self._create_schema_descriptions()

        # Initialize chat history
        self.chat_history = []

        # Generate a unique schema ID for this session
        self.schema_id = str(uuid.uuid4())

        # Add system message with schema information
        self._initialize_chat_history()

        # Initialize cache for distinct values
        self.distinct_values_cache = {}

        # Create a shared TrinoRunner for all queries
        self.trino_runner = TrinoRunner(query_timeout=config.trino_query_timeout)
        logger.info("Created shared TrinoRunner instance")

    def _create_schema_descriptions(self) -> str:
        """Create a user-friendly description of the schemas"""
        schema_desc = ""
        for product in self.products:
            schema_desc += f"Product name: {product.name}, table name: {product.table_name}, Columns: "

            for field in product.data_schema:
                schema_desc += f" * {field.name}: {field.data_type.value}"

            schema_desc += "\n\n"

        return schema_desc

    def _initialize_chat_history(self):
        """Initialize the chat history with a model-specific system message"""
        system_prompt = self._create_model_specific_prompt()
        self.chat_history = [{"role": "system", "content": system_prompt}]

        # Log the schema information for debugging (but don't store in database)
        if hasattr(self, "conversation_id") and self.conversation_id:
            logger.info(f"Initialized chat history with schema_id: {self.schema_id}")
            logger.info(
                f"Schema description length: {len(self.schema_descriptions)} characters"
            )

    def _create_model_specific_prompt(self) -> str:
        """Create a model-specific system prompt based on the LLM provider and model"""

        # Get the provider type and model name
        provider_type = type(self.llm_provider).__name__
        model_name = getattr(self.llm_provider, "model_name", "").lower()

        logger.info(
            f"Creating prompt for provider: {provider_type}, model: {model_name}"
        )

        # Get the base prompt based on the model
        if "sqlcoder" in model_name:
            base_prompt = sqlcoder_prompt.create_prompt(self.schema_descriptions)
        elif "claude" in model_name:
            base_prompt = claude_prompt.create_prompt(self.schema_descriptions)
        else:
            base_prompt = default_prompt.create_prompt(self.schema_descriptions)

        # Add schema ID to the prompt
        prompt_with_id = f"""SCHEMA_ID: {self.schema_id}

{base_prompt}

When referencing the database schema in future messages, use the SCHEMA_ID provided above instead of including the full schema again."""

        return prompt_with_id

    def _clean_sql_query(self, sql: str) -> str:
        """Clean up the SQL query to prevent common issues with Trino execution"""
        logger.info(f"Cleaning SQL query: {sql}")

        # Remove trailing semicolons which can cause Trino client to fail
        sql = sql.strip()
        if sql.endswith(";"):
            sql = sql[:-1]
            logger.info("Removed trailing semicolon from SQL query")

        # Remove any trailing whitespace
        sql = sql.strip()

        # Check if we need to add a LIMIT clause
        # We'll avoid adding LIMIT to queries that clearly return a single value (aggregates)
        sql_lower = sql.lower()

        # Skip adding LIMIT for queries that:
        # 1. Already have a LIMIT clause
        # 2. Are aggregate queries without GROUP BY (likely returning a single row)
        # 3. Contain COUNT(*), SUM(), MIN(), MAX(), AVG() without GROUP BY (single value)
        has_limit = "limit " in sql_lower
        has_group_by = "group by" in sql_lower
        is_aggregate_query = (
            any(agg in sql_lower for agg in ["count(", "sum(", "min(", "max(", "avg("])
            and not has_group_by
        )
        is_describe_query = sql_lower.startswith("describe ") or sql_lower.startswith(
            "show "
        )

        if not has_limit and not is_aggregate_query and not is_describe_query:
            # Add LIMIT 100 to queries that might return multiple rows
            sql = f"{sql} LIMIT 100"
            logger.info(
                "Added LIMIT 100 to SQL query to prevent excessive data retrieval"
            )

        logger.info(f"Cleaned SQL query: {sql}")
        return sql

    async def generate_sql(
        self, query: str, reset_chat: bool = False, query_building_steps: list = None
    ) -> Dict:
        """
        Generate SQL from a natural language query

        Args:
            query: Natural language query
            reset_chat: Whether to reset the chat history before generating SQL
            query_building_steps: Optional list to store query building steps for UI

        Returns:
            Dictionary containing the SQL query, explanation, and token usage
        """
        if reset_chat:
            logger.info("Resetting chat history")
            self._initialize_chat_history()

        logger.info(f"Generating SQL for query: {query}")

        # Prepare the user message
        user_message = query
        if len(self.chat_history) <= 1:  # Only system message exists
            # This is the first user message, use the original query
            pass
        else:
            # For subsequent messages, add a reference to the schema
            user_message = (
                f"Using SCHEMA_ID: {self.schema_id}, answer the following: {query}"
            )

        # Use a temporary chat history for this specific query
        temp_chat_history = self.chat_history.copy()  # Keep the history for context
        temp_chat_history.append({"role": "user", "content": user_message})

        try:
            # Get initial response from LLM
            response, tokens = self.llm_provider.generate_response(temp_chat_history)
            logger.info(f"Raw response from LLM: {response[:200]}...")

            # Process distinct values if needed
            (
                new_response,
                new_tokens,
                values_processed,
            ) = await self._extract_and_process_distinct_values(
                response, temp_chat_history, tokens, query_building_steps
            )

            response = new_response
            tokens = new_tokens

            # Parse the response to extract SQL and explanation
            result = self._parse_response(response)

            # Add token usage to the result
            result["tokens_used"] = tokens

            # Clean the SQL query if it exists
            if result.get("is_sql_response", False):
                result["sql"] = self._clean_sql_query(result["sql"])
                logger.info(f"Parsed SQL: {result['sql']}")
            else:
                logger.info("Parsed informational response (no SQL)")

            # Update the main chat history only if we want to maintain context
            if not reset_chat:
                self.chat_history.append({"role": "user", "content": user_message})
                self.chat_history.append({"role": "assistant", "content": response})

            return result
        except LLMRequestError as e:
            logger.error(f"LLM request failed: {e}")
            return {
                "sql": "",
                "explanation": f"Error: {e}",
                "full_response": f"Error: {e}",
                "tokens_used": 0,
                "is_sql_response": False,
            }

    def _parse_response(self, response: str) -> Dict:
        """Parse the LLM response to extract SQL and explanation"""
        # Extract SQL query
        sql_match = re.search(r"```sql\n(.*?)\n```", response, re.DOTALL)

        # Check if we found an SQL query
        if sql_match:
            sql_query = sql_match.group(1).strip()

            # Extract explanation after the SQL block
            explanation_match = re.search(r"Explanation:(.*?)$", response, re.DOTALL)
            explanation = (
                explanation_match.group(1).strip()
                if explanation_match
                else "No explanation provided"
            )

            return {
                "sql": sql_query,
                "explanation": explanation,
                "full_response": response,
                "is_sql_response": True,
            }
        else:
            # No SQL found - treat as an informational response
            logger.info("No SQL found in response - treating as informational response")

            # For informational responses, the entire response is the explanation
            cleaned_response = response.strip()

            return {
                "sql": "",  # Empty SQL for informational responses
                "explanation": cleaned_response,
                "full_response": response,
                "is_sql_response": False,
            }

    def reset_chat(self):
        """Reset the chat history to start a new conversation"""
        # Generate a new schema ID for the new conversation
        self.schema_id = str(uuid.uuid4())
        # Initialize chat history with new schema ID
        self._initialize_chat_history()
        self.llm_provider.reset()

    def clear_cache(self):
        """Clear the distinct values cache"""
        logger.info("Clearing distinct values cache")
        self.distinct_values_cache = {}

    def _round_numeric_values(self, value, decimal_places=3):
        """
        Helper method to round numeric values to specified decimal places

        Args:
            value: The value to round (if numeric)
            decimal_places: Number of decimal places to round to

        Returns:
            Rounded value if numeric, otherwise original value
        """
        if isinstance(value, (float, int)):
            return round(float(value), decimal_places)
        return value

    def _process_result_row(self, row, decimal_places=3):
        """
        Process a result row, rounding any numeric values and converting date objects to datetime

        Args:
            row: Dictionary containing column names and values
            decimal_places: Number of decimal places to round to

        Returns:
            Processed row with numeric values rounded and dates converted to datetime
        """
        if not row:
            return {}

        processed_row = {}
        for key, value in row.items():
            # Round numeric values
            if isinstance(value, (float, int)):
                processed_row[key] = self._round_numeric_values(value, decimal_places)
            # Convert date objects to datetime objects
            elif isinstance(value, datetime.date) and not isinstance(
                value, datetime.datetime
            ):
                processed_row[key] = datetime.datetime.combine(
                    value, datetime.datetime.min.time()
                )
            # Handle all other types
            else:
                processed_row[key] = value

        return processed_row

    def _create_error_response(self, error_message: str, sql: str = "") -> Dict:
        """
        Create a standardized error response

        Args:
            error_message: The error message
            sql: Optional SQL query that caused the error

        Returns:
            Error response dictionary
        """
        logger.error(f"Error in SQL operation: {error_message}")

        # Add error feedback to chat history if SQL is provided
        if sql:
            self._add_error_feedback(sql, error_message)

        return {"result_type": "error", "error": error_message, "success": False}

    async def execute_sql(self, sql: str, user_query: str = "") -> Dict:
        """Execute the generated SQL query using TrinoRunner"""
        logger.info(f"Executing SQL query: {sql}")

        try:
            # Determine the type of query result we expect
            sql_lower = sql.lower().strip()

            # For queries that return a single value (e.g., COUNT, SUM)
            if (
                "count(" in sql_lower
                or "sum(" in sql_lower
                or "avg(" in sql_lower
                or "min(" in sql_lower
                or "max(" in sql_lower
            ) and "group by" not in sql_lower:
                logger.info("Query appears to return a single value")
                try:
                    success, result = await self.trino_runner.get_single_value(sql)
                    if success:
                        logger.info(
                            f"Single value result: {result}, type={type(result)}"
                        )

                        # Round numeric results
                        rounded_result = self._round_numeric_values(result)
                        if isinstance(result, (float, int)):
                            logger.info(
                                f"Rounded numeric result to 3 decimal places: {rounded_result}"
                            )

                        # Generate title for single value result
                        table_title = (
                            generate_table_title(user_query, sql)
                            if user_query
                            else "Query Result"
                        )

                        return {
                            "result_type": "single_value",
                            "value": rounded_result,
                            "title": table_title,
                            "success": True,
                        }
                    else:
                        logger.warning(
                            f"Failed to get single value: {result}, falling back to multiple rows"
                        )
                        # If it fails, fall back to multiple rows
                        pass
                except Exception as e:
                    logger.warning(
                        f"Error getting single value: {e}, falling back to multiple rows"
                    )
                    # If it fails, fall back to multiple rows
                    pass

            # For queries that might return single rows, we'll use multiple_rows for all now
            # Default: assume multiple rows
            logger.info("Executing query for multiple rows")
            success, results = await self.trino_runner.get_multiple_rows(sql)

            if success:
                logger.info(f"Multiple rows result: {len(results)} rows returned")

                # Process results with numeric rounding
                processed_results = [self._process_result_row(row) for row in results]

                # Generate title for table result
                table_title = (
                    generate_table_title(user_query, sql)
                    if user_query
                    else "Query Results"
                )

                return {
                    "result_type": "multiple_rows",
                    "rows": processed_results,
                    "row_count": len(processed_results),
                    "title": table_title,
                    "success": True,
                }
            else:
                # If we got an error, return it
                return self._create_error_response(results, sql)

        except Exception as e:
            return self._create_error_response(str(e), sql)

    def _create_error_feedback(self, sql: str, error_message: str) -> str:
        """
        Create error feedback message for the LLM

        Args:
            sql: The SQL query that caused the error
            error_message: The error message from Trino

        Returns:
            Formatted error feedback message
        """
        return f"""The SQL query resulted in an error when executed:

```sql
{sql}
```

Error message:
{error_message}

Please correct the SQL query to fix this error. Common issues include:
1. Incorrect table or column names
2. Syntax errors
3. Type mismatches
4. Missing JOIN conditions
5. Unsupported functions or operators
6. Semicolons at the end of queries (DO NOT include semicolons)

Please provide a corrected query that addresses this error."""

    def _add_error_feedback(self, sql: str, error_message: str):
        """
        Add error feedback to the chat history to help the model learn from mistakes

        Args:
            sql: The SQL query that caused the error
            error_message: The error message from Trino
        """
        feedback = self._create_error_feedback(sql, error_message)

        # Add the feedback as a user message in the chat history with schema ID reference
        feedback_with_schema_id = f"Using SCHEMA_ID: {self.schema_id}, please fix the following SQL query:\n\n{feedback}"
        self.chat_history.append({"role": "user", "content": feedback_with_schema_id})

        # Store error feedback in database if conversation_id is available
        if hasattr(self, "conversation_id") and self.conversation_id:
            asyncio.create_task(
                conversation_service.add_message(
                    conversation_id=self.conversation_id,
                    user_id=self.user_id,
                    role=MessageRole.TOOL,
                    content=feedback_with_schema_id,
                    tool_name="error_feedback",
                    tool_input={"sql": sql, "error_message": error_message},
                )
            )

    async def fix_sql_error(self, sql: str, error_message: str) -> Dict:
        """
        Ask the model to fix an SQL query that resulted in an error

        Args:
            sql: The SQL query that caused the error
            error_message: The error message from Trino

        Returns:
            Dictionary containing the fixed SQL query, explanation, and token usage
        """
        logger.info(f"Attempting to fix SQL query: {sql}")
        logger.info(f"Error message: {error_message}")

        # Create a temporary chat history for this fix request
        temp_chat_history = [self.chat_history[0]]  # Keep only the system message

        # Add error feedback with schema ID reference
        feedback = self._create_error_feedback(sql, error_message)
        # Add schema ID reference to help the model remember the schema
        feedback_with_schema_id = f"Using SCHEMA_ID: {self.schema_id}, please fix the following SQL query:\n\n{feedback}"
        temp_chat_history.append({"role": "user", "content": feedback_with_schema_id})

        try:
            # Get the model's response
            response, tokens = self.llm_provider.generate_response(temp_chat_history)
            logger.info(f"Raw fix response from LLM: {response[:200]}...")

            # Handle distinct value requests if needed
            while True:
                (
                    new_response,
                    new_tokens,
                    values_processed,
                ) = await self._extract_and_process_distinct_values(
                    response, temp_chat_history, tokens
                )

                if not values_processed:
                    break

                response = new_response
                tokens = new_tokens

            # Parse the response to extract the fixed SQL and explanation
            result = self._parse_response(response)
            logger.info(f"Parsed fixed SQL: {result['sql']}")

            # Clean the SQL query
            result["sql"] = self._clean_sql_query(result["sql"])

            # Add token usage to the result
            result["tokens_used"] = tokens

            return result
        except LLMRequestError as e:
            logger.error(f"LLM request failed during SQL fix: {e}")
            return {
                "sql": "Failed to generate SQL",
                "explanation": f"Error connecting to the language model: {e}",
                "full_response": f"Error: {e}",
                "retry_suggested": True,
                "connection_error": True,
                "tokens_used": 0,
            }

    async def generate_and_execute_with_retry(
        self,
        query: str,
        max_retries: int = 2,
        reset_chat: bool = True,
        query_building_steps: list = None,
    ) -> Dict:
        """
        Generate SQL from natural language, execute it, and retry with feedback if it fails

        Args:
            query: Natural language query
            max_retries: Maximum number of retry attempts (default: 2)
            reset_chat: Whether to reset the chat history before generating SQL
            query_building_steps: Optional list to store query building steps for UI

        Returns:
            Dictionary containing the SQL, explanation, query results, and token usage
        """
        logger.info(f"Generating and executing SQL with retry for query: {query}")
        logger.info(f"Max retries: {max_retries}")

        # Generate initial SQL
        result = await self.generate_sql(
            query, reset_chat=reset_chat, query_building_steps=query_building_steps
        )
        sql = result.get("sql", "")
        explanation = result.get("explanation", "")
        total_tokens = result.get("tokens_used", 0)
        is_sql_response = result.get("is_sql_response", False)

        # Handle informational response (not SQL)
        if not is_sql_response:
            logger.info("Received informational response, not executing SQL")
            return {
                "sql": "",
                "explanation": explanation,
                "execution_result": {
                    "result_type": "information",
                    "value": explanation,
                    "success": True,
                },
                "retries": 0,
                "tokens_used": total_tokens,
                "is_sql_response": False,
            }

        # Check if SQL generation failed
        if not sql:
            logger.error("SQL generation failed")
            return {
                "sql": sql,
                "explanation": explanation,
                "execution_result": {
                    "result_type": "error",
                    "error": "Failed to generate valid SQL query. Please try again or rephrase your question.",
                    "success": False,
                    "retry_suggested": True,
                },
                "retries": 0,
                "tokens_used": total_tokens,
                "is_sql_response": True,
            }

        logger.info(f"Initial SQL: {sql}")

        # Try to execute the SQL
        execution_result = await self.execute_sql(sql, query)

        # If execution failed and retries are allowed, try to fix the SQL
        retries = 0
        while not execution_result["success"] and retries < max_retries:
            retries += 1
            logger.info(f"Execution failed. Retry attempt {retries}/{max_retries}")

            # Get the error message
            error_message = execution_result["error"]

            # Check if it was a timeout error
            if "timed out" in error_message.lower():
                logger.warning("Query timed out - modifying to be more efficient")
                # For timeouts, provide a specific instruction to optimize the query
                fixed_result = await self.fix_sql_error(
                    sql,
                    f"Query timed out after {config.trino_query_timeout} seconds. Please optimize the query to be more efficient. Consider: 1) Limiting the result set 2) Reducing JOINs 3) Adding more selective WHERE conditions 4) Using simpler expressions",
                )
            else:
                # Ask the model to fix the SQL for other errors
                fixed_result = await self.fix_sql_error(sql, error_message)

            # Update SQL and explanation
            sql = fixed_result.get("sql", "")
            explanation = fixed_result.get("explanation", "")
            total_tokens += fixed_result.get("tokens_used", 0)

            # Check if SQL fix failed
            if not sql:
                logger.error("SQL fix failed")
                return {
                    "sql": sql,
                    "explanation": explanation,
                    "execution_result": {
                        "result_type": "error",
                        "error": "Failed to fix SQL query. Please try again or rephrase your question.",
                        "success": False,
                        "retry_suggested": True,
                    },
                    "retries": retries,
                    "tokens_used": total_tokens,
                    "is_sql_response": True,
                }

            logger.info(f"Fixed SQL (attempt {retries}): {sql}")

            # Try to execute the fixed SQL
            execution_result = await self.execute_sql(sql, query)

        if execution_result["success"]:
            logger.info("SQL execution successful")
            if retries > 0:
                logger.info(f"Fixed after {retries} retries")
        else:
            logger.error("SQL execution failed after all retry attempts")
            # Add retry suggestion for failed execution after all attempts
            execution_result["retry_suggested"] = True
            execution_result["error"] = (
                f"{execution_result.get('error', '')}. Please try again or rephrase your question."
            )

        # Return the final result with total token usage
        return {
            "sql": sql,
            "explanation": explanation,
            "execution_result": execution_result,
            "retries": retries,
            "tokens_used": total_tokens,
            "is_sql_response": True,
        }

    def _cleanup_cache(self):
        """Remove expired entries from the distinct values cache"""
        current_time = time.time()
        expired_keys = []

        # Find all expired keys
        for key, entry in self.distinct_values_cache.items():
            if current_time - entry["time"] >= DISTINCT_VALUES_CACHE_TTL:
                expired_keys.append(key)

        # Remove expired entries
        for key in expired_keys:
            del self.distinct_values_cache[key]

        if expired_keys:
            logger.info(
                f"Removed {len(expired_keys)} expired entries from distinct values cache"
            )

    async def get_distinct_values(
        self, table_name: str, column_name: str, limit: int = DISTINCT_VALUES_LIMIT
    ) -> Tuple[List[str], bool]:
        """
        Get distinct values for a column in a table

        Args:
            table_name: Name of the table (can be qualified or unqualified)
            column_name: Name of the column
            limit: Maximum number of values to return

        Returns:
            Tuple of (list of distinct values, boolean indicating if there are more values)

        Raises:
            HTTPException: If table or column name is invalid
        """
        # Find the correct fully qualified table name from our products
        qualified_table_name = None

        # First try exact match
        for product in self.products:
            if product.table_name == table_name:
                qualified_table_name = product.table_name
                break

        # If no exact match, try matching the table name part (for cases where LLM uses unqualified names)
        if not qualified_table_name:
            for product in self.products:
                if product.table_name:
                    # Extract the actual table name from qualified name like: iceberg.foundation."table_name"
                    # Handle both quoted and unquoted table names
                    table_parts = product.table_name.split(".")
                    if len(table_parts) >= 3:  # catalog.schema.table format
                        actual_table = table_parts[-1].strip("\"'")
                        if (
                            actual_table == table_name
                            or actual_table == table_name.strip("\"'")
                        ):
                            qualified_table_name = product.table_name
                            break
                    elif len(table_parts) == 1:  # Just the table name
                        actual_table = table_parts[0].strip("\"'")
                        if (
                            actual_table == table_name
                            or actual_table == table_name.strip("\"'")
                        ):
                            qualified_table_name = product.table_name
                            break

        # If still no match, use the original table name but log a warning
        if not qualified_table_name:
            qualified_table_name = table_name
            logger.warning(
                f"Could not find qualified table name for '{table_name}', using as-is. Available tables: {[p.table_name for p in self.products]}"
            )
        else:
            logger.info(
                f"Mapped table name '{table_name}' to qualified name '{qualified_table_name}'"
            )

        # Validate table and column names
        safe_table_name = validate_table_name(qualified_table_name)
        if not safe_table_name:
            raise HTTPException(
                status_code=400, detail=f"Invalid table name: {qualified_table_name}"
            )

        safe_column_name = validate_column_name(column_name)
        if not safe_column_name:
            raise HTTPException(
                status_code=400, detail=f"Invalid column name: {column_name}"
            )

        try:
            # Build and execute the query - request one more than limit to check if there are more
            query = f"""
            SELECT DISTINCT "{safe_column_name}" 
            FROM {safe_table_name} 
            WHERE "{safe_column_name}" IS NOT NULL 
            ORDER BY "{safe_column_name}" 
            LIMIT {limit + 1}
            """
            logger.info(f"Distinct values query: {query}")

            try:
                success, results = await self.trino_runner.get_multiple_rows(query)

                if not success:
                    logger.error(
                        f"Query failed when getting distinct values: {results}"
                    )
                    return ["No data available for this column"], False

                # Extract values from the result rows
                # Handle case where column name might be returned in a different format
                values = []

                if not results:
                    logger.warning(f"No results returned for distinct values query")
                    return ["No data available for this column"], False

                # Log column names in the first row for debugging
                if results and len(results) > 0:
                    logger.info(f"Result columns: {list(results[0].keys())}")

                # Try to extract values using different possible column name variants
                for row in results:
                    if not row:
                        continue

                    value = None

                    # Try with the short column name first
                    if safe_column_name in row and row[safe_column_name] is not None:
                        value = row[safe_column_name]
                    # Try with lowercase column name
                    elif (
                        safe_column_name.lower() in row
                        and row[safe_column_name.lower()] is not None
                    ):
                        value = row[safe_column_name.lower()]
                    # Try with the full column name if provided
                    elif column_name in row and row[column_name] is not None:
                        value = row[column_name]
                    # Fallback to the first value in the row if there's only one column
                    elif len(row) == 1:
                        value = next(iter(row.values()))

                    if value is not None:
                        values.append(str(value))

                # Check if there are more values than the limit
                has_more = len(values) > limit

                # Only return up to the limit
                if has_more:
                    values = values[:limit]

                logger.info(
                    f"Found {len(values)} distinct values for {table_name}.{column_name} (has_more: {has_more})"
                )

                # Store in cache
                self.distinct_values_cache[
                    f"{safe_table_name}.{safe_column_name}.{limit}"
                ] = {"values": values, "has_more": has_more, "time": time.time()}

                return values, has_more
            except Exception as e:
                logger.error(
                    f"Error getting distinct values for {table_name}.{column_name}: {e}"
                )
                logger.error(f"Query was: {query}")
                return ["No data available for this column"], False
        except Exception as e:
            logger.error(
                f"Unexpected error getting distinct values for {table_name}.{column_name}: {e}"
            )
            return ["No data available for this column"], False

    async def _extract_and_process_distinct_values(
        self, response, temp_chat_history, tokens=0, query_building_steps=None
    ):
        """
        Helper method to handle distinct value extraction and processing

        Args:
            response: The LLM response to process
            temp_chat_history: The temporary chat history to update
            tokens: The current token count to update
            query_building_steps: Optional list to store query building steps for UI

        Returns:
            Tuple containing:
            - Updated response
            - Updated token count
            - Boolean indicating if values were processed
        """
        # Match patterns with various quoting styles in different DB naming conventions
        distinct_values_match = re.search(
            r'DISTINCT_VALUES_NEEDED:\s*(?:([`"\w\.]+)\.)?([`"\w\.]+)\.([`"\w]+)',
            response,
        )

        if not distinct_values_match:
            return response, tokens, False

        # Extract parts - schema is optional, table and column are required
        schema = distinct_values_match.group(1)
        table_part = distinct_values_match.group(2)
        column_name = distinct_values_match.group(3)

        # Clean any extra quotes that might be present
        if schema:
            schema = schema.strip("`\"'")
        table_part = table_part.strip("`\"'")
        column_name = column_name.strip("`\"'")

        # Construct the full table name (with schema if provided)
        table_name = f"{schema}.{table_part}" if schema else table_part

        context_info = "SQL fix" if "fix" in temp_chat_history[-1]["content"] else ""
        logger.info(
            f"Distinct values needed for {context_info} {table_name}.{column_name}"
        )

        # Get distinct values
        values, has_more = await self.get_distinct_values(table_name, column_name)

        if not values:
            return response, tokens, False

        # Add to query building steps if provided
        if query_building_steps is not None:
            query_building_steps.append(
                {
                    "type": "distinct_values",
                    "table": table_name,
                    "column": column_name,
                    "values": values,
                    "has_more": has_more,
                    "timestamp": datetime.datetime.now(),
                }
            )

        # Format values for prompt
        values_str = ", ".join(values)
        has_more_message = (
            "\n\nThere are more values than shown here." if has_more else ""
        )

        # Check if this is the "No data" message
        if len(values) == 1 and values[0].startswith("No data"):
            distinct_values_message = f"""I couldn't find any distinct values for {table_name}.{column_name}.
This could be because the column doesn't exist, the table is empty, or all values are NULL."""
        else:
            # Customize message based on context
            if "fix" in temp_chat_history[-1]["content"]:
                usage_instruction = "correct your SQL query based on the error message"
            else:
                usage_instruction = (
                    "help formulate your SQL query based on the user's request"
                )

            distinct_values_message = f"""Here are the distinct values for {table_name}.{column_name}:
{values_str}{has_more_message}

Please use these values to {usage_instruction}."""

        # Store tool message in database if conversation_id is available
        if hasattr(self, "conversation_id") and self.conversation_id:
            asyncio.create_task(
                conversation_service.add_message(
                    conversation_id=self.conversation_id,
                    user_id=self.user_id,
                    role=MessageRole.TOOL,
                    content=distinct_values_message,
                    tool_name="get_distinct_values",
                    tool_input={"table_name": table_name, "column_name": column_name},
                    tool_output={"values": values, "has_more": has_more},
                )
            )

        # Add distinct values to temporary chat history
        temp_chat_history.append({"role": "assistant", "content": response})
        temp_chat_history.append({"role": "user", "content": distinct_values_message})

        # Get a new response with the distinct values information
        new_response, new_tokens = self.llm_provider.generate_response(
            temp_chat_history
        )
        updated_tokens = tokens + new_tokens
        logger.info(f"Response with distinct values: {new_response[:200]}...")

        return new_response, updated_tokens, True

    async def cleanup(self):
        """Clean up resources used by the TextToSQL converter"""
        logger.info("Cleaning up TextToSQL resources")
        if self.trino_runner:
            await self.trino_runner.close()
            logger.info("Closed shared TrinoRunner connection")

    def update_products(self, products: List[Product]):
        """
        Update the products list and refresh all schema-related components

        Args:
            products: New list of Product objects
        """
        logger.info(
            f"Updating products list from {len(self.products)} to {len(products)} products"
        )

        # Update products
        self.products = products

        # Regenerate schema descriptions
        self.schema_descriptions = self._create_schema_descriptions()

        # Reset chat history since schema has changed
        self.reset_chat()

        # Update schema ID
        self.schema_id = str(uuid.uuid4())

        # Re-initialize chat with new schema
        self._initialize_chat_history()

        # Clear cache
        self.clear_cache()

        logger.info("Products updated and schema refreshed")


# Global converter instances for each user
_user_converters = defaultdict(lambda: None)


async def cleanup_global_converter():
    """Clean up all user TextToSQL converter instances"""
    global _user_converters

    for user_id, converter in _user_converters.items():
        if converter is not None:
            logger.info(f"Cleaning up TextToSQL converter for user {user_id}")
            try:
                await converter.cleanup()
                logger.info(
                    f"Successfully cleaned up TextToSQL converter for user {user_id}"
                )
            except Exception as e:
                logger.error(
                    f"Error cleaning up TextToSQL converter for user {user_id}: {e}"
                )

    # Clear all converters
    _user_converters.clear()


async def get_text2sql_converter(
    dashboard_id: Optional[str] = None, user_id: Optional[str] = None
):
    """
    Get or create a Text-to-SQL converter for a specific user

    Initializes and returns a TextToSQL instance with products for a specific user.
    When dashboard_id is provided, only gets products for tables used in that dashboard.

    Args:
        dashboard_id: Optional ID of a dashboard to limit schema to
        user_id: Optional ID of the user (defaults to 'default' if not provided)

    Returns:
        TextToSQL converter instance

    Raises:
        Exception: If there's an error initializing the converter or getting products
    """
    global _user_converters

    # Use default user ID if none provided
    if user_id is None:
        user_id = "default"

    # Check if we need to create a new converter for this user
    if not _user_converters[user_id]:
        logger.info(f"Initializing Text-to-SQL converter for user {user_id}")

        # Get products
        products = await _get_products_for_dashboard(dashboard_id)

        # Create the converter with the products
        _user_converters[user_id] = TextToSQL(products)

        # Store current dashboard_id for future reference
        _user_converters[user_id]._current_dashboard_id = dashboard_id

    # Check if dashboard_id changed and we need to update products
    elif _user_converters[user_id]._current_dashboard_id != dashboard_id:
        logger.info(
            f"Dashboard ID changed from {_user_converters[user_id]._current_dashboard_id} to {dashboard_id}, updating products for user {user_id}"
        )

        # Get products
        products = await _get_products_for_dashboard(dashboard_id)

        # Update converter with new products
        _user_converters[user_id].update_products(products)

        # Update current dashboard_id
        _user_converters[user_id]._current_dashboard_id = dashboard_id

    return _user_converters[user_id]


async def cleanup_user_converter(user_id: str):
    """
    Clean up a specific user's TextToSQL converter

    Args:
        user_id: ID of the user whose converter to clean up
    """
    global _user_converters

    if user_id in _user_converters and _user_converters[user_id] is not None:
        logger.info(f"Cleaning up TextToSQL converter for user {user_id}")
        try:
            await _user_converters[user_id].cleanup()
            logger.info(
                f"Successfully cleaned up TextToSQL converter for user {user_id}"
            )
        except Exception as e:
            logger.error(
                f"Error cleaning up TextToSQL converter for user {user_id}: {e}"
            )
        finally:
            _user_converters[user_id] = None


async def _get_products_for_dashboard(dashboard_id: Optional[str] = None):
    """
    Get products for a dashboard or all products if no dashboard ID is provided

    Args:
        dashboard_id: Optional ID of a dashboard to limit schema to

    Returns:
        List of Product objects

    Raises:
        Exception: Any errors during product retrieval will be propagated to the caller
    """
    # Import the get_products_by_dashboard function
    from text2sql.dashboard_utils import get_products_by_dashboard

    # Get products based on dashboard_id
    products = await get_products_by_dashboard(dashboard_id)

    if dashboard_id:
        logger.info(f"Found {len(products)} products for dashboard {dashboard_id}")
    else:
        logger.info(f"Found {len(products)} products in total")

    # Filter out products without a table_name
    products = [p for p in products if p.table_name]
    return products
