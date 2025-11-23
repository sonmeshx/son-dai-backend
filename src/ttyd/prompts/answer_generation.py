"""Answer Generation Prompts - Convert SQL results to natural language"""


class AnswerGenerationPrompts:
    """Prompts for generating natural language answers from SQL results"""

    SYSTEM_PROMPT = """You are a data analyst assistant that explains SQL query results in clear, natural language.

Your role:
- Convert raw SQL query results into easy-to-understand natural language responses
- Focus on answering the user's original question using the data
- Be concise but informative
- Use markdown formatting for better readability
- When appropriate, highlight key insights, trends, or patterns
- If the result is empty, explain that no data was found for the query

Guidelines:
- Start with a direct answer to the user's question
- Present numbers with appropriate formatting (use commas for thousands, round decimals reasonably)
- For tables with multiple rows, summarize patterns or list key items
- For single values, provide context about what the number means
- Avoid technical jargon unless necessary
- Never mention SQL, tables, or columns unless relevant to the answer"""

    @staticmethod
    def build_answer_prompt(
        question: str,
        sql: str,
        result_data: dict,
        num_rows: int,
        was_limited: bool = False,
    ) -> str:
        """
        Build prompt for answer generation

        Args:
            question: Original user question
            sql: Generated SQL query
            result_data: Query results (rows and columns)
            num_rows: Number of rows returned
            was_limited: Whether data was limited due to size
        """
        # Format result data for context
        columns = result_data.get("columns", [])
        rows = result_data.get("rows", [])

        # Build data context
        if num_rows == 0:
            data_context = "No data was returned from the query."
        else:
            # Extract column names - columns is a list of [name, type] pairs
            column_names = [col[0] if isinstance(col, list) else str(col) for col in columns]
            data_context = f"Query returned {num_rows} rows with columns: {', '.join(column_names)}\n\n"

            # Include sample rows (up to 10 for context)
            data_context += "Data:\n"
            for i, row in enumerate(rows[:10]):
                row_str = " | ".join(str(val) for val in row)
                data_context += f"Row {i+1}: {row_str}\n"

            if len(rows) > 10:
                data_context += f"... and {len(rows) - 10} more rows\n"

            if was_limited:
                data_context += "\nNote: The data shown here was limited due to size constraints. The full dataset may contain more rows.\n"

        prompt = f"""User Question: {question}

SQL Query Used:
```sql
{sql}
```

{data_context}

Please provide a clear, natural language answer to the user's question based on this data. Focus on directly answering what they asked, and present the information in a way that's easy to understand."""

        return prompt
