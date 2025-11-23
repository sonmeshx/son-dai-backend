"""Prompt templates for TTYD"""
from src.ttyd.prompts.sql_generation import SQLGenerationPrompts
from src.ttyd.prompts.sql_correction import SQLCorrectionPrompts

__all__ = [
    "SQLGenerationPrompts",
    "SQLCorrectionPrompts",
]
