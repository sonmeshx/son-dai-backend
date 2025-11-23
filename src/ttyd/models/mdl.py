"""MDL (Model Definition Language) Pydantic Models"""
import json
from typing import List, Optional, Dict, Any
from enum import Enum
from pydantic import BaseModel, Field


class JoinType(str, Enum):
    """Join type for relationships"""
    ONE_TO_ONE = "ONE_TO_ONE"
    ONE_TO_MANY = "ONE_TO_MANY"
    MANY_TO_ONE = "MANY_TO_ONE"
    MANY_TO_MANY = "MANY_TO_MANY"


class ColumnMDL(BaseModel):
    """Column definition in MDL"""
    name: str
    type: str
    is_calculated: bool = Field(default=False, alias="isCalculated")
    is_primary_key: bool = Field(default=False, alias="isPrimaryKey")
    expression: Optional[str] = None
    not_null: bool = Field(default=False, alias="notNull")
    properties: Dict[str, Any] = Field(default_factory=dict)
    description: Optional[str] = None
    display_name: Optional[str] = Field(default=None, alias="displayName")

    model_config = {"populate_by_name": True}

    def to_structured_format(self) -> Dict[str, Any]:
        """Convert to structured column format for indexing"""
        comment_data = {
            "alias": self.display_name or self.name,
            "description": self.description or ""
        }
        return {
            "type": "COLUMN",
            "name": self.name,
            "data_type": self.type,
            "is_primary_key": self.is_primary_key,
            "comment": f"-- {json.dumps(comment_data)}\n  "
        }


class ModelMDL(BaseModel):
    """Table/View definition in MDL"""
    name: str
    base_object: Optional[str] = Field(default=None, alias="baseObject")
    table_reference: Optional[Dict[str, str]] = Field(default=None, alias="tableReference")
    ref_sql: Optional[str] = Field(default=None, alias="refSql")
    columns: List[ColumnMDL]
    primary_key: Optional[str] = Field(default=None, alias="primaryKey")
    cached: bool = False
    refresh_time: Optional[str] = Field(default=None, alias="refreshTime")

    # Metadata
    properties: Dict[str, Any] = Field(default_factory=dict)
    description: Optional[str] = None
    display_name: Optional[str] = Field(default=None, alias="displayName")
    data_quality_score: Optional[float] = Field(default=None, alias="dataQualityScore")
    identifier: Optional[str] = None
    sanitized_name: Optional[str] = Field(default=None, alias="sanitizedName")
    tags: List[str] = Field(default_factory=list)
    owner: Optional[str] = None
    urn: Optional[str] = None

    model_config = {"populate_by_name": True}

    def to_structured_schema_format(self) -> Dict[str, Any]:
        """Convert to structured TABLE_SCHEMA format"""
        return {
            "type": "TABLE_COLUMNS",
            "columns": [col.to_structured_format() for col in self.columns]
        }

    def to_ddl(self, catalog: Optional[str] = None, schema: Optional[str] = None) -> str:
        """Generate DDL CREATE TABLE statement from structured columns"""
        column_defs = []
        for col in self.columns:
            parts = [f"  {col.name} {col.type}"]
            if col.not_null:
                parts.append("NOT NULL")
            if col.description:
                parts.append(f"-- {col.description}")
            column_defs.append(" ".join(parts))

        # Add primary key constraint if exists
        if self.primary_key:
            column_defs.append(f",\n  PRIMARY KEY ({self.primary_key})")

        # Build fully qualified table name
        table_name = self.name
        if catalog and schema:
            table_name = f"{catalog}.{schema}.{self.name}"
        elif schema:
            table_name = f"{schema}.{self.name}"

        ddl = f"CREATE TABLE {table_name} (\n"
        ddl += ",\n".join(column_defs)
        ddl += "\n);"
        return ddl


class RelationshipMDL(BaseModel):
    """Relationship between models"""
    name: str
    models: List[str]
    join_type: JoinType = Field(alias="joinType")
    condition: str

    model_config = {"populate_by_name": True}


class MetricMDL(BaseModel):
    """Pre-aggregated metric definition"""
    name: str
    base_object: str = Field(alias="baseObject")
    dimension: List[Dict[str, str]] = Field(default_factory=list)
    measure: List[Dict[str, str]] = Field(default_factory=list)
    time_grain: Optional[Dict[str, Any]] = Field(default=None, alias="timeGrain")
    cached: bool = False
    refresh_time: Optional[str] = Field(default=None, alias="refreshTime")
    properties: Dict[str, Any] = Field(default_factory=dict)

    model_config = {"populate_by_name": True}


class MDL(BaseModel):
    """Complete MDL definition"""
    catalog: str
    schema_: str = Field(alias="schema")
    models: List[ModelMDL] = Field(default_factory=list)
    relationships: List[RelationshipMDL] = Field(default_factory=list)
    metrics: List[MetricMDL] = Field(default_factory=list)

    model_config = {"populate_by_name": True}
