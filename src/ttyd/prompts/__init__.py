"""Prompt templates for TTYD"""
from src.ttyd.prompts.sql_rules import TRINO_SQL_RULES
from src.ttyd.prompts.sql_generation import SQLGenerationPrompts
from src.ttyd.prompts.sql_correction import SQLCorrectionPrompts

__all__ = [
    "TRINO_SQL_RULES",
    "SQLGenerationPrompts",
    "SQLCorrectionPrompts",
]
