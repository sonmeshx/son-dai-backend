"""
Answer Quality Checkers for TTYD Evaluation.

This module provides deterministic (non-LLM) approaches to evaluate
the quality of generated text answers:

1. FactualGroundingChecker - Verifies numbers/facts match SQL results
2. EntityCoverageChecker - Ensures key entities are mentioned
3. StructureChecker - Validates length, format, and sentence structure
4. TemplateChecker - Matches answers against expected patterns
5. ToneChecker - Validates professional language
6. JargonChecker - Detects SQL/technical jargon
7. CompletenessChecker - Checks all question parts addressed
8. HallucinationChecker - Detects unsupported claims
9. NLIEntailmentChecker - Uses NLI model to verify factual support

These checkers are more reliable than LLM-as-Judge approaches because
they use deterministic rules or small specialized models.

Configuration is loaded from checker_config.yaml for easy tuning.
"""

import re
from dataclasses import dataclass, field
from typing import Any, Optional
from enum import Enum
from pathlib import Path

import yaml


# Default configuration (used if config file not found)
DEFAULT_CONFIG = {
    "weights": {
        "factual": 0.30,
        "entity": 0.15,
        "structure": 0.15,
        "template": 0.10,
        "tone": 0.10,
        "jargon": 0.10,
        "completeness": 0.05,
        "hallucination": 0.05,
    },
    "nli_bonus_weight": 0.05,
    "checker_settings": {
        "factual": {"tolerance": 0.01},
        "structure": {"min_words": 5, "max_words": 300},
    },
}


def load_checker_config(config_path: Optional[Path] = None) -> dict:
    """Load checker configuration from YAML file.
    
    Args:
        config_path: Path to config file. If None, uses default location.
        
    Returns:
        Configuration dictionary with weights, thresholds, and settings.
    """
    if config_path is None:
        config_path = Path(__file__).parent / "checker_config.yaml"
    
    if config_path.exists():
        try:
            with open(config_path) as f:
                config = yaml.safe_load(f)
            return config
        except Exception as e:
            print(f"Warning: Could not load config from {config_path}: {e}")
            return DEFAULT_CONFIG
    else:
        return DEFAULT_CONFIG


# Global config - loaded once at module import
_CONFIG: Optional[dict] = None


def get_config() -> dict:
    """Get the checker configuration (loads on first access)."""
    global _CONFIG
    if _CONFIG is None:
        _CONFIG = load_checker_config()
    return _CONFIG


def reload_config(config_path: Optional[Path] = None) -> dict:
    """Reload configuration from file."""
    global _CONFIG
    _CONFIG = load_checker_config(config_path)
    return _CONFIG


class AnswerType(Enum):
    """Types of answers for template matching."""
    AGGREGATION = "aggregation"  # SUM, COUNT, AVG results
    COMPARISON = "comparison"    # More/less than comparisons
    LISTING = "listing"          # List of items
    EXPLANATION = "explanation"  # Descriptive text
    ERROR = "error"              # Error/inability message
    UNKNOWN = "unknown"


@dataclass
class CheckResult:
    """Result of a quality check."""
    passed: bool
    score: float  # 0.0 to 1.0
    issues: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class QualityReport:
    """Combined quality report from all checkers."""
    overall_passed: bool
    overall_score: float
    # Core checkers
    factual_grounding: Optional[CheckResult] = None
    entity_coverage: Optional[CheckResult] = None
    structure: Optional[CheckResult] = None
    template: Optional[CheckResult] = None
    entailment: Optional[CheckResult] = None
    # New checkers
    tone: Optional[CheckResult] = None
    jargon: Optional[CheckResult] = None
    completeness: Optional[CheckResult] = None
    hallucination: Optional[CheckResult] = None
    
    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            "overall_passed": self.overall_passed,
            "overall_score": self.overall_score,
            "checks": {
                "factual_grounding": self._check_to_dict(self.factual_grounding),
                "entity_coverage": self._check_to_dict(self.entity_coverage),
                "structure": self._check_to_dict(self.structure),
                "template": self._check_to_dict(self.template),
                "entailment": self._check_to_dict(self.entailment),
                "tone": self._check_to_dict(self.tone),
                "jargon": self._check_to_dict(self.jargon),
                "completeness": self._check_to_dict(self.completeness),
                "hallucination": self._check_to_dict(self.hallucination),
            }
        }
    
    def get_failed_checks(self) -> list[str]:
        """Return names of all checks that failed."""
        failed = []
        for name, check in [
            ("factual_grounding", self.factual_grounding),
            ("entity_coverage", self.entity_coverage),
            ("structure", self.structure),
            ("template", self.template),
            ("tone", self.tone),
            ("jargon", self.jargon),
            ("completeness", self.completeness),
            ("hallucination", self.hallucination),
            ("entailment", self.entailment),
        ]:
            if check and not check.passed:
                failed.append(name)
        return failed
    
    def get_summary(self) -> str:
        """Return a human-readable summary."""
        status = "✓ PASSED" if self.overall_passed else "✗ FAILED"
        score = f"{self.overall_score:.1%}"
        failed = self.get_failed_checks()
        
        lines = [f"{status} (score: {score})"]
        if failed:
            lines.append(f"  Failed checks: {', '.join(failed)}")
        return "\n".join(lines)
    
    @staticmethod
    def _check_to_dict(check: Optional[CheckResult]) -> Optional[dict]:
        if check is None:
            return None
        return {
            "passed": check.passed,
            "score": check.score,
            "issues": check.issues,
            "details": check.details,
        }


