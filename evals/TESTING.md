# Running All Evals

```bash
uv run pytest evals/ -v
```

## What this command actually does

### The `norecursedirs` catch

This command does **NOT** run all tests. From `pyproject.toml`:

```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
norecursedirs = ["evals/answer_quality"]
```

`norecursedirs` tells pytest: "when recursively discovering tests, skip this directory." Since `pytest evals/` uses recursive discovery, it **skips `evals/answer_quality/`**.

**Result:**

| Command | What runs |
|---------|-----------|
| `uv run pytest evals/ -v` | Only `evals/component_evals/` (~450 tests) |
| `uv run pytest evals/component_evals/ -v` | Only `evals/component_evals/` (~450 tests) |
| `uv run pytest evals/answer_quality/ -v` | Only `evals/answer_quality/` (63 tests) |

So **`pytest evals/` is equivalent to `pytest evals/component_evals/`**, not both combined.

### Why?

The answer quality tests are separated because:
1. They're self-contained unit tests (no infrastructure, no API keys)
2. Component evals require OpenAI API keys and are slower (real LLM calls)
3. Different failure modes — answer quality tests should always pass, component evals may skip without API keys

### To truly run everything

```bash
# Run both test suites
uv run pytest evals/answer_quality/ evals/component_evals/ -v
```

Or override `norecursedirs`:

```bash
uv run pytest evals/ --override-ini="norecursedirs=[]" -v
```

---

## The 3 commands compared

### 1. `uv run pytest evals/answer_quality/ -v`

**63 tests** in 1 file (`test_checkers.py`).

Tests the 8 deterministic answer quality checkers — pure string/regex/math logic. Verifies that checkers correctly identify quality issues in generated answers (wrong numbers, missing entities, jargon, hallucinations, bad tone, etc.).

- **Infrastructure:** None
- **API keys:** None
- **Speed:** Fast (< 5 seconds total, checkers run in < 10ms each)
- **Should always pass:** Yes

See: [`evals/answer_quality/TESTING.md`](answer_quality/TESTING.md)

### 2. `uv run pytest evals/component_evals/ -v`

**~450 tests** across 17 files.

Tests every TTYD pipeline component against real OpenAI APIs with mock infrastructure (MockNATS, MockQdrant, InMemorySession). Covers intent classification, schema retrieval, SQL generation, SQL validation, answer generation, capabilities, conversations, context handling, regressions, and adversarial inputs.

- **Infrastructure:** OpenAI API key required (most tests skip without it)
- **API keys:** `OPENAI_API_KEY` or `MX_OPENAI_API_KEY`
- **Speed:** Slow (real LLM API calls, ~5-15 minutes for full suite)
- **May skip tests:** Yes, if no API key is set

See: [`evals/component_evals/TESTING.md`](component_evals/TESTING.md)

### 3. `uv run pytest evals/ -v`

**Same as #2** due to `norecursedirs`. Does not include answer quality tests.

---

## Quick reference

```bash
# Answer quality checkers only (fast, no infra)
uv run pytest evals/answer_quality/ -v

# Component evals only (needs OpenAI key)
uv run pytest evals/component_evals/ -v

# Both suites together
uv run pytest evals/answer_quality/ evals/component_evals/ -v

# Only regression tests
uv run pytest evals/component_evals/test_regression_live.py -v

# Only adversarial tests
uv run pytest evals/component_evals/test_adversarial_live.py -v

# Skip slow tests
uv run pytest evals/component_evals/ -v -m "not slow"

# Run a specific test class
uv run pytest evals/component_evals/test_sql_generation_live.py::TestBasicSQLGeneration -v

# Run a specific test
uv run pytest evals/answer_quality/test_checkers.py::TestFactualGroundingChecker::test_exact_number_match -v
```

---

## Infrastructure setup

Before running component evals, start the infrastructure:

```bash
# Full Foundation data (55+ tables)
./evals/start_eval_infra.sh --foundation-data

# Basic test schema (2 tables)
./evals/start_eval_infra.sh
```

This starts: PostgreSQL, NATS, Trino, Qdrant, Mock Foundation.

Most component evals only need an OpenAI API key (infrastructure is mocked). But some tests (real NATS execution validation) need the full stack running.

```bash
# Required for most component evals
export MX_OPENAI_API_KEY='sk-...'

# Required for real execution tests
export NATS_URL='nats://localhost:4222'
export DATABASE_URL='postgresql+asyncpg://dai_user:dai_password@localhost:5432/dashboards'
```

Stop infrastructure:
```bash
./evals/stop_eval_infra.sh
```
