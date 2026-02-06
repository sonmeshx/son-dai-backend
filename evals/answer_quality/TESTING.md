# Answer Quality Tests

```bash
uv run pytest evals/answer_quality/ -v
```

## What this command does

### Step 1: `uv run` resolves the virtualenv

`uv` reads `pyproject.toml`, finds/creates the `.venv/` directory, and runs `pytest` using that Python environment so all project dependencies are available.

### Step 2: pytest reads its config

Pytest finds `[tool.pytest.ini_options]` in `pyproject.toml`:

```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
norecursedirs = ["evals/answer_quality"]   # <-- blocks recursive discovery
```

**Important:** `norecursedirs` means `pytest evals/` will **skip** this directory. But passing the path explicitly (`pytest evals/answer_quality/`) **bypasses** `norecursedirs`. This is why this command exists as a separate invocation.

### Step 3: pytest discovers tests

Pytest scans `evals/answer_quality/` for files matching `test_*.py`. It finds one file: **`test_checkers.py`** (887 lines, 63 tests).

The other files in this directory are library code (not test files):

| File | Purpose |
|------|---------|
| `answer_quality.py` | The 8 checker classes being tested |
| `checker_config.yaml` | Weights and settings for checkers |
| `eval_runner.py` | Single-turn Q&A evaluation runner |
| `conversation_eval.py` | Multi-turn conversation evaluation runner |
| `scope_eval.py` | Scope boundary evaluation runner |
| `populate_qdrant.py` | Qdrant schema embedding script |
| `data_loader.py` | Foundation parquet data loader |
| `schema_provider.py` | Schema metadata for Qdrant |
| `groundtruth.json` | 228 Q&A test cases (used by eval_runner, not pytest) |

### Step 4: fixtures resolve

Many test classes define a `@pytest.fixture` named `checker` that creates a fresh checker instance per test:

```python
class TestFactualGroundingChecker:
    @pytest.fixture
    def checker(self):
        return FactualGroundingChecker(tolerance=0.01)

    def test_exact_number_match(self, checker):   # pytest injects fixture here
        answer = "The total is 1,234 units."
        sql_results = [{"total": 1234}]
        result = checker.check(answer, sql_results)
        assert result.passed
```

There is **no conftest.py** in this directory — all fixtures are defined inline in the test file.

### Step 5: tests run

Each test follows the same pattern:
1. Create a checker instance (via fixture)
2. Call `checker.check(...)` with simulated inputs (answer text, SQL results, question)
3. Assert the `CheckResult` has the expected `passed`, `score`, and `issues`

**No infrastructure needed** — all tests are pure in-memory string/regex operations.

---

## What is being tested

The test file verifies the **8 deterministic answer quality checkers** defined in `answer_quality.py`. These checkers evaluate whether a TTYD-generated natural language answer is good, without using an LLM.

### The real-world flow being evaluated

```
User: "How much cargo did JFK handle?"
  -> TTYD generates SQL -> runs it -> gets [{"airport": "JFK", "volume": 1234567}]
  -> TTYD generates answer: "JFK airport processed 1,234,567 metric tons."
  -> Answer Quality Checkers: Is this answer good?
```

The tests verify that each checker correctly identifies quality issues.

---

## All 63 tests, class by class

### `TestCheckerConfig` (6 tests) — Config loading

Tests that `checker_config.yaml` loads correctly and the weight system works.

| Test | What it verifies |
|------|-----------------|
| `test_config_loads_from_yaml` | `get_config()` returns dict with `weights` and `checker_settings` |
| `test_config_weights_sum_to_one` | All 8 weights sum to ~1.0 |
| `test_default_config_used_if_missing` | Nonexistent path falls back to `DEFAULT_CONFIG` |
| `test_checker_uses_config_weights` | `AnswerQualityChecker` loads config on init |
| `test_custom_config_override` | Custom config dict overrides defaults |
| `test_reload_config` | `reload_config()` refreshes the global config |

Config file (`checker_config.yaml`):
```yaml
weights:
  factual: 0.30       # Numbers match data (highest weight)
  entity: 0.15        # Key entities mentioned
  structure: 0.15     # Format, length, readability
  template: 0.10      # Answer pattern matching
  tone: 0.10          # Professional language
  jargon: 0.10        # No SQL/technical jargon
  completeness: 0.05  # Addresses all question parts
  hallucination: 0.05 # No unsupported claims
```

---

### `TestFactualGroundingChecker` (6 tests) — Do numbers match the data?

**Weight: 0.30 (highest)**. Extracts numbers from the answer via regex, compares against numbers from SQL results within a tolerance (default 1%).