class FactualGroundingChecker:
    """
    Verifies that numbers and facts in the answer match the SQL results.
    
    This is the most reliable checker for numeric answers - if the answer
    claims "JFK has 5000 volume" but the data shows 3000, this catches it.
    """
    
    def __init__(self, tolerance: float = 0.01):
        """
        Args:
            tolerance: Relative tolerance for numeric comparisons (e.g., 0.01 = 1%)
        """
        self.tolerance = tolerance
    
    def check(self, answer: str, sql_results: list[dict]) -> CheckResult:
        """
        Check if numbers in the answer are grounded in the SQL results.
        
        Args:
            answer: The generated text answer
            sql_results: List of dictionaries from SQL execution
            
        Returns:
            CheckResult with grounding verification
        """
        issues = []
        
        # Extract numbers from the answer (integers and decimals)
        answer_numbers = self._extract_numbers(answer)
        
        # Extract all numeric values from SQL results
        data_numbers = self._extract_data_numbers(sql_results)
        
        # Check for ungrounded numbers (in answer but not in data)
        ungrounded = []
        grounded = []
        
        for num in answer_numbers:
            if self._is_grounded(num, data_numbers):
                grounded.append(num)
            else:
                ungrounded.append(num)
        
        if ungrounded:
            issues.append(f"Ungrounded numbers: {ungrounded}")
        
        # Calculate score
        total = len(answer_numbers)
        if total == 0:
            score = 1.0  # No numbers to verify
        else:
            score = len(grounded) / total
        
        return CheckResult(
            passed=len(ungrounded) == 0,
            score=score,
            issues=issues,
            details={
                "numbers_in_answer": answer_numbers,
                "numbers_in_data": list(data_numbers),
                "grounded": grounded,
                "ungrounded": ungrounded,
            }
        )
    
    def _extract_numbers(self, text: str) -> list[float]:
        """Extract numeric values from text."""
        # Match integers and decimals, with optional commas
        pattern = r'\b[\d,]+(?:\.\d+)?\b'
        matches = re.findall(pattern, text)
        
        numbers = []
        for match in matches:
            try:
                # Remove commas and convert
                num = float(match.replace(',', ''))
                numbers.append(num)
            except ValueError:
                continue
        
        return numbers
    
    def _extract_data_numbers(self, sql_results: list[dict]) -> set[float]:
        """Extract all numeric values from SQL results."""
        numbers = set()
        
        for row in sql_results:
            for value in row.values():
                if isinstance(value, (int, float)):
                    numbers.add(float(value))
                elif isinstance(value, str):
                    # Try to parse numeric strings
                    try:
                        numbers.add(float(value.replace(',', '')))
                    except ValueError:
                        pass
        
        return numbers
    
    def _is_grounded(self, num: float, data_numbers: set[float]) -> bool:
        """Check if a number is grounded in the data (with tolerance)."""
        if num in data_numbers:
            return True
        
        # Check with tolerance
        for data_num in data_numbers:
            if data_num == 0:
                if num == 0:
                    return True
            elif abs(num - data_num) / abs(data_num) <= self.tolerance:
                return True
        
        return False


class EntityCoverageChecker:
    """
    Checks that key entities from the question and data appear in the answer.
    
    If the user asks about "JFK hub" and the data contains JFK, the answer
    should mention JFK. Missing entities suggest incomplete answers.
    """
    
    # Domain-specific terms for cargo/aviation context
    DOMAIN_TERMS = {
        "hub", "hubs", "volume", "volumes", "flight", "flights",
        "cargo", "destination", "destinations", "origin", "origins",
        "total", "average", "count", "sum", "date", "month", "year",
    }
    
    def __init__(
        self,
        question_threshold: float = 0.5,
        data_threshold: float = 0.3,
    ):
        """
        Args:
            question_threshold: Minimum coverage of question entities (0-1)
            data_threshold: Minimum coverage of data entities (0-1)
        """
        self.question_threshold = question_threshold
        self.data_threshold = data_threshold
    
    def check(
        self, 
        question: str, 
        answer: str, 
        sql_results: list[dict]
    ) -> CheckResult:
        """
        Check entity coverage in the answer.
        
        Args:
            question: The original question
            answer: The generated answer
            sql_results: SQL execution results
            
        Returns:
            CheckResult with coverage analysis
        """
        issues = []
        
        # Extract entities
        question_entities = self._extract_question_entities(question)
        data_entities = self._extract_data_entities(sql_results)
        
        answer_lower = answer.lower()
        
        # Calculate coverage
        q_mentioned = {e for e in question_entities if e.lower() in answer_lower}
        d_mentioned = {e for e in data_entities if e.lower() in answer_lower}
        
        q_coverage = len(q_mentioned) / len(question_entities) if question_entities else 1.0
        d_coverage = len(d_mentioned) / max(len(data_entities), 1)
        
        # Check thresholds
        if q_coverage < self.question_threshold:
            missing = question_entities - q_mentioned
            issues.append(f"Low question entity coverage ({q_coverage:.0%}): missing {missing}")
        
        if d_coverage < self.data_threshold and data_entities:
            issues.append(f"Low data entity coverage ({d_coverage:.0%})")
        
        # Combined score (weighted average)
        score = (q_coverage * 0.6) + (d_coverage * 0.4)
        
        return CheckResult(
            passed=len(issues) == 0,
            score=score,
            issues=issues,
            details={
                "question_entities": list(question_entities),
                "data_entities": list(data_entities),
                "mentioned_from_question": list(q_mentioned),
                "mentioned_from_data": list(d_mentioned),
                "question_coverage": q_coverage,
                "data_coverage": d_coverage,
            }
        )
    
    def _extract_question_entities(self, text: str) -> set[str]:
        """Extract entities from the question."""
        entities = set()
        
        # Quoted strings
        entities.update(re.findall(r'"([^"]+)"', text))
        entities.update(re.findall(r"'([^']+)'", text))
        
        # Capitalized words (likely proper nouns)
        entities.update(re.findall(r'\b[A-Z][A-Z]+\b', text))  # Acronyms like JFK
        entities.update(re.findall(r'\b[A-Z][a-z]{2,}\b', text))  # Names
        
        # Domain terms
        words = text.lower().split()
        entities.update(w for w in words if w in self.DOMAIN_TERMS)
        
        return entities
    
    def _extract_data_entities(self, sql_results: list[dict]) -> set[str]:
        """Extract key values from SQL results."""
        entities = set()
        
        for row in sql_results:
            for key, value in row.items():
                # Column names
                entities.add(key)
                
                # String values (likely categories, names)
                if isinstance(value, str) and len(value) > 1:
                    entities.add(value)
        
        return entities


