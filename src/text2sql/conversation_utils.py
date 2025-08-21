"""
Conversation Utilities for Text-to-SQL

This module provides utilities for managing conversations, including
generating titles, summarizing queries, and managing conversation context.
"""

import re
import logging
from typing import Optional, Dict, Any, List
from datetime import datetime

logger = logging.getLogger(__name__)


def generate_conversation_title(user_query: str, max_length: int = 50) -> str:
    """
    Generate a concise conversation title based on the user's query.

    Args:
        user_query: The user's original query
        max_length: Maximum length of the generated title

    Returns:
        A concise, descriptive title for the conversation
    """
    if not user_query or not user_query.strip():
        return "New Conversation"

    query = user_query.strip()

    # Common patterns and their simplified titles
    patterns = [
        # Dashboard queries - improved patterns
        (
            r'(?i).*(?:details?|information)\s+(?:about|of)\s+(?:the\s+)?tiles?\s+in\s+(?:the\s+)?["\']?([^"\']+)["\']?\s+dashboard',
            r"Tiles in \1 Dashboard",
        ),
        (
            r'(?i).*tiles?\s+in\s+(?:the\s+)?["\']?([^"\']+)["\']?\s+dashboard',
            r"Tiles in \1 Dashboard",
        ),
        (
            r'(?i).*dashboard[s]?\s+(?:named|called)?\s*["\']?([^"\']+)["\']?',
            r"\1 Dashboard",
        ),
        (r"(?i)what\s+dashboard[s]?\s+(?:are\s+)?available", "Available Dashboards"),
        (r"(?i)show\s+(?:me\s+)?(?:all\s+)?dashboard[s]?", "All Dashboards"),
        (r"(?i)list\s+dashboard[s]?", "Dashboard List"),
        # Data queries
        (r"(?i)what\s+data\s+(?:is\s+)?available", "Available Data"),
        (
            r"(?i)show\s+(?:me\s+)?(?:all\s+)?data\s+(?:product[s]?|source[s]?)",
            "Data Sources",
        ),
        (
            r"(?i)list\s+(?:all\s+)?(?:data\s+)?(?:product[s]?|table[s]?)",
            "Data Products",
        ),
        # SQL generation queries
        (
            r"(?i)(?:generate|create|write)\s+(?:a\s+)?(?:sql\s+)?query\s+(?:for\s+|to\s+)?(.{1,25})",
            r"SQL Query: \1",
        ),
        (
            r"(?i)(?:generate|create|write)\s+(?:a\s+)?(?:sql\s+)?query",
            "SQL Query Generation",
        ),
        (r"(?i)sql\s+(?:for|to)\s+(.{1,25})", r"SQL: \1"),
        (r"(?i)select\s+.*\s+from\s+(\w+)", r"SQL Query: \1"),
        (r"(?i)select\s+.*\s+from", "SQL Query"),
        # Analysis queries
        (r"(?i)(?:analyze|analysis)\s+(.{1,25})", r"Analysis: \1"),
        (r"(?i)(?:trend[s]?|trending)\s+(?:of\s+|in\s+)?(.{1,20})", r"Trends: \1"),
        (
            r"(?i)(?:revenue|sales|profit)\s+(?:analysis|by\s+|over\s+)?(.{1,15})",
            r"Revenue Analysis",
        ),
        (
            r"(?i)(?:performance|metrics)\s+(?:of\s+|for\s+)?(.{1,20})",
            r"Performance Metrics",
        ),
        # Specific entity queries
        (
            r"(?i)(?:details?\s+(?:about|of)\s+|information\s+(?:about|on)\s+)(.{1,25})",
            r"Details: \1",
        ),
        (r"(?i)(?:show|display)\s+(?:me\s+)?(.{1,25})", r"Show: \1"),
        # Time-based queries
        (
            r"(?i)(?:last|past)\s+(\d+)\s+(day[s]?|week[s]?|month[s]?|year[s]?)",
            r"Last \1 \2",
        ),
        (r"(?i)(?:this|current)\s+(day|week|month|quarter|year)", r"Current \1"),
        (r"(?i)(\d{4})\s+data", r"\1 Data"),
        # Comparison queries
        (r"(?i)compar[e|ing|ison]\s+(.{1,20})", r"Compare: \1"),
        (r"(?i)(.{1,15})\s+vs\s+(.{1,15})", r"\1 vs \2"),
        # General question patterns
        (r"(?i)how\s+(?:many|much)\s+(.{1,20})", r"Count: \1"),
        (r"(?i)what\s+(?:is|are)\s+(?:the\s+)?(.{1,25})", r"What is: \1"),
        (r"(?i)where\s+(?:is|are)\s+(.{1,20})", r"Location: \1"),
        (r"(?i)when\s+(?:did|was|were)\s+(.{1,20})", r"When: \1"),
    ]

    # Try to match patterns and generate specific titles
    for pattern, replacement in patterns:
        match = re.search(pattern, query)
        if match:
            try:
                title = re.sub(pattern, replacement, query)
                title = _clean_title(title)
                if len(title) <= max_length:
                    return title
            except Exception as e:
                logger.warning(f"Error applying pattern {pattern}: {e}")
                continue

    # Fallback: extract key terms and create a generic title
    return _extract_key_terms_title(query, max_length)


