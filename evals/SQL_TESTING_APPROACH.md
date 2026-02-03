# SQL Testing Approach: Current vs Target

## Current Approach ❌

### What We're Doing Now

The current evaluation tests use **very basic string matching** to validate generated SQL:

```python
# Example from test_sql_generation_live.py
async def test_simple_select(self, sql_generator, schema_context):
    sql, _ = await sql_generator.generate_sql(...)
    
    # Weak assertions - just checking if strings exist
    assert sql.upper().startswith("SELECT")
    assert "cargo_flights" in sql.lower()
```

### Problems with Current Approach

1. **No SQL Structure Validation**
   - ✅ Checks: "Does 'SELECT' appear in the string?"
   - ❌ Missing: "Is this valid SQL syntax?"
   - ❌ Missing: "Does it parse correctly?"

2. **No Semantic Validation**
   - ✅ Checks: "Does 'cargo_flights' appear?"
   - ❌ Missing: "Is the table name correct?"
   - ❌ Missing: "Are the columns valid?"
   - ❌ Missing: "Is the WHERE clause correct?"

3. **No Comparison to Expected SQL**
   - ✅ Checks: "Does it have WHERE?"
   - ❌ Missing: "Does it match the expected query structure?"
   - ❌ Missing: "Are the conditions logically equivalent?"

4. **False Positives**
   ```sql
   -- This would pass current tests but is wrong:
   SELECT * FROM cargo_flights WHERE "SELECT" IN ('SELECT', 'cargo_flights')
   ```

5. **No Query Equivalence Checking**
   - Can't detect if two semantically equivalent queries are the same
   - Can't handle different but correct SQL formulations

---

## Target Approach ✅

### Multi-Level SQL Validation

#### Level 1: Syntax Validation (sqlglot)

**What**: Parse SQL and validate syntax

```python
import sqlglot

def validate_sql_syntax(sql: str) -> Tuple[bool, Optional[str]]:
    """Validate SQL syntax using sqlglot."""
    try:
        parsed = sqlglot.parse_one(sql, read="trino")
        return True, None
    except Exception as e:
        return False, str(e)
```

**Benefits**:
- Catches syntax errors immediately
- Validates Trino dialect compatibility
- No false positives from string matching

#### Level 2: Structure Validation (sqlglot AST)

**What**: Validate SQL structure (tables, columns, clauses)

```python
def validate_sql_structure(sql: str, expected: Dict) -> Tuple[bool, List[str]]:
    """Validate SQL structure against expected components."""
    parsed = sqlglot.parse_one(sql, read="trino")
    errors = []
    
    # Check tables
    tables = [t.sql() for t in parsed.find_all(sqlglot.expressions.Table)]
    if expected["tables"]:
        for expected_table in expected["tables"]:
            if expected_table not in tables:
                errors.append(f"Missing expected table: {expected_table}")
    
    # Check columns
    columns = [c.sql() for c in parsed.find_all(sqlglot.expressions.Column)]
    if expected["columns"]:
        for expected_col in expected["columns"]:
            if expected_col not in columns:
                errors.append(f"Missing expected column: {expected_col}")
    
    # Check WHERE clause exists
    if expected.get("has_where") and not parsed.find(sqlglot.expressions.Where):
        errors.append("Missing expected WHERE clause")
    
    # Check ORDER BY
    if expected.get("has_order_by") and not parsed.find(sqlglot.expressions.Order):
        errors.append("Missing expected ORDER BY clause")
    
    return len(errors) == 0, errors
```

**Benefits**:
- Validates actual SQL structure, not just strings
- Catches missing clauses, wrong tables/columns
- More robust than regex/string matching

#### Level 3: Semantic Equivalence (sqlglot + normalization)

**What**: Compare generated SQL to expected SQL semantically