class StructureChecker:
    """
    Validates the structural quality of the answer.
    
    Checks for:
    - Appropriate length (not too terse or verbose)
    - Proper sentence structure
    - Not just echoing the question
    - Completeness indicators
    """
    
    def __init__(
        self,
        min_words: int = 5,
        max_words: int = 300,
        require_punctuation: bool = True,
        max_question_echo: float = 0.7,
    ):
        """
        Args:
            min_words: Minimum word count
            max_words: Maximum word count
            require_punctuation: Whether to require ending punctuation
            max_question_echo: Maximum allowed overlap with question
        """
        self.min_words = min_words
        self.max_words = max_words
        self.require_punctuation = require_punctuation
        self.max_question_echo = max_question_echo
    
    def check(self, answer: str, question: str) -> CheckResult:
        """
        Check structural quality of the answer.
        
        Args:
            answer: The generated answer
            question: The original question
            
        Returns:
            CheckResult with structure analysis
        """
        issues = []
        scores = []
        
        answer = answer.strip()
        words = answer.split()
        word_count = len(words)
        
        # Length check
        if word_count < self.min_words:
            issues.append(f"Too terse: {word_count} words (min: {self.min_words})")
            scores.append(word_count / self.min_words)
        elif word_count > self.max_words:
            issues.append(f"Too verbose: {word_count} words (max: {self.max_words})")
            scores.append(self.max_words / word_count)
        else:
            scores.append(1.0)
        
        # Punctuation check
        if self.require_punctuation:
            if not answer.endswith(('.', '!', '?', ':')):
                issues.append("Missing ending punctuation")
                scores.append(0.8)
            else:
                scores.append(1.0)
        
        # Capitalization check
        if answer and not answer[0].isupper():
            issues.append("Does not start with capital letter")
            scores.append(0.9)
        else:
            scores.append(1.0)
        
        # Question echo detection
        echo_ratio = self._calculate_echo_ratio(question, answer)
        if echo_ratio > self.max_question_echo and word_count < 30:
            issues.append(f"Answer echoes question too much ({echo_ratio:.0%})")
            scores.append(1.0 - echo_ratio)
        else:
            scores.append(1.0)
        
        # Empty or placeholder check
        placeholder_patterns = [
            r"^i don't know",
            r"^i cannot",
            r"^sorry",
            r"^unfortunately",
            r"^n/a$",
            r"^none$",
        ]
        is_placeholder = any(
            re.search(p, answer.lower()) for p in placeholder_patterns
        )
        if is_placeholder:
            issues.append("Answer appears to be a placeholder/refusal")
            scores.append(0.5)
        
        # Calculate overall score
        score = sum(scores) / len(scores) if scores else 0.0
        
        return CheckResult(
            passed=len(issues) == 0,
            score=score,
            issues=issues,
            details={
                "word_count": word_count,
                "echo_ratio": echo_ratio,
                "is_placeholder": is_placeholder,
            }
        )
    
    def _calculate_echo_ratio(self, question: str, answer: str) -> float:
        """Calculate how much the answer echoes the question."""
        q_words = set(question.lower().split())
        a_words = set(answer.lower().split())
        
        if not q_words:
            return 0.0
        
        overlap = len(q_words & a_words)
        return overlap / len(q_words)


