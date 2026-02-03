# MDL (Model Definition Language) Assessment

**Date**: Assessment of MDL implementation in dai-backend  
**Files**: 15 files use MDL, ~1,200 lines of MDL-related code  
**Quality Rating**: 7.5/10

---

## Executive Summary

**MDL (Model Definition Language)** is a **semantic layer** that provides a structured, enriched representation of database schemas for the TTYD (Talk To Your Data) system. It serves as the bridge between raw Foundation data products and AI-powered SQL generation.

**Overall Assessment**: **Good design with some areas for improvement**

**Strengths:**
- ✅ Well-structured Pydantic models with good type safety
- ✅ Effective semantic search integration via vector indexing
- ✅ Supports multiple use cases (SQL generation, validation, schema retrieval)
- ✅ Good separation between technical and display names
- ✅ Versioned storage with audit trail

**Weaknesses:**
- ⚠️ Relationship inference is heuristic-based (fragile)
- ⚠️ Hardcoded catalog/schema values
- ⚠️ Limited validation of MDL correctness
- ⚠️ Complex table name extraction logic
- ⚠️ No support for computed columns/expressions in relationships

---

## What is MDL?

MDL is a **semantic metadata layer** that enriches raw database schemas with:

1. **Business-friendly names** (display_name vs technical name)
2. **Descriptions** for tables and columns
3. **Relationships** between tables
4. **Data quality scores** and metadata
5. **Tags and classifications** for semantic search

### Core Components

```python
MDL
├── catalog: str              # "iceberg"
├── schema_: str               # "foundation"
├── models: List[ModelMDL]     # Tables/views
├── relationships: List[RelationshipMDL]  # Table relationships
└── metrics: List[MetricMDL]   # Pre-aggregated metrics
```

**ModelMDL** (Table/View):
- Technical name, display name, description
- Columns with types, descriptions, primary keys
- Metadata (quality scores, tags, owner, URN)
- Table references (catalog.schema.table)

**ColumnMDL**:
- Name, type, description, display_name
- Primary key flags, nullability
- Properties (classification, sensitivities, tags)

**RelationshipMDL**:
- Join conditions between models
- Join types (ONE_TO_ONE, ONE_TO_MANY, etc.)

---

## How MDL is Used

### 1. **Generation** (`mdl_generator.py`)

**Flow:**
```
Foundation Data Products
    ↓ (via ProductService)
Product Metadata (schema, descriptions, etc.)
    ↓ (transform)
MDL Models (ModelMDL, ColumnMDL)
    ↓ (infer relationships)
Complete MDL
```

**Key Operations:**
- Fetches all data products from warehouse (with NATS fallback)
- Transforms Foundation metadata to MDL format
- Infers primary keys from schema patterns
- Infers relationships from foreign key naming patterns
- Maps Foundation data types to SQL types

**Issues:**
- ⚠️ **Table name extraction is complex** - handles multiple formats (`iceberg.foundation."table_name"`, `table_name`, etc.)
- ⚠️ **Relationship inference is fragile** - relies on naming patterns (`*_id` → foreign key)
- ⚠️ **Hardcoded catalog/schema** - always `"iceberg"` and `"foundation"`

### 2. **Storage** (`database/repository.py`)

**PostgreSQL Storage:**
- Stored as JSON in `ttyd_mdl_storage` table
- Versioned (increments on each save)
- Tracks `indexed_at` timestamp
- Organization-scoped

**Operations:**
- `save_mdl()` - Save new version
- `get_mdl()` - Retrieve latest version
- `mark_mdl_indexed()` - Track vector indexing

**Quality:** ✅ **Good** - Simple, versioned, well-structured

### 3. **Vector Indexing** (`services/vector_indexer.py`)

**Purpose:** Index MDL into Qdrant for semantic search

**Chunking Strategy:**
1. **Table Description Chunk** - Table name, description, column names, tags
2. **Column Chunks** - Structured JSON with column details (50 columns per chunk)

**Content Structure:**
- **Table chunks**: Optimized for semantic search (concise, high-signal)
- **Column chunks**: Structured JSON for DDL generation (technical details)

**Quality:** ✅ **Good** - Smart chunking, separates semantic vs technical content