| Test | Answer | SQL Data | Expected |
|------|--------|----------|----------|
| `test_exact_number_match` | "The total is 1,234" | total=1234 | Pass (exact match) |
| `test_missing_number` | "The total is 9999" | total=1234 | Fail (9999 not in data) |
| `test_wrong_number` | "The total is 5,000" | total=1234 | Fail (5000 not in data) |
| `test_within_tolerance` | "approximately 1,235" | total=1234 | Pass (within 1%) |
| `test_empty_results` | "No data was found." | [] | Pass (nothing to verify) |
| `test_multiple_numbers` | "A had 100, B had 200" | A=100, B=200 | Pass (both grounded) |

How the checker works internally:
```
1. _extract_numbers("The total is 1,234 units.") -> [1234.0]
2. _extract_data_numbers([{"total": 1234}])       -> {1234.0}
3. _is_grounded(1234.0, {1234.0})                 -> True
4. score = grounded / total = 1/1 = 1.0
```

---

### `TestEntityCoverageChecker` (3 tests) — Are key entities mentioned?

**Weight: 0.15**. Extracts entities (proper nouns, acronyms, domain terms) from the question and SQL results, checks how many appear in the answer.

| Test | Scenario | Expected |
|------|----------|----------|
| `test_entities_mentioned` | Q: "sales for JFK?" A: "JFK had 1,234" | Pass |
| `test_entity_missing` | Q: "JFK and LAX?" A: "the airport had..." | Lower score (missing names) |
| `test_no_entities_needed` | Q: "total sales?" A: "total is 1,234" | Pass (no specific entities) |

Score formula: `(question_coverage * 0.6) + (data_coverage * 0.4)`

---

### `TestStructureChecker` (6 tests) — Is the format correct?

**Weight: 0.15**. Checks 5 structural qualities: word count (5-300), ending punctuation, capitalization, question echo ratio, placeholder detection.

| Test | Input | Expected |
|------|-------|----------|
| `test_proper_length` | 11-word sentence with period | Pass |
| `test_too_short` | "Yes." (1 word) | Fail — below min 5 words |
| `test_too_long` | 400 words | Reduced score — above max 300 |
| `test_proper_punctuation` | Ends with "." | Pass |
| `test_missing_punctuation` | No period at end | Lower score |
| `test_echoes_question` | Answer repeats the question | High echo_ratio flagged |

---

### `TestTemplateChecker` (6 tests) — Does the answer format match the question type?

**Weight: 0.10**. Different question types should produce different answer patterns. Uses regex to detect aggregation, comparison, listing, explanation, and error templates.

| Test | Scenario |
|------|----------|
| `test_aggregation_answer` | "The total is 1,234,567 tons" -> matches AGGREGATION |
| `test_comparison_answer` | "JFK has 30% more than LAX" -> matches COMPARISON |
| `test_listing_answer` | "1. JFK, 2. LAX, 3. ORD" -> matches LISTING |
| `test_infer_aggregation_type` | "What is the total?" -> infers AGGREGATION |
| `test_infer_comparison_type` | "Compare JFK and LAX" -> infers COMPARISON |
| `test_infer_listing_type` | "What are the top 10?" -> infers LISTING |

---

### `TestToneChecker` (5 tests) — Is the language professional?

**Weight: 0.10**. Scans for casual language, excessive hedging (3+ instances), and apologetic openings.

| Test | Input | Expected |
|------|-------|----------|
| `test_professional_tone` | "The total for Q1 was..." | Pass |
| `test_casual_greeting` | "Hey! The total is..." | Fail — casual pattern |
| `test_excessive_hedging` | "I think maybe... not sure, perhaps" | Lower score |
| `test_emojis_flagged` | "The total is 1,234! 👍" | Fail — emoji |
| `test_overly_apologetic` | "Sorry, I apologize..." | Lower score |

---

### `TestJargonChecker` (5 tests) — Is there SQL/technical jargon?

**Weight: 0.10**. Users should never see SQL syntax, database terms, or technical types in answers. Scans 3 categories: SQL jargon, DB jargon, technical types.

| Test | Input | Expected |
|------|-------|----------|
| `test_clean_answer` | "The total is 1,234,567 tons." | Pass |
| `test_sql_in_answer` | "I ran select * from cargo_flights..." | Fail — SQL syntax |
| `test_database_jargon` | "The table cargo_flights contains 1,234 rows..." | Fail — DB terms |
| `test_technical_types` | "The varchar field returned null..." | Fail — types |
| `test_table_suffix_pattern` | "...from cargo_flights_d0tnr4..." | Fail — internal suffix |

---

### `TestCompletenessChecker` (4 tests) — Is the answer complete?