class TemplateChecker:
    """
    Verifies that answers match expected structural templates.
    
    Different query types should produce different answer formats:
    - Aggregations: "The total X is Y"
    - Comparisons: "X is higher/lower than Y"
    - Listings: "The results include: A, B, C"
    """
    
    # Regex patterns for different answer types
    TEMPLATES = {
        AnswerType.AGGREGATION: [
            r"(?:the\s+)?(?:total|sum|average|mean|count|number)\s+(?:of\s+)?[\w\s]+(?:is|are|equals?|:)\s*[\d,]+",
            r"(?:there\s+are|we\s+have)\s+[\d,]+\s+",
            r"[\d,]+\s+(?:total|in\s+total|altogether)",
            r"(?:amounts?\s+to|totals?)\s+[\d,]+",
        ],
        AnswerType.COMPARISON: [
            r"(?:is|are)\s+(?:higher|lower|greater|less|more|fewer|bigger|smaller)\s+than",
            r"(?:compared\s+to|versus|vs\.?)",
            r"(?:increased|decreased|grew|declined)\s+(?:by|from)",
            r"(?:the\s+)?(?:highest|lowest|most|least|best|worst)",
        ],
        AnswerType.LISTING: [
            r"(?:the\s+)?(?:results?|data|values?|items?)\s+(?:include|are|show|contain)s?:?",
            r"(?:here\s+(?:are|is)|following|listed\s+below)",
            r"(?:\d+\.\s+|\*\s+|-\s+).+(?:\d+\.\s+|\*\s+|-\s+)",  # Numbered/bulleted list
        ],
        AnswerType.EXPLANATION: [
            r"(?:this\s+(?:is|means|shows|indicates)|because|since|due\s+to)",
            r"(?:the\s+reason|explanation|in\s+other\s+words)",
        ],
        AnswerType.ERROR: [
            r"(?:cannot|can't|unable\s+to|no\s+data|not\s+(?:found|available))",
            r"(?:error|invalid|failed)",
            r"(?:sorry|unfortunately|i\s+(?:cannot|can't))",
        ],
    }
    
    def check(
        self, 
        answer: str, 
        expected_type: Optional[AnswerType] = None
    ) -> CheckResult:
        """
        Check if answer matches expected template.
        
        Args:
            answer: The generated answer
            expected_type: Expected answer type (if known)
            
        Returns:
            CheckResult with template matching analysis
        """
        issues = []
        answer_lower = answer.lower()
        
        # Detect what type of answer this appears to be
        detected_types = []
        for answer_type, patterns in self.TEMPLATES.items():
            for pattern in patterns:
                if re.search(pattern, answer_lower, re.IGNORECASE):
                    detected_types.append(answer_type)
                    break
        
        # Determine the primary detected type
        detected_type = detected_types[0] if detected_types else AnswerType.UNKNOWN
        
        # If expected type provided, check if it matches
        if expected_type and expected_type != AnswerType.UNKNOWN:
            if expected_type not in detected_types:
                issues.append(
                    f"Expected {expected_type.value} template but detected {detected_type.value}"
                )
                score = 0.5
            else:
                score = 1.0
        else:
            # No expected type - just verify some structure was detected
            if detected_type == AnswerType.UNKNOWN:
                issues.append("Answer doesn't match any known template pattern")
                score = 0.7
            else:
                score = 1.0
        
        return CheckResult(
            passed=len(issues) == 0,
            score=score,
            issues=issues,
            details={
                "detected_type": detected_type.value,
                "all_detected_types": [t.value for t in detected_types],
                "expected_type": expected_type.value if expected_type else None,
            }
        )
    
    def infer_expected_type(self, question: str) -> AnswerType:
        """
        Infer the expected answer type from the question.
        
        Args:
            question: The user's question
            
        Returns:
            Expected AnswerType
        """
        q_lower = question.lower()
        
        # Aggregation indicators
        if any(w in q_lower for w in ["total", "sum", "count", "how many", "how much", "average"]):
            return AnswerType.AGGREGATION
        
        # Comparison indicators
        if any(w in q_lower for w in ["compare", "versus", "vs", "higher", "lower", "more than", "less than"]):
            return AnswerType.COMPARISON
        
        # Listing indicators
        if any(w in q_lower for w in ["list", "show all", "what are", "which"]):
            return AnswerType.LISTING
        
        # Explanation indicators
        if any(w in q_lower for w in ["why", "explain", "how does", "what does"]):
            return AnswerType.EXPLANATION
        
        return AnswerType.UNKNOWN


class ToneChecker:
    """
    Checks that the answer uses professional, appropriate tone.
    
    TTYD guidelines specify:
    - No casual greetings ("Hey!", "Hi there!")
    - Professional language
    - Clear and direct communication
    """
    
    # Patterns that indicate unprofessional tone
    CASUAL_PATTERNS = [
        r"^hey[!,\s]",
        r"^hi there[!,\s]",
        r"^yo[!,\s]",
        r"^sup[!,\s]",
        r"^what's up",
        r"^howdy",
        r"\blol\b",
        r"\bomg\b",
        r"\bbtw\b",
        r"😀|😊|🙂|😎|👍|🎉",  # Emojis (unless requested)
    ]
    
    # Patterns that indicate hedging/uncertainty (sometimes OK, but flag)
    HEDGING_PATTERNS = [
        r"\bi think\b",
        r"\bprobably\b",
        r"\bmaybe\b",
        r"\bi guess\b",
        r"\bi'm not sure\b",
        r"\bperhaps\b",
        r"\bmight be\b",
    ]
    
    # Patterns for overly apologetic tone
    APOLOGETIC_PATTERNS = [
        r"^sorry",
        r"^i apologize",
        r"^unfortunately",
        r"^i'm afraid",
        r"^regrettably",
    ]
    
    def check(self, answer: str) -> CheckResult:
        """
        Check tone of the answer.
        
        Args:
            answer: The generated answer
            
        Returns:
            CheckResult with tone analysis
        """
        issues = []
        scores = []
        answer_lower = answer.lower()
        
        # Check for casual language
        casual_found = []
        for pattern in self.CASUAL_PATTERNS:
            if re.search(pattern, answer_lower, re.IGNORECASE):
                casual_found.append(pattern)
        
        if casual_found:
            issues.append(f"Casual/unprofessional language detected: {len(casual_found)} patterns")
            scores.append(0.5)
        else:
            scores.append(1.0)
        
        # Check for excessive hedging
        hedge_count = sum(
            1 for p in self.HEDGING_PATTERNS 
            if re.search(p, answer_lower)
        )
        if hedge_count >= 3:
            issues.append(f"Excessive hedging ({hedge_count} instances)")
            scores.append(0.7)
        else:
            scores.append(1.0)
        
        # Check for overly apologetic start
        for pattern in self.APOLOGETIC_PATTERNS:
            if re.search(pattern, answer_lower):
                # Only an issue if the answer could be more direct
                if len(answer.split()) > 10:
                    issues.append("Starts with apologetic language")
                    scores.append(0.8)
                    break
        else:
            scores.append(1.0)
        
        score = sum(scores) / len(scores) if scores else 1.0
        
        return CheckResult(
            passed=len(issues) == 0,
            score=score,
            issues=issues,
            details={
                "casual_patterns_found": casual_found,
                "hedge_count": hedge_count,
            }
        )