**Issues:**
- ⚠️ Chunk size (50 columns) is configurable but not validated
- ⚠️ No handling for tables with >1000 columns

### 4. **Schema Retrieval** (`services/schema_retriever.py`)

**Purpose:** Retrieve relevant tables/columns for a question using vector search

**Flow:**
```
User Question
    ↓ (embed)
Query Vector
    ↓ (vector search)
Relevant Table Chunks
    ↓ (fetch column chunks)
Complete DDLs
    ↓ (extract relationships)
Schema Context
```

**Key Features:**
- Semantic search for relevant tables
- Ensures required tables are included (from tile metrics)
- Builds DDL statements from column chunks
- Extracts relationships from foreign key patterns

**Quality:** ✅ **Good** - Effective retrieval, handles edge cases

**Issues:**
- ⚠️ Relationship extraction duplicates logic from `mdl_generator.py`
- ⚠️ No validation that relationships are correct

### 5. **SQL Generation** (`prompts/sql_generation.py`)

**Usage:** MDL is converted to DDL and included in SQL generation prompts

**Format:**
```sql
CREATE TABLE iceberg.foundation.table_name (
  column_name VARCHAR,
  -- description
  ...
);
```

**Quality:** ✅ **Good** - Clean DDL format, includes descriptions

### 6. **Local Trino Validation** (`services/local_trino_validator.py`)

**Purpose:** Validate SQL against local Trino with mirrored schema

**Usage:** MDL is converted to DDL and executed in local Trino to create empty tables

**Quality:** ✅ **Good** - Enables offline validation

---

## Design Quality Assessment

### ✅ Strengths

#### 1. **Well-Structured Models**
- Pydantic models with proper validation
- Good use of aliases for JSON serialization
- Type hints throughout
- Clear separation of concerns

#### 2. **Semantic Search Integration**
- Effective vector indexing strategy
- Separates semantic content (for search) from technical content (for DDL)
- Good chunking strategy for large schemas

#### 3. **Multiple Use Cases**
- SQL generation (DDL format)
- Schema retrieval (vector search)
- Local validation (Trino mirror)
- Display (business-friendly names)

#### 4. **Versioning & Audit**
- Versioned storage
- Tracks indexing status
- Organization-scoped

#### 5. **Display vs Technical Names**
- Supports both `name` (technical) and `display_name` (business-friendly)
- Good for user-facing interfaces

### ⚠️ Weaknesses

#### 1. **Fragile Relationship Inference**

**Problem:** Relationships are inferred from naming patterns:
```python
# Pattern: table_id or tableId
if col_name.endswith("_id"):
    potential_table = col_name[:-3]
```

**Issues:**
- ❌ False positives (e.g., `valid_id` → `valid` table)
- ❌ Misses explicit foreign keys
- ❌ No validation that target table exists
- ❌ Doesn't handle composite keys

**Recommendation:**
- Use Foundation metadata if it includes FK relationships
- Add validation step to verify relationships
- Support explicit relationship definitions

#### 2. **Hardcoded Catalog/Schema**

**Problem:** Always uses `"iceberg"` and `"foundation"`:
```python
mdl = MDL(
    catalog="iceberg",  # Hardcoded
    schema="foundation",  # Hardcoded
    ...
)
```

**Issues:**
- ❌ Not configurable per organization
- ❌ Assumes single catalog/schema
- ❌ Breaks if Foundation uses different structure

**Recommendation:**
- Make catalog/schema configurable
- Extract from Foundation metadata
- Support multi-catalog organizations

#### 3. **Complex Table Name Extraction**

**Problem:** Multiple formats handled with string parsing:
```python
def extract_table_name_from_full_path(full_table_name: str) -> str:
    # Handles: 'iceberg.foundation."accidents_akrggh"'
    #          'iceberg.foundation.accidents_akrggh'
    #          'accidents_akrggh'
```

**Issues:**
- ❌ Fragile parsing logic
- ❌ Doesn't handle all edge cases
- ❌ Duplicated in multiple places

**Recommendation:**
- Use SQLAlchemy or similar for name parsing
- Centralize logic in utility function
- Add comprehensive tests

#### 4. **Limited Validation**

**Problem:** No validation of:
- Relationship correctness
- Column type compatibility
- Primary key uniqueness
- Referential integrity