def _clean_title(title: str) -> str:
    """Clean and format a title string"""
    # Remove extra whitespace
    title = re.sub(r"\s+", " ", title.strip())

    # Remove quotes and extra punctuation
    title = re.sub(r'["\']', "", title)
    title = re.sub(r"[?!.]+$", "", title)

    # Clean up common patterns
    title = re.sub(r"\s*\([^)]*\)", "", title)  # Remove parenthetical content
    title = re.sub(r"\s*-\s*.*$", "", title)  # Remove everything after dash

    # Truncate very long names but keep important words
    if len(title) > 50:
        words = title.split()
        if len(words) > 6:
            title = " ".join(words[:6]) + "..."
        else:
            title = title[:47] + "..."

    # Capitalize first letter of each word (title case)
    title = title.title()

    # Fix common abbreviations and terms
    title = re.sub(r"\bSql\b", "SQL", title)
    title = re.sub(r"\bApi\b", "API", title)
    title = re.sub(r"\bUi\b", "UI", title)
    title = re.sub(r"\bId\b", "ID", title)
    title = re.sub(r"\bQ(\d)\b", r"Q\1", title)  # Fix quarters
    title = re.sub(r"\bVs\b", "vs", title)  # Fix vs

    return title


def _extract_key_terms_title(query: str, max_length: int) -> str:
    """Extract key terms from query to create a generic title"""
    # Remove common stop words and question words
    stop_words = {
        "i",
        "me",
        "my",
        "myself",
        "we",
        "our",
        "ours",
        "ourselves",
        "you",
        "your",
        "yours",
        "yourself",
        "yourselves",
        "he",
        "him",
        "his",
        "himself",
        "she",
        "her",
        "hers",
        "herself",
        "it",
        "its",
        "itself",
        "they",
        "them",
        "their",
        "theirs",
        "themselves",
        "what",
        "which",
        "who",
        "whom",
        "this",
        "that",
        "these",
        "those",
        "am",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "have",
        "has",
        "had",
        "having",
        "do",
        "does",
        "did",
        "doing",
        "a",
        "an",
        "the",
        "and",
        "but",
        "if",
        "or",
        "because",
        "as",
        "until",
        "while",
        "of",
        "at",
        "by",
        "for",
        "with",
        "about",
        "against",
        "between",
        "into",
        "through",
        "during",
        "before",
        "after",
        "above",
        "below",
        "up",
        "down",
        "in",
        "out",
        "on",
        "off",
        "over",
        "under",
        "again",
        "further",
        "then",
        "once",
        "can",
        "could",
        "should",
        "would",
        "will",
        "shall",
        "may",
        "might",
        "must",
        "need",
        "to",
        "from",
        "show",
        "get",
        "give",
        "tell",
        "please",
        "help",
        "want",
        "like",
        "know",
    }

    # Extract words, keeping important terms
    words = re.findall(r"\b[a-zA-Z]+\b", query.lower())
    key_words = [word for word in words if word not in stop_words and len(word) > 2]

    # Take first few key words
    if key_words:
        title_words = key_words[:4]  # Take up to 4 key words
        title = " ".join(title_words).title()

        # Truncate if too long
        if len(title) > max_length:
            title = title[: max_length - 3] + "..."

        return title

    # Ultimate fallback
    return "Data Query"