**Weight: 0.05**. Detects multi-part questions, truncation (`...`, `etc.`), and explicit incompleteness ("I don't have enough data").

| Test | Scenario | Expected |
|------|----------|----------|
| `test_complete_single_part` | Single Q, full A | Pass |
| `test_incomplete_multi_part` | 2 questions, 1 answer | Detects num_question_parts >= 2 |
| `test_truncated_answer` | Ends with "..." | Flagged as truncated |
| `test_explicit_incompleteness` | "I don't have enough data" | Flagged |

---

### `TestHallucinationChecker` (5 tests) — Are claims grounded in data?

**Weight: 0.05**. Catches comparisons without data, trend claims without time columns, definitive claims with limited rows, and entity hallucination.

| Test | Scenario | Expected |
|------|----------|----------|
| `test_grounded_answer` | "JFK had 1,234 tons" with JFK in data | Pass |
| `test_comparison_without_data` | "JFK higher than LAX" with only 1 row | Fail |
| `test_trend_without_time` | "increasing over time" with no date column | Fail |
| `test_definitive_claims_limited_data` | "All airports" with only 2 rows | Fail |
| `test_entity_hallucination` | Mentions "LAX" but only JFK in data | Fail |

---

### `TestAnswerQualityChecker` (3 tests) — All 8 checkers combined

Tests `AnswerQualityChecker` which runs all 8 checkers and computes a weighted score:

```
overall_score = (0.30 * factual) + (0.15 * entity) + (0.15 * structure)
              + (0.10 * template) + (0.10 * tone)   + (0.10 * jargon)
              + (0.05 * completeness) + (0.05 * hallucination)
```

| Test | Input | Expected |
|------|-------|----------|
| `test_high_quality_answer` | "JFK processed 1,234,567 metric tons" | score >= 0.6, factual passes |
| `test_low_quality_answer` | "Hey! maybe 5000? lol 😀" | overall_passed=False, score < 0.5 |
| `test_report_methods` | Any answer | `get_failed_checks()`, `get_summary()`, `to_dict()` all work |

---

### `TestCheckerEdgeCases` (4 tests) — Don't crash on weird input

| Test | Scenario |
|------|----------|
| `test_empty_answer` | Empty string "" |
| `test_none_sql_results` | Empty list [] |
| `test_unicode_in_answer` | "café shipped 1,234 tonnes of café beans" |
| `test_very_long_number` | 1,234,567,890,123 (trillion-scale) |

---

### `TestCheckerPerformance` (10 tests) — Speed benchmarks

Runs each checker **100 times** using `time.perf_counter()`, asserts average is under the threshold. Ensures checkers are fast enough for real-time use.

| Test | Checker | Threshold |
|------|---------|-----------|
| `test_factual_grounding_performance` | FactualGroundingChecker | < 10ms |
| `test_entity_coverage_performance` | EntityCoverageChecker | < 10ms |
| `test_structure_performance` | StructureChecker | < 10ms |
| `test_template_performance` | TemplateChecker | < 10ms |
| `test_tone_performance` | ToneChecker | < 10ms |
| `test_jargon_performance` | JargonChecker | < 10ms |
| `test_completeness_performance` | CompletenessChecker | < 10ms |
| `test_hallucination_performance` | HallucinationChecker | < 10ms |
| `test_combined_checker_performance` | All 8 combined | < 50ms |
| `test_performance_summary` | All + summary table | < 10ms each, < 50ms combined |

---

## Infrastructure requirements

**None.** All 63 tests are pure in-memory. No Docker, no Qdrant, no NATS, no Trino, no OpenAI API, no database. They test regex/string/math logic only.

---

## Architecture diagram

```
test_checkers.py                  answer_quality.py             checker_config.yaml
  │                                 │                             │
  │  TestCheckerConfig ──────────→  get_config()  ←──── loads ────┘
  │  TestFactualGrounding ───────→  FactualGroundingChecker.check()
  │  TestEntityCoverage ─────────→  EntityCoverageChecker.check()
  │  TestStructure ──────────────→  StructureChecker.check()
  │  TestTemplate ───────────────→  TemplateChecker.check()
  │  TestTone ───────────────────→  ToneChecker.check()
  │  TestJargon ─────────────────→  JargonChecker.check()
  │  TestCompleteness ───────────→  CompletenessChecker.check()
  │  TestHallucination ──────────→  HallucinationChecker.check()
  │  TestAnswerQualityChecker ───→  AnswerQualityChecker.check()  (runs all 8)
  │  TestCheckerEdgeCases ───────→  (various checkers)
  │  TestCheckerPerformance ─────→  (all checkers, 100 iterations each)
  │
  └─ Every test returns a CheckResult(passed, score, issues, details)
```