**Recommendation:**
- Add validation step after generation
- Verify relationships point to existing tables
- Check column types are valid SQL types

#### 5. **No Support for Computed Columns**

**Problem:** `ColumnMDL` has `expression` field but it's not used:
```python
class ColumnMDL(BaseModel):
    expression: Optional[str] = None  # Defined but unused
```

**Issues:**
- ❌ Expression not included in DDL generation
- ❌ Not indexed for semantic search
- ❌ Not used in SQL generation

**Recommendation:**
- Support computed columns in DDL (if Trino supports it)
- Include expressions in vector indexing
- Use in SQL generation context

#### 6. **MetricMDL Not Fully Implemented**

**Problem:** `MetricMDL` is defined but:
- ❌ Not generated from Foundation
- ❌ Not indexed to vector DB
- ❌ Not used in SQL generation

**Recommendation:**
- Implement metric generation if needed
- Or remove if not used

---

## Code Quality Metrics

### File Sizes
- `mdl.py`: 137 lines (models) ✅
- `mdl_generator.py`: 303 lines (generation) ✅
- `vector_indexer.py`: 233 lines (indexing) ✅
- `schema_retriever.py`: 443 lines (retrieval) ⚠️ (large)

### Complexity
- **Model definitions**: Low complexity ✅
- **MDL generation**: Medium complexity ⚠️
- **Relationship inference**: High complexity (fragile) ❌
- **Schema retrieval**: Medium complexity ✅

### Test Coverage
- ⚠️ No tests found for MDL generation
- ⚠️ No tests for relationship inference
- ⚠️ Limited validation of edge cases

---

## Recommendations

### High Priority

1. **Improve Relationship Inference**
   - Use Foundation metadata if available
   - Add validation step
   - Support explicit relationship definitions
   - Handle composite keys

2. **Make Catalog/Schema Configurable**
   - Extract from Foundation metadata
   - Support per-organization configuration
   - Handle multi-catalog scenarios

3. **Add Validation Layer**
   - Validate relationships point to existing tables
   - Check column types are valid
   - Verify primary keys are unique
   - Add comprehensive tests

### Medium Priority

4. **Centralize Table Name Parsing**
   - Create utility function
   - Use SQLAlchemy for parsing
   - Add comprehensive tests

5. **Support Computed Columns**
   - Include expressions in DDL
   - Index expressions for search
   - Use in SQL generation

6. **Reduce Code Duplication**
   - Relationship inference duplicated in `mdl_generator.py` and `schema_retriever.py`
   - Extract to shared utility

### Low Priority

7. **Implement Metrics**
   - Generate MetricMDL from Foundation
   - Index to vector DB
   - Use in SQL generation

8. **Add Performance Monitoring**
   - Track MDL generation time
   - Monitor vector indexing performance
   - Log relationship inference accuracy

---

## Comparison with Alternatives

### MDL vs. Direct Schema Introspection

**MDL Approach:**
- ✅ Enriched with business metadata
- ✅ Supports semantic search
- ✅ Versioned and auditable
- ❌ Requires generation step
- ❌ Can get out of sync with source

**Direct Introspection:**
- ✅ Always up-to-date
- ✅ No generation overhead
- ❌ No business metadata
- ❌ No semantic search
- ❌ No versioning

**Verdict:** MDL is **better** for TTYD use case (needs semantic search and business context)

### MDL vs. dbt Semantic Layer

**MDL:**
- ✅ Custom, tailored to Foundation
- ✅ Integrated with vector search
- ❌ Less mature
- ❌ No community support

**dbt Semantic Layer:**
- ✅ Mature, well-tested
- ✅ Large community
- ❌ Not integrated with vector search
- ❌ Different data model

**Verdict:** MDL is **appropriate** for this use case (custom integration needed)

---

## Conclusion

**MDL is a well-designed semantic layer** that effectively bridges Foundation data products and AI-powered SQL generation. The core design is solid, with good separation of concerns and effective integration with vector search.

**Main Issues:**
1. Relationship inference is fragile (heuristic-based)
2. Hardcoded catalog/schema values
3. Limited validation

**Overall Rating: 7.5/10**

**Recommendation:** Keep MDL, but improve relationship inference and add validation layer. The design is sound and serves the TTYD use case well.