def create_conversation_metadata(
    user_query: str, user_id: str, dashboard_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Create metadata for a conversation based on the initial query.

    Args:
        user_query: The user's initial query
        user_id: ID of the user starting the conversation
        dashboard_id: Optional dashboard ID if query is dashboard-specific

    Returns:
        Dictionary containing conversation metadata
    """
    title = generate_conversation_title(user_query)

    # Determine conversation type based on query
    query_lower = user_query.lower()
    conversation_type = "general"

    if any(keyword in query_lower for keyword in ["dashboard", "tile"]):
        conversation_type = "dashboard"
    elif any(keyword in query_lower for keyword in ["sql", "query", "select", "from"]):
        conversation_type = "sql"
    elif any(keyword in query_lower for keyword in ["data", "table", "product"]):
        conversation_type = "data_exploration"
    elif any(
        keyword in query_lower
        for keyword in ["analyze", "trend", "performance", "metric"]
    ):
        conversation_type = "analysis"

    metadata = {
        "title": title,
        "type": conversation_type,
        "user_id": user_id,
        "created_at": datetime.utcnow().isoformat(),
        "initial_query": user_query,
        "dashboard_id": dashboard_id,
        "tags": _extract_tags_from_query(user_query),
    }

    return metadata


def _extract_tags_from_query(query: str) -> list:
    """Extract relevant tags from a user query"""
    tags = []
    query_lower = query.lower()

    # Entity type tags
    if "dashboard" in query_lower:
        tags.append("dashboard")
    if "tile" in query_lower:
        tags.append("tiles")
    if any(word in query_lower for word in ["data", "table", "product"]):
        tags.append("data")

    # Action tags
    if any(word in query_lower for word in ["sql", "query", "select"]):
        tags.append("sql")
    if any(word in query_lower for word in ["analyze", "analysis"]):
        tags.append("analysis")
    if any(word in query_lower for word in ["trend", "trending"]):
        tags.append("trends")
    if any(word in query_lower for word in ["revenue", "sales", "profit"]):
        tags.append("revenue")
    if any(word in query_lower for word in ["performance", "metric"]):
        tags.append("performance")

    # Time-based tags
    if any(word in query_lower for word in ["last", "past", "previous"]):
        tags.append("historical")
    if any(word in query_lower for word in ["current", "this", "today"]):
        tags.append("current")
    if any(word in query_lower for word in ["forecast", "predict", "future"]):
        tags.append("forecast")

    return list(set(tags))  # Remove duplicates


def update_conversation_title(
    conversation_metadata: Dict[str, Any], new_query: str
) -> str:
    """
    Update conversation title based on a new query in the conversation.

    Args:
        conversation_metadata: Existing conversation metadata
        new_query: New user query to consider

    Returns:
        Updated title (may be the same if no change needed)
    """
    current_title = conversation_metadata.get("title", "")
    current_type = conversation_metadata.get("type", "general")

    # If the conversation has evolved beyond the initial scope, update the title
    new_query_lower = new_query.lower()

    # Check if query introduces new concepts
    if current_type == "dashboard" and any(
        word in new_query_lower for word in ["sql", "query", "select"]
    ):
        return "Dashboard Analysis & SQL"
    elif current_type == "sql" and "dashboard" in new_query_lower:
        return "SQL & Dashboard Analysis"
    elif current_type == "data_exploration" and any(
        word in new_query_lower for word in ["analyze", "trend"]
    ):
        return "Data Analysis"

    # If title is generic, try to make it more specific
    if current_title in ["Data Query", "New Conversation"]:
        return generate_conversation_title(new_query)

    return current_title


def generate_table_title(
    user_query: str, sql_query: str = "", max_length: int = 60
) -> str:
    """
    Generate a descriptive title for a table result based on the user's query and SQL.

    Args:
        user_query: The user's original natural language query
        sql_query: The generated SQL query (optional)
        max_length: Maximum length of the generated title

    Returns:
        A descriptive title for the table results
    """
    if not user_query or not user_query.strip():
        return "Query Results"

    query = user_query.strip()
    sql = sql_query.strip().lower() if sql_query else ""

    # Extract table names from SQL for context
    table_names = _extract_table_names_from_sql(sql)

    # Patterns for generating table titles based on query intent
    patterns = [
        # Analysis queries (put these first to avoid conflicts with performance)
        (r"(?i)(?:analyze|analysis)\s+(.{1,25})", r"Analysis: \1"),
        (r"(?i)(?:breakdown|break\s+down)\s+(?:of\s+)?(.{1,25})", r"Breakdown: \1"),
        (r"(?i)(?:summary|summarize)\s+(?:of\s+)?(.{1,25})", r"Summary: \1"),
        (r"(?i)(?:report|reporting)\s+(?:on\s+)?(.{1,25})", r"Report: \1"),
        # Revenue and financial queries (put these before list/show)
        (
            r"(?i)(?:show|get|give|find).*?(?:total\s+)?revenue\s+(?:by\s+|per\s+)?(.{1,20})",
            r"Revenue by \1",
        ),
        (
            r"(?i)(?:show|get|give|find).*?(?:total\s+)?sales\s+(?:by\s+|per\s+)?(.{1,20})",
            r"Sales by \1",
        ),
        (
            r"(?i)(?:show|get|give|find).*?(?:total\s+)?profit\s+(?:by\s+|per\s+)?(.{1,20})",
            r"Profit by \1",
        ),
        (r"(?i)(?:total\s+)?revenue\s+(?:by\s+|per\s+)?(.{1,20})", r"Revenue by \1"),
        (r"(?i)(?:total\s+)?sales\s+(?:by\s+|per\s+)?(.{1,20})", r"Sales by \1"),
        (r"(?i)(?:total\s+)?profit\s+(?:by\s+|per\s+)?(.{1,20})", r"Profit by \1"),
        (r"(?i)(?:total\s+)?cost\s+(?:by\s+|per\s+)?(.{1,20})", r"Cost by \1"),
        (r"(?i)(?:total\s+)?income\s+(?:by\s+|per\s+)?(.{1,20})", r"Income by \1"),
        # Count and aggregation queries
        (
            r"(?i)(?:how\s+many|count\s+(?:of\s+)?|number\s+of\s+)(.{1,25})",
            r"Count of \1",
        ),
        (r"(?i)(?:total\s+|sum\s+(?:of\s+)?|aggregate\s+)(.{1,25})", r"Total \1"),
        (r"(?i)(?:average\s+|avg\s+|mean\s+)(.{1,25})", r"Average \1"),
        (r"(?i)(?:maximum\s+|max\s+|highest\s+)(.{1,25})", r"Maximum \1"),
        (r"(?i)(?:minimum\s+|min\s+|lowest\s+)(.{1,25})", r"Minimum \1"),
        # Comparison and ranking queries
        (r"(?i)(?:top\s+|best\s+|highest\s+)(\d+)\s+(.{1,20})", r"Top \1 \2"),
        (r"(?i)(?:bottom\s+|worst\s+|lowest\s+)(\d+)\s+(.{1,20})", r"Bottom \1 \2"),
        (r"(?i)(.{1,15})\s+vs\s+(.{1,15})", r"\1 vs \2"),
        (r"(?i)compar[e|ing|ison]\s+(.{1,20})", r"Comparison: \1"),
        (r"(?i)rank(?:ing)?\s+(?:of\s+)?(.{1,20})", r"Ranking: \1"),
        # Time-based queries
        (r"(?i)(.{1,25})\s+(?:by\s+|per\s+)(?:month|monthly)", r"\1 by Month"),
        (r"(?i)(.{1,25})\s+(?:by\s+|per\s+)(?:year|yearly|annual)", r"\1 by Year"),
        (r"(?i)(.{1,25})\s+(?:by\s+|per\s+)(?:quarter|quarterly)", r"\1 by Quarter"),
        (r"(?i)(.{1,25})\s+(?:by\s+|per\s+)(?:week|weekly)", r"\1 by Week"),
        (r"(?i)(.{1,25})\s+(?:by\s+|per\s+)(?:day|daily)", r"\1 by Day"),
        (
            r"(?i)(?:last|past)\s+(\d+)\s+(day[s]?|week[s]?|month[s]?|year[s]?)",
            r"Last \1 \2 Data",
        ),
        (r"(?i)(?:this|current)\s+(day|week|month|quarter|year)", r"Current \1 Data"),
        (r"(?i)(\d{4})\s+(.{1,20})", r"\1 \2"),
        # Location and geographic queries
        (
            r"(?i)(.{1,25})\s+(?:by\s+|per\s+)(?:location|region|state|country|city)",
            r"\1 by Location",
        ),
        (r"(?i)(?:where|location)\s+(?:is|are)\s+(.{1,20})", r"Location: \1"),
        # Category and grouping queries
        (
            r"(?i)(.{1,25})\s+(?:by\s+|per\s+)(?:category|type|kind|group)",
            r"\1 by Category",
        ),
        (
            r"(?i)(.{1,25})\s+(?:by\s+|per\s+)(?:department|division|team)",
            r"\1 by Department",
        ),
        (r"(?i)(.{1,25})\s+(?:by\s+|per\s+)(?:product|item|service)", r"\1 by Product"),
        (
            r"(?i)(.{1,25})\s+(?:by\s+|per\s+)(?:customer|client|user)",
            r"\1 by Customer",
        ),
        # Performance and metrics queries (after analysis to avoid conflicts)
        (
            r"(?i)(?:performance|metrics)\s+(?:of\s+|for\s+)?(.{1,20})",
            r"Performance: \1",
        ),
        (r"(?i)(?:trend[s]?|trending)\s+(?:of\s+|in\s+)?(.{1,20})", r"Trends: \1"),
        (r"(?i)(?:growth|increase)\s+(?:of\s+|in\s+)?(.{1,20})", r"Growth: \1"),
        (r"(?i)(?:decline|decrease)\s+(?:of\s+|in\s+)?(.{1,20})", r"Decline: \1"),
        # Table-specific queries (before generic list/show)
        (
            r"(?i)(?:show|get|list|find).*?(?:from\s+(?:the\s+)?(\w+)\s+table|(\w+)\s+table)",
            r"\1\2 Data",
        ),
        # List and show queries (put these last as they're very generic)
        (
            r"(?i)^(?:list|show)\s+(?:all\s+)?(.{1,25})",
            r"List: \1",
        ),  # Must start with list/show
        (
            r"(?i)(?:details?\s+(?:about|of|for)\s+|information\s+(?:about|on)\s+)(.{1,25})",
            r"Details: \1",
        ),
        (r"(?i)(?:what\s+(?:is|are)\s+(?:the\s+)?|which\s+)(.{1,25})", r"Data: \1"),
    ]

    # Try to match patterns and generate specific titles
    for pattern, replacement in patterns:
        match = re.search(pattern, query)
        if match:
            try:
                title = re.sub(pattern, replacement, query)
                title = _clean_table_title(title)
                if len(title) <= max_length:
                    return title
            except Exception as e:
                logger.warning(f"Error applying table title pattern {pattern}: {e}")
                continue

    # If no pattern matches, try to extract key information
    title = _extract_table_title_from_context(query, sql, table_names, max_length)
    return title


def _extract_table_names_from_sql(sql: str) -> List[str]:
    """Extract table names from SQL query"""
    if not sql:
        return []

    table_names = []

    # Look for FROM clauses
    from_matches = re.findall(
        r"from\s+([a-zA-Z_][a-zA-Z0-9_]*(?:\.[a-zA-Z_][a-zA-Z0-9_]*)*)",
        sql,
        re.IGNORECASE,
    )
    table_names.extend(from_matches)

    # Look for JOIN clauses
    join_matches = re.findall(
        r"join\s+([a-zA-Z_][a-zA-Z0-9_]*(?:\.[a-zA-Z_][a-zA-Z0-9_]*)*)",
        sql,
        re.IGNORECASE,
    )
    table_names.extend(join_matches)

    # Clean up table names (remove schema prefixes for display)
    cleaned_names = []
    for name in table_names:
        if "." in name:
            cleaned_names.append(name.split(".")[-1])
        else:
            cleaned_names.append(name)

    return list(set(cleaned_names))  # Remove duplicates


def _extract_table_title_from_context(
    query: str, sql: str, table_names: List[str], max_length: int
) -> str:
    """Extract a table title from query context when no patterns match"""

    # If we have table names from SQL, try to incorporate them
    if table_names:
        # Use the first table name as context
        main_table = table_names[0].replace("_", " ").title()

        # Look for action words in the query
        action_words = [
            "show",
            "list",
            "get",
            "find",
            "select",
            "display",
            "view",
            "analyze",
            "count",
            "sum",
            "total",
        ]

        for action in action_words:
            if action in query.lower():
                title = f"{main_table} Data"
                if len(title) <= max_length:
                    return title
                break

        # Fallback to just the table name
        if len(main_table) <= max_length - 5:
            return f"{main_table} Data"

    # If no table names from SQL, try to extract table names from the user query
    # Look for patterns like "from the users table", "users table", "table users"
    table_patterns = [
        r"(?i)from\s+(?:the\s+)?(\w+)\s+table",
        r"(?i)(\w+)\s+table",
        r"(?i)table\s+(\w+)",
        r"(?i)in\s+(?:the\s+)?(\w+)\s+table",
    ]

    for pattern in table_patterns:
        match = re.search(pattern, query)
        if match:
            table_name = match.group(1).replace("_", " ").title()
            title = f"{table_name} Data"
            if len(title) <= max_length:
                return title

    # Extract key terms from the query
    return _extract_key_terms_table_title(query, max_length)


def _extract_key_terms_table_title(query: str, max_length: int) -> str:
    """Extract key terms from query to create a table title"""
    # Remove common stop words but keep more domain-specific terms
    stop_words = {
        "i",
        "me",
        "my",
        "we",
        "our",
        "you",
        "your",
        "he",
        "him",
        "his",
        "she",
        "her",
        "hers",
        "it",
        "its",
        "they",
        "them",
        "their",
        "what",
        "which",
        "who",
        "this",
        "that",
        "these",
        "those",
        "am",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "have",
        "has",
        "had",
        "having",
        "do",
        "does",
        "did",
        "a",
        "an",
        "the",
        "and",
        "but",
        "if",
        "or",
        "because",
        "as",
        "until",
        "while",
        "of",
        "at",
        "by",
        "for",
        "with",
        "about",
        "against",
        "between",
        "into",
        "through",
        "during",
        "before",
        "after",
        "above",
        "below",
        "up",
        "down",
        "in",
        "out",
        "on",
        "off",
        "over",
        "under",
        "again",
        "further",
        "then",
        "once",
        "can",
        "could",
        "should",
        "would",
        "will",
        "shall",
        "may",
        "might",
        "must",
        "need",
        "to",
        "from",
    }

    # Extract words, keeping important terms
    words = re.findall(r"\b[a-zA-Z]+\b", query.lower())
    key_words = [word for word in words if word not in stop_words and len(word) > 2]

    # Prioritize certain types of words
    priority_words = []
    regular_words = []

    for word in key_words:
        if word in [
            "revenue",
            "sales",
            "profit",
            "cost",
            "count",
            "total",
            "average",
            "maximum",
            "minimum",
            "performance",
            "trend",
            "analysis",
            "report",
            "data",
            "results",
        ]:
            priority_words.append(word)
        else:
            regular_words.append(word)

    # Combine priority words first, then regular words
    title_words = (priority_words + regular_words)[:3]  # Take up to 3 key words

    if title_words:
        title = " ".join(title_words).title()

        # Add "Results" if it doesn't end with a noun-like word
        if not title.lower().endswith(
            ("data", "results", "report", "analysis", "summary", "list")
        ):
            title += " Results"

        # Truncate if too long
        if len(title) > max_length:
            title = title[: max_length - 3] + "..."

        return title

    # Ultimate fallback
    return "Query Results"


def _clean_table_title(title: str) -> str:
    """Clean and format a table title string"""
    # Remove extra whitespace
    title = re.sub(r"\s+", " ", title.strip())

    # Remove quotes and extra punctuation
    title = re.sub(r'["\']', "", title)
    title = re.sub(r"[?!.]+$", "", title)

    # Clean up common patterns
    title = re.sub(r"\s*\([^)]*\)", "", title)  # Remove parenthetical content
    title = re.sub(r"\s*-\s*.*$", "", title)  # Remove everything after dash

    # Truncate very long names but keep important words
    if len(title) > 60:
        words = title.split()
        if len(words) > 8:
            title = " ".join(words[:8]) + "..."
        else:
            title = title[:57] + "..."

    # Capitalize first letter of each word (title case)
    title = title.title()

    # Fix common abbreviations and terms
    title = re.sub(r"\bSql\b", "SQL", title)
    title = re.sub(r"\bApi\b", "API", title)
    title = re.sub(r"\bUi\b", "UI", title)
    title = re.sub(r"\bId\b", "ID", title)
    title = re.sub(r"\bQ(\d)\b", r"Q\1", title)  # Fix quarters
    title = re.sub(r"\bVs\b", "vs", title)  # Fix vs
    title = re.sub(r"\bBy\b", "by", title)  # Fix by
    title = re.sub(r"\bOf\b", "of", title)  # Fix of
    title = re.sub(r"\bAnd\b", "and", title)  # Fix and
    title = re.sub(r"\bThe\b", "the", title)  # Fix the
    title = re.sub(r"\bIn\b", "in", title)  # Fix in
    title = re.sub(r"\bOn\b", "on", title)  # Fix on
    title = re.sub(r"\bFor\b", "for", title)  # Fix for
    title = re.sub(r"\bWith\b", "with", title)  # Fix with

    # Ensure first word is capitalized
    if title:
        title = title[0].upper() + title[1:] if len(title) > 1 else title.upper()

    return title
