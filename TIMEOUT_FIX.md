# OpenAI API Timeout Issue - Fix Applied

**Date:** 2025-11-23
**Issue:** System getting stuck after "Generating reasoning plan" step

---

## Problem

The system would sometimes hang after this log message:
```
INFO │ src.ttyd.services.ttyd_orchestrator │ Generating reasoning plan for: Which hubs drive most of our transit inflow?
INFO │ src.ttyd.services.sql_generation_reasoning │ Generating reasoning plan for question: Which hubs drive most of our transit inflow?
```

No further progress would be made, and the request would hang indefinitely.

---

## Root Cause

The OpenAI API calls in the SQL generation pipeline had no timeout configured. If the Azure OpenAI service was slow or unresponsive, the async call would hang forever, blocking the entire request.

**Affected Services:**
1. `sql_generation_reasoning.py` - Reasoning plan generation (step 1)
2. `sql_generator.py` - SQL generation (step 2)

---

## Solution Applied

### 1. Added Timeouts to OpenAI API Calls ✅

**Files Modified:**
- `src/ttyd/services/sql_generation_reasoning.py`
- `src/ttyd/services/sql_generator.py`

**Changes:**
- Added `timeout=120.0` (2 minutes) to all `openai.chat.completions.create()` calls
- Added try-except blocks for better error handling
- Added detailed logging before and after API calls

**Before:**
```python
response = await self.openai.chat.completions.create(
    model=model_name,
    messages=[...],
    temperature=0.1,
    max_tokens=2000,
)
```

**After:**
```python
try:
    logger.info(f"Calling OpenAI API with model: {model_name}")
    response = await self.openai.chat.completions.create(
        model=model_name,
        messages=[...],
        temperature=0.1,
        max_tokens=2000,
        timeout=120.0,  # 2 minute timeout
    )
    logger.info(f"Received response from OpenAI API")
except Exception as e:
    logger.error(f"Error calling OpenAI API: {e}", exc_info=True)
    raise
```

---

## Benefits

1. **No More Hanging:** Requests will timeout after 2 minutes instead of hanging forever
2. **Better Debugging:** Clear logging shows where the delay occurred
3. **Error Visibility:** Timeout errors are logged with full stack traces
4. **User Feedback:** Users get timeout errors instead of waiting indefinitely

---

## Expected Behavior

### Normal Operation
```
INFO │ Calling OpenAI API with model: gpt-4 for reasoning
INFO │ Received reasoning response from OpenAI API
INFO │ Generated reasoning plan with 1234 characters
INFO │ Calling OpenAI API with model: gpt-4 for SQL generation
INFO │ Received response from OpenAI API
INFO │ Generated SQL: 456 characters
```

### Timeout Scenario
```
INFO │ Calling OpenAI API with model: gpt-4 for reasoning
ERROR │ Error calling OpenAI API for reasoning generation: Request timed out
  Traceback:
    ... timeout details ...
```

---

## Timeout Configuration

**Current Settings:**
- Reasoning generation: 120 seconds (2 minutes)
- SQL generation: 120 seconds (2 minutes)
- Total maximum: ~4-5 minutes (including schema retrieval, validation, etc.)

**Recommendations:**
- Monitor actual API response times
- Adjust timeouts if needed based on:
  - Typical response times
  - Acceptable user wait times
  - Azure OpenAI service performance

---

## Monitoring

Watch for timeout errors in logs:
```bash
# Check for timeout errors
grep -i "timeout" logs/dai-backend.log

# Check for stuck requests
grep "Calling OpenAI API" logs/dai-backend.log | \
  grep -v "Received.*response"
```

---

## Related Configuration

Check your Azure OpenAI configuration:
```python
# In .env or config
AZURE_OPENAI_ENDPOINT=https://...
AZURE_OPENAI_DEPLOYMENT_NAME=gpt-4
OPENAI_API_KEY=...
```

Ensure:
- ✅ Endpoint is correct
- ✅ API key is valid
- ✅ Deployment name matches your Azure setup
- ✅ Rate limits are not exceeded

---

## Additional Improvements

### Future Enhancements (Optional)

1. **Retry Logic:**
   ```python
   for attempt in range(3):
       try:
           response = await api_call(timeout=120)
           break
       except TimeoutError:
           if attempt < 2:
               await asyncio.sleep(5)
           else:
               raise
   ```

2. **Adaptive Timeouts:**
   - Track response times
   - Adjust timeout based on historical data
   - Use longer timeouts for complex questions

3. **Streaming:**
   - Use streaming API for faster perceived response
   - Show progress as tokens arrive
   - Better user experience

---

## Testing

Test timeout handling:

```bash
# Normal query (should complete)
curl -X POST http://localhost:8000/api/v1/ttyd/ask \
  -H "Authorization: Bearer $DAI_TOKEN" \
  -d '{"question": "Which hubs drive most of our transit in flow?"}'

# Monitor logs
tail -f logs/dai-backend.log | grep -E "Calling|Received|timeout"
```

Expected logs:
```
INFO │ Calling OpenAI API with model: gpt-4 for reasoning
INFO │ Received reasoning response from OpenAI API
INFO │ Calling OpenAI API with model: gpt-4
INFO │ Received response from OpenAI API
```

---

## Files Modified

1. ✅ `src/ttyd/services/sql_generation_reasoning.py`
2. ✅ `src/ttyd/services/sql_generator.py`

---

## Related Fixes

This is part of the comprehensive TTYD improvements:
1. SQL Generation Fixes - `TTYD_FIXES_APPLIED.md`
2. NATS Connection Fix - `NATS_CONNECTION_FIX.md`
3. **Timeout Fix** - This document

---

**Status: ✅ TIMEOUT HANDLING IMPROVED**

Generated: 2025-11-23