class JargonChecker:
    """
    Detects SQL/technical jargon that shouldn't appear in user-facing answers.
    
    TTYD guidelines specify:
    - Avoid technical jargon unless necessary
    - Never mention SQL, tables, or columns unless relevant
    """
    
    # SQL terms that shouldn't appear in user answers
    SQL_JARGON = [
        r"\bselect\s+\*?\s*from\b",
        r"\bwhere\s+\w+\s*[=<>]",
        r"\bgroup\s+by\b",
        r"\border\s+by\b",
        r"\bjoin\b",
        r"\bleft\s+join\b",
        r"\binner\s+join\b",
        r"\bhaving\b",
        r"\bunion\b",
        r"\bsubquery\b",
        r"\bcte\b",
        r"\bwith\s+\w+\s+as\s*\(",
    ]
    
    # Database terms
    DB_JARGON = [
        r"\btable\s+\w+",
        r"\bcolumn\s+\w+",
        r"\bschema\b",
        r"\bdatabase\b",
        r"\bquery\b",
        r"\btrino\b",
        r"\biceberg\b",
        r"\bfoundation\.\w+",
        r"_[a-z0-9]{6}\b",  # Table suffixes like _d0tnr4
    ]
    
    # Technical terms that may confuse non-technical users
    TECHNICAL_JARGON = [
        r"\bnull\b",
        r"\bboolean\b",
        r"\binteger\b",
        r"\bvarchar\b",
        r"\btimestamp\b",
        r"\baggregat",
        r"\bprimary\s+key\b",
        r"\bforeign\s+key\b",
    ]
    
    def check(self, answer: str) -> CheckResult:
        """
        Check for technical jargon in the answer.
        
        Args:
            answer: The generated answer
            
        Returns:
            CheckResult with jargon analysis
        """
        issues = []
        answer_lower = answer.lower()
        
        # Check SQL jargon
        sql_found = []
        for pattern in self.SQL_JARGON:
            if re.search(pattern, answer_lower):
                sql_found.append(pattern)
        
        if sql_found:
            issues.append(f"SQL syntax in answer ({len(sql_found)} patterns)")
        
        # Check DB jargon
        db_found = []
        for pattern in self.DB_JARGON:
            matches = re.findall(pattern, answer_lower)
            if matches:
                db_found.extend(matches)
        
        if db_found:
            issues.append(f"Database jargon: {db_found[:3]}...")
        
        # Check technical jargon
        tech_found = []
        for pattern in self.TECHNICAL_JARGON:
            if re.search(pattern, answer_lower):
                tech_found.append(pattern)
        
        if tech_found:
            issues.append(f"Technical terms that may confuse users: {len(tech_found)}")
        
        # Calculate score
        total_jargon = len(sql_found) + len(db_found) + len(tech_found)
        if total_jargon == 0:
            score = 1.0
        elif total_jargon <= 2:
            score = 0.8
        elif total_jargon <= 5:
            score = 0.5
        else:
            score = 0.2
        
        return CheckResult(
            passed=total_jargon == 0,
            score=score,
            issues=issues,
            details={
                "sql_jargon": sql_found,
                "db_jargon": db_found[:5],  # Limit for readability
                "technical_jargon": tech_found,
                "total_jargon_count": total_jargon,
            }
        )


