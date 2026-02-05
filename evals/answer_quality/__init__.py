"""
Answer Quality Evaluation Module.

This module provides:
1. Answer quality checkers (FactualGrounding, EntityCoverage, Structure, Template, NLI)
2. Foundation data loader for Trino
3. Schema metadata provider for Qdrant population
"""
from pathlib import Path

# Module paths
MODULE_DIR = Path(__file__).parent
DATA_DIR = MODULE_DIR / "data"
METADATA_FILE = MODULE_DIR / "metadata.parquet"

# Re-export main components - always available (no external deps)
from .answer_quality import (
    AnswerQualityChecker,
    FactualGroundingChecker,
    EntityCoverageChecker,
    StructureChecker,
    TemplateChecker,
    ToneChecker,
    JargonChecker,
    CompletenessChecker,
    HallucinationChecker,
    NLIEntailmentChecker,
    check_answer_quality,
    QualityReport,
    CheckResult,
    AnswerType,
    # Config functions
    load_checker_config,
    get_config,
    reload_config,
    DEFAULT_CONFIG,
)

# Config file path
CONFIG_FILE = MODULE_DIR / "checker_config.yaml"

# Data loader - requires pyarrow
from .data_loader import (
    FoundationDataLoader,
    TableInfo,
    ColumnInfo,
    load_foundation_data_to_trino,
    get_foundation_ddls,
)

# Schema provider - requires sentence_transformers
from .schema_provider import (
    FoundationSchemaProvider,
    TableEmbeddingData,
    ColumnEmbeddingData,
    get_foundation_schema_points,
    get_foundation_table_ddls,
)

# Qdrant population - requires qdrant_client
from .populate_qdrant import (
    FoundationQdrantIndexer,
    populate_qdrant,
)

# Evaluation runners
from .eval_runner import (
    GroundtruthLoader,
    GroundtruthCase,
    EvalResult,
    EvalSummary,
    SQLScorer,
    AnswerQualityEvaluator,
    print_summary,
)

from .conversation_eval import (
    ConversationCase,
    ConversationMessage,
    ConversationEvalResult,
    ConversationEvalSummary,
    ConversationGroundtruthLoader,
    ConversationScorer,
    ConversationEvaluator,
    print_conversation_summary,
)

from .ttyd_runner import (
    TTYDRunner,
    ConversationTTYDRunner,
    ScopeTTYDRunner,
    MockTTYDRunner,
)

from .scope_eval import (
    ScopeCase,
    ScopeContext,
    ScopeEvalResult,
    ScopeEvalSummary,
    ScopeGroundtruthLoader,
    ScopeScorer,
    ScopeEvaluator,
    print_scope_summary,
)

__all__ = [
    # Answer quality checkers
    "AnswerQualityChecker",
    "FactualGroundingChecker",
    "EntityCoverageChecker",
    "StructureChecker",
    "TemplateChecker",
    "NLIEntailmentChecker",
    "check_answer_quality",
    "QualityReport",
    "CheckResult",
    "AnswerType",
    # Data loading
    "FoundationDataLoader",
    "TableInfo",
    "ColumnInfo",
    "load_foundation_data_to_trino",
    "get_foundation_ddls",
    # Schema provider
    "FoundationSchemaProvider",
    "TableEmbeddingData",
    "ColumnEmbeddingData",
    "get_foundation_schema_points",
    "get_foundation_table_ddls",
    # Qdrant population
    "FoundationQdrantIndexer",
    "populate_qdrant",
    # Paths
    "MODULE_DIR",
    "DATA_DIR",
    "METADATA_FILE",
    # Evaluation runner
    "GroundtruthLoader",
    "GroundtruthCase",
    "EvalResult",
    "EvalSummary",
    "SQLScorer",
    "AnswerQualityEvaluator",
    "print_summary",
    # Conversation evaluation
    "ConversationCase",
    "ConversationMessage",
    "ConversationEvalResult",
    "ConversationEvalSummary",
    "ConversationGroundtruthLoader",
    "ConversationScorer",
    "ConversationEvaluator",
    "print_conversation_summary",
    # TTYD runners
    "TTYDRunner",
    "ConversationTTYDRunner",
    "ScopeTTYDRunner",
    "MockTTYDRunner",
    # Scope evaluation
    "ScopeCase",
    "ScopeContext",
    "ScopeEvalResult",
    "ScopeEvalSummary",
    "ScopeGroundtruthLoader",
    "ScopeScorer",
    "ScopeEvaluator",
    "print_scope_summary",
]
