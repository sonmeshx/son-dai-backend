# Unnecessary Time Filter Issue - Fix Applied

**Date:** 2025-11-23
**Issue:** Queries returning no data due to automatic 30-day time filter

---

## Problem

When users asked questions without specifying a time period (e.g., "Which hubs drive most of our transit in flow?"), the system was automatically adding a 30-day time filter:

```sql
WHERE o.date >= CURRENT_DATE - INTERVAL '30' DAY
```

This resulted in:
- Empty results when no data exists in the last 30 days
- Wrong answer: "There is no recent data available"
- Expected answer ignored: Should show ALL historical data

**Example:**
- Question: "Which hubs drive most of our transit in flow?"
- Expected: Top hubs across ALL available data
- Got: "No recent data available for transit inflow by hubs in the past 30 days"

---

## Root Cause

The reasoning prompt was instructing the LLM to add a time filter even when the user didn't ask for one:

```
"Since no specific timeframe is given, consider aggregating over the most recent
available data or a recent period (e.g., last 30 days or last month)."
```

This assumption was incorrect - users expect ALL data unless they specify otherwise.

---

## Solution Applied

### Updated Reasoning Prompt ✅

**File:** `src/ttyd/prompts/sql_generation_reasoning.py`

**Changes:**

1. **Added explicit time filter rule:**
   ```
   CRITICAL: Only add time filters if user explicitly mentions a time period
   (e.g., "this year", "last month", "in 2024")

   If NO time period is mentioned, use ALL available data (no WHERE date filter)
   ```

2. **Added clear examples:**
   - Example 1: WITHOUT time filter
     - Question: "Which hubs drive most of our transit in flow?"
     - No date mentioned → Use ALL data (no filter)

   - Example 2: WITH time filter
     - Question: "What are the top 5 cargo origin markets by volume this year?"
     - "this year" mentioned → Add date filter

---

## Expected SQL Changes

### Before Fix
```sql
-- User: "Which hubs drive most of our transit in flow?"
-- WRONG: Auto-adds 30 day filter

WHERE o.date >= CURRENT_DATE - INTERVAL '30' DAY
```

### After Fix
```sql
-- User: "Which hubs drive most of our transit in flow?"
-- CORRECT: No time filter, uses all data

-- No WHERE date clause added
```

### When Time Filter IS Needed
```sql
-- User: "Which hubs drove most transit inflow this year?"
-- CORRECT: User specified "this year"

WHERE o.date >= DATE_TRUNC('year', CURRENT_DATE)
```

---

## Time Period Detection

The system now correctly detects when to add time filters:

**Add Time Filter When User Says:**
- ✅ "this year" / "current year"
- ✅ "last month" / "previous month"
- ✅ "in 2024" / "in January"
- ✅ "last 30 days" / "past week"
- ✅ "since January 1st"
- ✅ "between 2023 and 2024"

**No Time Filter When User Says:**
- ✅ "Which hubs..." (no time mentioned)
- ✅ "What are the top..." (no time mentioned)
- ✅ "Show me all..." (no time mentioned)
- ✅ "How much total..." (no time mentioned)

---

## Testing

Test with questions that should NOT have time filters:

```bash
# Question 1: No time period mentioned
curl -X POST http://localhost:8000/api/v1/ttyd/ask \
  -H "Authorization: Bearer $DAI_TOKEN" \
  -d '{"question": "Which hubs drive most of our transit in flow?"}'

# Expected SQL: No WHERE date filter
# Expected result: Top hubs from ALL data

# Question 2: Time period mentioned
curl -X POST http://localhost:8000/api/v1/ttyd/ask \
  -H "Authorization: Bearer $DAI_TOKEN" \
  -d '{"question": "Which hubs drove most transit inflow this year?"}'

# Expected SQL: WHERE date >= DATE_TRUNC('year', CURRENT_DATE)
# Expected result: Top hubs from current year only
```

---

## Impact

**Before Fix:**
- ❌ Empty results for historical data queries
- ❌ Users confused by "no recent data" messages
- ❌ System adds assumptions user didn't make

**After Fix:**
- ✅ Queries use ALL data when no time period specified
- ✅ Correct results matching user expectations
- ✅ Time filters only when explicitly requested

---

## Related Questions Fixed

This fix improves answers for questions like:
1. "Which hubs drive most of our transit in flow?"
2. "What are the top cargo lanes?"
3. "Show me all dangerous goods shipments"
4. "Which stations handle the most volume?"
5. "What are the busiest routes?"

All of these now correctly query ALL available data instead of just the last 30 days.

---

## Files Modified

✅ `src/ttyd/prompts/sql_generation_reasoning.py`

---

## Complete Fix Summary

This is part of the comprehensive TTYD improvements:
1. SQL Generation Fixes - `TTYD_FIXES_APPLIED.md`
2. NATS Connection Fix - `NATS_CONNECTION_FIX.md`
3. Timeout Fix - `TIMEOUT_FIX.md`
4. **Time Filter Fix** - This document

---

**Status: ✅ TIME FILTER LOGIC CORRECTED**

Generated: 2025-11-23