class CompletenessChecker:
    """
    Checks if the answer addresses all parts of the question.
    
    Multi-part questions should have multi-part answers.
    """
    
    # Indicators of multi-part questions
    MULTI_PART_INDICATORS = [
        r"\band\b",
        r"\balso\b", 
        r"\bas well as\b",
        r"\b(?:first|second|third)ly?\b",
        r"\d+\)",  # Numbered list
        r"[,;]\s*(?:and\s+)?(?:what|how|why|which|where|when)",
    ]
    
    # Question words that indicate distinct sub-questions
    QUESTION_WORDS = ["what", "how", "why", "which", "where", "when", "who"]
    
    def check(self, question: str, answer: str) -> CheckResult:
        """
        Check if answer is complete relative to the question.
        
        Args:
            question: The original question
            answer: The generated answer
            
        Returns:
            CheckResult with completeness analysis
        """
        issues = []
        question_lower = question.lower()
        answer_lower = answer.lower()
        
        # Count question parts
        question_parts = self._extract_question_parts(question_lower)
        num_parts = len(question_parts)
        
        # Estimate answer parts (by sentence count or list items)
        answer_parts = self._count_answer_parts(answer)
        
        # Check if answer seems to address multiple parts
        if num_parts > 1:
            # Multi-part question - expect structured answer
            if answer_parts < num_parts * 0.5:
                issues.append(
                    f"Question has {num_parts} parts but answer seems incomplete "
                    f"({answer_parts} distinct points)"
                )
        
        # Check for truncation indicators
        truncation_patterns = [
            r"\.\.\.$",
            r"etc\.$",
            r"and so on\.$",
            r"and more\.$",
        ]
        for pattern in truncation_patterns:
            if re.search(pattern, answer_lower):
                issues.append("Answer appears truncated")
                break
        
        # Check for explicit incompleteness
        incomplete_phrases = [
            r"i don't have enough",
            r"i cannot determine",
            r"more information needed",
            r"data not available",
            r"unable to find",
        ]
        for phrase in incomplete_phrases:
            if re.search(phrase, answer_lower):
                issues.append("Answer explicitly states incompleteness")
                break
        
        # Calculate score
        if not issues:
            score = 1.0
        elif len(issues) == 1:
            score = 0.7
        else:
            score = 0.4
        
        return CheckResult(
            passed=len(issues) == 0,
            score=score,
            issues=issues,
            details={
                "question_parts": question_parts,
                "num_question_parts": num_parts,
                "answer_parts_estimate": answer_parts,
            }
        )
    
    def _extract_question_parts(self, question: str) -> list[str]:
        """Extract distinct parts/sub-questions from the question."""
        parts = []
        
        # Split by "and" between question phrases
        for qword in self.QUESTION_WORDS:
            if qword in question:
                parts.append(qword)
        
        # Check for numbered items
        numbered = re.findall(r'\d+\)\s*([^,]+)', question)
        parts.extend(numbered)
        
        # If no explicit parts, treat as single question
        if not parts:
            parts = [question]
        
        return parts
    
    def _count_answer_parts(self, answer: str) -> int:
        """Count distinct parts in the answer."""
        # Count by sentences
        sentences = re.split(r'[.!?]+', answer)
        sentences = [s.strip() for s in sentences if s.strip()]
        
        # Count list items
        list_items = len(re.findall(r'(?:^|\n)\s*[-•*]\s+', answer))
        numbered_items = len(re.findall(r'(?:^|\n)\s*\d+[.)]\s+', answer))
        
        # Use max of sentence count or list items
        return max(len(sentences), list_items + numbered_items)


class HallucinationChecker:
    """
    Detects potential hallucinations - claims not supported by the data.
    
    More robust than just checking numbers - also checks:
    - Entities claimed but not in data
    - Comparisons made without basis
    - Trend claims without supporting data
    """
    
    # Comparison words that require data support
    COMPARISON_WORDS = [
        r"\bhigher\b", r"\blower\b", r"\bmore\b", r"\bless\b",
        r"\bincreased\b", r"\bdecreased\b", r"\bgrew\b", r"\bdeclined\b",
        r"\bbiggest\b", r"\bsmallest\b", r"\bhighest\b", r"\blowest\b",
        r"\bbest\b", r"\bworst\b", r"\btop\b", r"\bbottom\b",
    ]
    
    # Trend claims
    TREND_WORDS = [
        r"\btrend\b", r"\bpattern\b", r"\bconsistently\b",
        r"\bover time\b", r"\bhistorically\b", r"\btypically\b",
    ]
    
    # Definitive claims
    DEFINITIVE_WORDS = [
        r"\balways\b", r"\bnever\b", r"\ball\b", r"\bnone\b",
        r"\beveryone\b", r"\bno one\b", r"\bevery\b",
    ]
    
    def check(
        self, 
        answer: str, 
        sql_results: list[dict],
        question: str = "",
    ) -> CheckResult:
        """
        Check for potential hallucinations.
        
        Args:
            answer: The generated answer
            sql_results: The actual data
            question: Original question for context
            
        Returns:
            CheckResult with hallucination analysis
        """
        issues = []
        answer_lower = answer.lower()
        
        # Check for comparison claims
        comparisons = []
        for pattern in self.COMPARISON_WORDS:
            if re.search(pattern, answer_lower):
                comparisons.append(pattern)
        
        # If comparisons made, verify data has multiple rows to compare
        if comparisons and len(sql_results) < 2:
            issues.append(
                f"Comparison words used ({len(comparisons)}) but data has "
                f"only {len(sql_results)} row(s)"
            )
        
        # Check for trend claims
        trends = []
        for pattern in self.TREND_WORDS:
            if re.search(pattern, answer_lower):
                trends.append(pattern)
        
        # Trends need time-series data
        if trends:
            has_time_column = any(
                any(t in col.lower() for t in ["date", "time", "year", "month", "day"])
                for row in sql_results[:1]
                for col in row.keys()
            ) if sql_results else False
            
            if not has_time_column:
                issues.append("Trend claims made but data doesn't appear to have time dimension")
        
        # Check for overly definitive claims
        definitives = []
        for pattern in self.DEFINITIVE_WORDS:
            if re.search(pattern, answer_lower):
                definitives.append(pattern)
        
        if definitives and len(sql_results) < 10:
            issues.append(
                f"Definitive claims ({definitives[:2]}) with limited data ({len(sql_results)} rows)"
            )
        
        # Check for specific entities claimed but not in data
        data_entities = set()
        for row in sql_results:
            for value in row.values():
                if isinstance(value, str) and len(value) > 2:
                    data_entities.add(value.lower())
        
        # Extract proper nouns from answer
        proper_nouns = re.findall(r'\b[A-Z][A-Z]+\b', answer)  # Acronyms like JFK
        for noun in proper_nouns:
            if noun.lower() not in data_entities and noun not in ["I", "OK", "US", "UK"]:
                # Could be hallucinated entity
                if noun.lower() not in question.lower():
                    issues.append(f"Entity '{noun}' in answer but not found in data")
        
        # Calculate score
        if not issues:
            score = 1.0
        elif len(issues) == 1:
            score = 0.7
        elif len(issues) == 2:
            score = 0.4
        else:
            score = 0.2
        
        return CheckResult(
            passed=len(issues) == 0,
            score=score,
            issues=issues,
            details={
                "comparisons_found": comparisons,
                "trends_found": trends,
                "definitives_found": definitives,
                "data_row_count": len(sql_results),
            }
        )


