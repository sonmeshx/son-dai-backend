# Prompt Engineering - Best Practices Applied

**Date:** 2025-11-23
**Focus:** Generic, efficient, maintainable prompts

---

## Changes Made

### ✅ Removed Hardcoded Examples

**Before:**
```
Example: "Which hubs drive most of our transit in flow?"
- table: origin_transit_in_cargo_lanes_fvbu2p
- column: origin_transit_in_weight_distribution
```

**After:**
```
Example: Ranking query with flexible time reasoning

Step 1: Identify key entities and metrics
- Need to find entities with highest/lowest values
- Look for tables containing relevant entity and metric columns

Step 2: Consider time period
- Analyze question wording and context
- Decide based on intent: all data vs recent data
```

---

## Best Practices Applied

### 1. **Generic Over Specific** ✅
- No hardcoded table names in examples
- No hardcoded column names in examples
- Patterns work for any domain/schema

### 2. **Principle-Based Guidance** ✅
- Teach reasoning patterns, not specific queries
- Focus on "how to think" not "what to use"
- Transferable across different schemas

### 3. **Flexible Intelligence** ✅
- LLM uses judgment based on context
- Not rigid rules, but guidelines with reasoning
- Balances multiple factors (freshness, completeness, intent)

### 4. **Clean Examples** ✅
- Show reasoning structure, not specific tables
- Demonstrate decision-making process
- Avoid coupling to specific database schema

---

## Prompt Structure

### Reasoning Prompt
```
SYSTEM: Generic guidelines for reasoning
  - Think deeply about question
  - Consider context and data
  - State reasoning explicitly

EXAMPLES: Pattern-based, not specific
  - Example 1: Ranking queries
  - Example 2: Time-based queries
  - Example 3: Historical analysis

USER: Actual schema + question
  - Real DDLs for this query
  - Real relationships
  - Real metadata
```

### SQL Generation Prompt
```
SYSTEM: Trino SQL rules
  - Dialect-specific syntax
  - Generic best practices
  - Output format

USER: Schema + reasoning + question
  - Implements reasoning plan
  - Uses provided schema
  - Generates executable SQL
```

---

## Benefits

### Maintainability ✅
- Change schema → prompts still work
- Add new tables → no prompt updates needed
- Generic patterns apply everywhere

### Flexibility ✅
- Works across different domains
- Adapts to various schemas
- LLM makes intelligent decisions

### Efficiency ✅
- Shorter prompts (removed hardcoded examples)
- Less context needed
- Faster processing

### Quality ✅
- Better generalization
- More consistent reasoning
- Clearer decision-making

---

## Comparison

### Old Approach (Bad)
```markdown
Example: "Which hubs drive most of our transit in flow?"

Step 1: Use origin_transit_in_cargo_lanes_fvbu2p
Step 2: Sum origin_transit_in_weight_distribution
Step 3: Since no timeframe, use last 30 days  ❌ Hardcoded assumption
Step 4: Rank by DENSE_RANK()
```

**Problems:**
- ❌ Hardcoded table names
- ❌ Hardcoded time assumption (30 days)
- ❌ Specific to one schema
- ❌ No reasoning, just instructions

### New Approach (Good)
```markdown
Example: Ranking query with flexible time reasoning

Step 1: Identify key entities and metrics
- Find tables with entity and metric columns

Step 2: Consider time period
- Analyze question context (present vs past tense)
- Check for explicit time mentions
- Decide based on intent and data availability
- State reasoning clearly

Step 3: Plan aggregation
- Determine metric to aggregate
- Identify grouping dimension

Step 4: Plan ranking
- Use DENSE_RANK() with appropriate ordering
- Filter for top N results
```

**Benefits:**
- ✅ Generic pattern
- ✅ Intelligent decision-making
- ✅ Works for any schema
- ✅ Clear reasoning process

---

## Key Principles

### 1. Teach Patterns, Not Examples
```
❌ Bad: Use table X with column Y
✅ Good: Find tables containing entity and metric data
```

### 2. Enable Decision-Making
```
❌ Bad: Always use last 30 days
✅ Good: Decide based on question intent and data context
```

### 3. Stay Domain-Agnostic
```
❌ Bad: For cargo transit queries...
✅ Good: For ranking queries...
```

### 4. Explicit Reasoning
```
❌ Bad: Use all data (no explanation)
✅ Good: Use all data because question implies cumulative total
```

---

## Files Modified

1. ✅ `src/ttyd/prompts/sql_generation_reasoning.py`
   - Removed hardcoded table/column examples
   - Added generic pattern examples
   - Flexible time filter guidance

2. ✅ `src/ttyd/prompts/sql_generation.py`
   - Removed hardcoded column names (flight_month → month columns)
   - Generic data validation guidance

---

## Testing Impact

These changes make prompts:
- **More robust** - work across schema changes
- **More maintainable** - no updates needed for new tables
- **More intelligent** - LLM reasons rather than follows rigid rules
- **More efficient** - shorter, cleaner prompts

---

## Related Documents

1. `TTYD_FIXES_APPLIED.md` - SQL error fixes
2. `NATS_CONNECTION_FIX.md` - Connection handling
3. `TIMEOUT_FIX.md` - Timeout handling
4. `TIME_FILTER_FIX.md` - Time filter logic
5. **PROMPT_IMPROVEMENTS.md** - This document

---

**Status: ✅ PROMPTS IMPROVED WITH BEST PRACTICES**

Generated: 2025-11-23