```python
def normalize_sql(sql: str) -> str:
    """Normalize SQL for comparison (remove whitespace, normalize case, etc.)."""
    parsed = sqlglot.parse_one(sql, read="trino")
    # Normalize: lowercase, remove extra spaces, standardize formatting
    normalized = parsed.sql(pretty=False).lower().strip()
    # Remove comments
    normalized = re.sub(r'--.*?\n', '', normalized)
    return normalized

def sql_equivalent(sql1: str, sql2: str) -> bool:
    """Check if two SQL queries are semantically equivalent."""
    try:
        norm1 = normalize_sql(sql1)
        norm2 = normalize_sql(sql2)
        
        # Simple normalization comparison
        if norm1 == norm2:
            return True
        
        # More advanced: Compare AST structure
        parsed1 = sqlglot.parse_one(sql1, read="trino")
        parsed2 = sqlglot.parse_one(sql2, read="trino")
        
        # Compare key components
        return (
            _tables_match(parsed1, parsed2) and
            _columns_match(parsed1, parsed2) and
            _where_conditions_match(parsed1, parsed2) and
            _order_by_match(parsed1, parsed2)
        )
    except Exception:
        return False
```

**Benefits**:
- Handles different but equivalent SQL formulations
- `SELECT hub, volume` vs `SELECT volume, hub` → equivalent
- `WHERE hub = 'JFK'` vs `WHERE 'JFK' = hub` → equivalent

#### Level 4: Expected SQL Comparison

**What**: Compare against known-good expected SQL

```python
# Test with expected SQL
EXPECTED_SQL = """
    SELECT hub, volume 
    FROM iceberg.foundation.cargo_flights 
    WHERE hub = 'JFK'
    ORDER BY volume DESC
    LIMIT 10
"""

async def test_query_with_expected(self, sql_generator, schema_context):
    """Test SQL generation against expected SQL."""
    sql, _ = await sql_generator.generate_sql(
        question="Show me top 10 JFK flights by volume",
        ...
    )
    
    # Level 1: Syntax
    assert validate_sql_syntax(sql)[0], "Generated SQL has syntax errors"
    
    # Level 2: Structure
    expected_structure = {
        "tables": ["cargo_flights"],
        "columns": ["hub", "volume"],
        "has_where": True,
        "has_order_by": True,
        "has_limit": True,
    }
    is_valid, errors = validate_sql_structure(sql, expected_structure)
    assert is_valid, f"Structure errors: {errors}"
    
    # Level 3: Semantic equivalence
    assert sql_equivalent(sql, EXPECTED_SQL), \
        f"Generated SQL doesn't match expected:\nGenerated: {sql}\nExpected: {EXPECTED_SQL}"
```

**Benefits**:
- Clear pass/fail criteria
- Easy to update expected SQL as requirements change
- Catches regressions

---

## Implementation Plan

### Phase 1: Add SQL Validation Utilities

Create `evals/sql_validation_utils.py`:

```python
"""Utilities for validating generated SQL in tests."""
import sqlglot
from typing import Dict, List, Tuple, Optional

def validate_sql_syntax(sql: str) -> Tuple[bool, Optional[str]]:
    """Validate SQL syntax."""
    ...

def validate_sql_structure(sql: str, expected: Dict) -> Tuple[bool, List[str]]:
    """Validate SQL structure."""
    ...

def normalize_sql(sql: str) -> str:
    """Normalize SQL for comparison."""
    ...

def sql_equivalent(sql1: str, sql2: str) -> bool:
    """Check semantic equivalence."""
    ...
```

### Phase 2: Update Existing Tests

Replace string matching with structure validation:

```python
# OLD
assert "SELECT" in sql.upper()
assert "cargo_flights" in sql.lower()

# NEW
is_valid, errors = validate_sql_structure(sql, {
    "tables": ["cargo_flights"],
    "has_select": True,
})
assert is_valid, errors
```

### Phase 3: Add Expected SQL Tests

Add new test class with expected SQL comparisons:

```python
class TestSQLWithExpected:
    """Tests comparing generated SQL to expected SQL."""
    
    @pytest.mark.asyncio
    async def test_simple_select_expected(self, sql_generator, schema_context):
        """Generated SQL should match expected for simple SELECT."""
        expected_sql = "SELECT hub, volume FROM iceberg.foundation.cargo_flights"
        
        sql, _ = await sql_generator.generate_sql(
            question="Show me hub and volume",
            ...
        )
        
        assert sql_equivalent(sql, expected_sql), \
            f"Generated: {sql}\nExpected: {expected_sql}"
```

### Phase 4: Add Test Data with Expected SQL

Create `evals/fixtures/sql_test_cases.py`:

```python
SQL_TEST_CASES = [
    {
        "question": "Show me hub and volume",
        "expected_sql": "SELECT hub, volume FROM iceberg.foundation.cargo_flights",
        "expected_structure": {
            "tables": ["cargo_flights"],
            "columns": ["hub", "volume"],
        }
    },
    {
        "question": "Top 10 flights by volume",
        "expected_sql": """
            SELECT * FROM iceberg.foundation.cargo_flights 
            ORDER BY volume DESC LIMIT 10
        """,
        "expected_structure": {
            "tables": ["cargo_flights"],
            "has_order_by": True,
            "has_limit": True,
        }
    },
    # ... more test cases
]
```

---

## Comparison Table

| Aspect | Current Approach | Target Approach |
|--------|------------------|-----------------|
| **Syntax Check** | ❌ None | ✅ sqlglot parsing |
| **Structure Check** | ⚠️ String matching | ✅ AST traversal |
| **Semantic Check** | ❌ None | ✅ Normalization + equivalence |
| **Expected SQL** | ❌ None | ✅ Compare to known-good SQL |
| **False Positives** | ⚠️ High | ✅ Low |
| **False Negatives** | ⚠️ Medium | ✅ Low |
| **Maintainability** | ⚠️ Hard (regex) | ✅ Easy (structured) |
| **Debugging** | ⚠️ Hard | ✅ Clear error messages |

---

## Example: Before vs After

### Before (Current)

```python
async def test_filter_query(self, sql_generator, schema_context):
    sql, _ = await sql_generator.generate_sql(
        question="Show me JFK flights",
        ...
    )
    
    # Weak assertions
    assert "WHERE" in sql.upper()
    assert "JFK" in sql.upper() or "hub" in sql.lower()
    
    # ❌ This would pass but is wrong:
    # SELECT * FROM cargo_flights WHERE "WHERE" LIKE '%JFK%'
```

### After (Target)

```python
async def test_filter_query(self, sql_generator, schema_context):
    sql, _ = await sql_generator.generate_sql(
        question="Show me JFK flights",
        ...
    )
    
    # Level 1: Syntax
    is_valid, error = validate_sql_syntax(sql)
    assert is_valid, f"Syntax error: {error}"
    
    # Level 2: Structure
    is_valid, errors = validate_sql_structure(sql, {
        "tables": ["cargo_flights"],
        "has_where": True,
        "where_conditions": ["hub = 'JFK'"],  # Expected condition
    })
    assert is_valid, f"Structure errors: {errors}"
    
    # Level 3: Expected SQL
    expected_sql = "SELECT * FROM iceberg.foundation.cargo_flights WHERE hub = 'JFK'"
    assert sql_equivalent(sql, expected_sql), \
        f"Generated: {sql}\nExpected: {expected_sql}"
    
    # ✅ Now catches the false positive!
```

---

## Next Steps

1. **Create `evals/sql_validation_utils.py`** with validation functions
2. **Update `test_sql_generation_live.py`** to use structure validation
3. **Add `evals/fixtures/sql_test_cases.py`** with expected SQL
4. **Create `test_sql_expected_live.py`** for expected SQL comparison tests
5. **Update documentation** with new testing approach

---

## References

- **sqlglot**: https://github.com/tobymao/sqlglot
- **Current SQL Validator**: `src/ttyd/services/sql_validator.py`
- **Current Tests**: `evals/test_sql_generation_live.py`