class NLIEntailmentChecker:
    """
    Uses Natural Language Inference to verify answer is supported by data.
    
    This uses a small, specialized NLI model (not an LLM) to check if
    the answer is entailed by a description of the SQL results.
    
    Requires: transformers library
    """
    
    def __init__(self, model_name: str = "roberta-large-mnli"):
        """
        Args:
            model_name: HuggingFace model for NLI
        """
        self.model_name = model_name
        self._pipeline = None
    
    def _get_pipeline(self):
        """Lazy load the NLI pipeline."""
        if self._pipeline is None:
            try:
                from transformers import pipeline
                self._pipeline = pipeline(
                    "text-classification",
                    model=self.model_name,
                    device=-1,  # CPU
                )
            except ImportError:
                raise ImportError(
                    "NLIEntailmentChecker requires 'transformers' library. "
                    "Install with: pip install transformers torch"
                )
        return self._pipeline
    
    def check(
        self,
        answer: str,
        data_description: str,
        threshold: float = 0.7,
    ) -> CheckResult:
        """
        Check if the answer is entailed by the data.
        
        Args:
            answer: The generated answer
            data_description: Natural language description of SQL results
            threshold: Minimum confidence for entailment
            
        Returns:
            CheckResult with entailment analysis
        """
        issues = []
        
        try:
            nli = self._get_pipeline()
        except ImportError as e:
            # Gracefully handle missing dependency
            return CheckResult(
                passed=True,
                score=1.0,
                issues=["NLI check skipped: transformers not installed"],
                details={"skipped": True, "reason": str(e)},
            )
        
        # Run NLI inference
        # Format: premise [SEP] hypothesis
        result = nli(f"{data_description} [SEP] {answer}")
        
        label = result[0]["label"]
        confidence = result[0]["score"]
        
        # Interpret results
        if label == "CONTRADICTION":
            issues.append(f"Answer contradicts the data (confidence: {confidence:.0%})")
            score = 0.0
        elif label == "ENTAILMENT":
            if confidence < threshold:
                issues.append(f"Weak entailment (confidence: {confidence:.0%})")
                score = confidence
            else:
                score = 1.0
        else:  # NEUTRAL
            # Neutral is acceptable but not ideal
            score = 0.7
            if confidence > 0.8:
                issues.append("Answer neither contradicts nor is supported by data")
        
        return CheckResult(
            passed=len(issues) == 0 or label != "CONTRADICTION",
            score=score,
            issues=issues,
            details={
                "label": label,
                "confidence": confidence,
                "data_description": data_description[:200],  # Truncate for logging
            }
        )
    
    @staticmethod
    def results_to_description(sql_results: list[dict]) -> str:
        """
        Convert SQL results to natural language description.
        
        Args:
            sql_results: List of dictionaries from SQL execution
            
        Returns:
            Natural language description of the data
        """
        if not sql_results:
            return "The query returned no results."
        
        # Get column names
        columns = list(sql_results[0].keys())
        
        # Build description
        parts = [f"The data has {len(sql_results)} row(s) with columns: {', '.join(columns)}."]
        
        # Describe first few rows
        for i, row in enumerate(sql_results[:5]):
            row_desc = ", ".join(f"{k}={v}" for k, v in row.items())
            parts.append(f"Row {i+1}: {row_desc}.")
        
        if len(sql_results) > 5:
            parts.append(f"... and {len(sql_results) - 5} more rows.")
        
        return " ".join(parts)


