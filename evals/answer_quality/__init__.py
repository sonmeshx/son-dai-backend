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

# Re-export main components
from .answer_quality import (
    AnswerQualityChecker,
    FactualGroundingChecker,
    EntityCoverageChecker,
    StructureChecker,
    TemplateChecker,
    NLIEntailmentChecker,
    check_answer_quality,
    QualityReport,
    CheckResult,
    AnswerType,
)

from .data_loader import (
    FoundationDataLoader,
    TableInfo,
    ColumnInfo,
    load_foundation_data_to_trino,
    get_foundation_ddls,
)

from .schema_provider import (
    FoundationSchemaProvider,
    TableEmbeddingData,
    ColumnEmbeddingData,
    get_foundation_schema_points,
    get_foundation_table_ddls,
)

from .populate_qdrant import (
    FoundationQdrantIndexer,
    populate_qdrant,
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
]