class AnswerQualityChecker:
    """
    Combined checker that runs all quality checks.
    
    This is the main entry point for answer quality evaluation.
    Use this to get a comprehensive quality report.
    
    Weights and settings are loaded from checker_config.yaml.
    
    Checkers (default weights from config):
    - FactualGroundingChecker: Numbers match data
    - EntityCoverageChecker: Key entities mentioned
    - StructureChecker: Length, format, completeness
    - TemplateChecker: Answer pattern matching
    - ToneChecker: Professional language
    - JargonChecker: No SQL/technical jargon
    - CompletenessChecker: Addresses all question parts
    - HallucinationChecker: No unsupported claims
    - NLIEntailmentChecker: Logically supported (optional)
    """
    
    def __init__(
        self,
        enable_nli: bool = False,
        enable_all_checks: bool = True,
        config: Optional[dict] = None,
        # Legacy params (override config if provided)
        factual_tolerance: Optional[float] = None,
        min_words: Optional[int] = None,
        max_words: Optional[int] = None,
    ):
        """
        Args:
            enable_nli: Whether to run NLI entailment check (requires transformers)
            enable_all_checks: Whether to run new checkers (tone, jargon, etc.)
            config: Configuration dict (if None, loads from checker_config.yaml)
            factual_tolerance: Override tolerance for numeric comparisons
            min_words: Override minimum word count for structure check
            max_words: Override maximum word count for structure check
        """
        # Load configuration
        self.config = config if config is not None else get_config()
        
        # Get settings from config (with overrides)
        checker_settings = self.config.get("checker_settings", {})
        factual_settings = checker_settings.get("factual", {})
        structure_settings = checker_settings.get("structure", {})
        
        _factual_tolerance = factual_tolerance or factual_settings.get("tolerance", 0.01)
        _min_words = min_words or structure_settings.get("min_words", 5)
        _max_words = max_words or structure_settings.get("max_words", 300)
        
        # Core checkers (always enabled)
        self.factual_checker = FactualGroundingChecker(tolerance=_factual_tolerance)
        self.entity_checker = EntityCoverageChecker()
        self.structure_checker = StructureChecker(
            min_words=_min_words,
            max_words=_max_words,
        )
        self.template_checker = TemplateChecker()
        
        # New checkers (optional but recommended)
        self.enable_all_checks = enable_all_checks
        if enable_all_checks:
            self.tone_checker = ToneChecker()
            self.jargon_checker = JargonChecker()
            self.completeness_checker = CompletenessChecker()
            self.hallucination_checker = HallucinationChecker()
        
        # NLI checker (optional, requires dependencies)
        self.nli_checker = NLIEntailmentChecker() if enable_nli else None
    
    def check(
        self,
        question: str,
        answer: str,
        sql_results: list[dict],
        expected_type: Optional[AnswerType] = None,
    ) -> QualityReport:
        """
        Run all quality checks on the answer.
        
        Args:
            question: The original question
            answer: The generated answer
            sql_results: SQL execution results
            expected_type: Expected answer type (optional)
            
        Returns:
            QualityReport with all check results
        """
        # Run core checks
        factual = self.factual_checker.check(answer, sql_results)
        entity = self.entity_checker.check(question, answer, sql_results)
        structure = self.structure_checker.check(answer, question)
        
        # Infer expected type if not provided
        if expected_type is None:
            expected_type = self.template_checker.infer_expected_type(question)
        template = self.template_checker.check(answer, expected_type)
        
        # Run new checks if enabled
        tone = None
        jargon = None
        completeness = None
        hallucination = None
        
        if self.enable_all_checks:
            tone = self.tone_checker.check(answer)
            jargon = self.jargon_checker.check(answer)
            completeness = self.completeness_checker.check(question, answer)
            hallucination = self.hallucination_checker.check(answer, sql_results, question)
        
        # NLI check (optional)
        entailment = None
        if self.nli_checker and sql_results:
            data_desc = NLIEntailmentChecker.results_to_description(sql_results)
            entailment = self.nli_checker.check(answer, data_desc)
        
        # Load weights from config
        weights = self.config.get("weights", DEFAULT_CONFIG["weights"])
        nli_bonus = self.config.get("nli_bonus_weight", 0.05)
        
        # Calculate overall score (weighted average)
        scores = [
            (factual.score, weights.get("factual", 0.30)),
            (entity.score, weights.get("entity", 0.15)),
            (structure.score, weights.get("structure", 0.15)),
            (template.score, weights.get("template", 0.10)),
        ]
        
        if self.enable_all_checks:
            scores.extend([
                (tone.score, weights.get("tone", 0.10)),
                (jargon.score, weights.get("jargon", 0.10)),
                (completeness.score, weights.get("completeness", 0.05)),
                (hallucination.score, weights.get("hallucination", 0.05)),
            ])
        
        if entailment:
            scores.append((entailment.score, nli_bonus))
        
        total_weight = sum(w for _, w in scores)
        overall_score = sum(s * w for s, w in scores) / total_weight
        
        # All checks run to completion - overall_passed based on all checks passing
        all_checks = [factual, entity, structure, template]
        if self.enable_all_checks:
            all_checks.extend([tone, jargon, completeness, hallucination])
        if entailment:
            all_checks.append(entailment)
        
        overall_passed = all(check.passed for check in all_checks if check is not None)
        
        return QualityReport(
            overall_passed=overall_passed,
            overall_score=overall_score,
            factual_grounding=factual,
            entity_coverage=entity,
            structure=structure,
            template=template,
            entailment=entailment,
            # New checks stored in details
            tone=tone,
            jargon=jargon,
            completeness=completeness,
            hallucination=hallucination,
        )


# Convenience function for quick checks
def check_answer_quality(
    question: str,
    answer: str,
    sql_results: list[dict],
    enable_nli: bool = False,
) -> QualityReport:
    """
    Quick function to check answer quality.
    
    Args:
        question: The original question
        answer: The generated answer
        sql_results: SQL execution results
        enable_nli: Whether to enable NLI check (requires transformers)
        
    Returns:
        QualityReport with all results
    """
    checker = AnswerQualityChecker(enable_nli=enable_nli)
    return checker.check(question, answer, sql_results)
