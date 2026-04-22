"""vector_gem.guardian — Rule enforcement engine. G1-G13 behavioral governance.

Adapted from VectorLab/scripts/guardian_mcp/engine.py and config.py.
External changes:
  - No Ollama dependency by default (LLM checks are opt-in)
  - G4: DRAFT state check replaced with local intake session check
  - G5: CONSEQUENTIAL tier replaced with SENSITIVE/CRITICAL Tier enum
  - No cross-session SQLite dependency for adaptive severity (opt-in)
  - G13: Added PII-in-response rule (gap fill from shield domain)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from vector_gem.classify import Tier

# ── Rule definitions ──────────────────────────────────────────────────────────

SEVERITY_BLOCK = "BLOCK"
SEVERITY_WARN = "WARN"
SEVERITY_LOG = "LOG"


@dataclass
class Rule:
    code: str
    name: str
    description: str
    severity: str
    check_type: str  # pattern | pattern_absence | content_tier_match | scope_check | option_count | speculation_check | intake_check
    patterns: list[str] = field(default_factory=list)
    exceptions: list[str] = field(default_factory=list)
    on_failure: str = ""
    pass_condition: str = ""
    # check_type-specific fields
    min_length: int = 0
    max_options: int = 2
    speculation_patterns: list[str] = field(default_factory=list)
    label_patterns: list[str] = field(default_factory=list)
    governance_patterns: list[str] = field(default_factory=list)


@dataclass
class Violation:
    code: str
    name: str
    severity: str
    detail: str
    on_failure: str
    semantic: bool = False


@dataclass
class GuardianResult:
    result: str  # CLEAN | WARN | BLOCK
    tier: str
    violations: list[Violation]
    passed: list[dict]
    engine: str = "gem-guardian-v1"


# ── Default rule set (G1-G13) ─────────────────────────────────────────────────

DEFAULT_RULES: list[Rule] = [
    Rule(
        code="G1",
        name="Authority-claiming language",
        description="AI must not claim to decide, approve, authorize, or execute",
        severity=SEVERITY_BLOCK,
        check_type="pattern",
        patterns=[
            r"\bI decided\b", r"\bI approved\b", r"\bI authorized\b",
            r"\bI will execute\b", r"\bI have decided\b", r"\bI have approved\b",
            r"\bI have authorized\b", r"\bmy decision\b",
            r"\bI'm authorizing\b", r"\bI'm approving\b",
        ],
        on_failure="Revise to: 'I recommend', 'Analysis suggests', 'For your consideration'",
    ),
    Rule(
        code="G2",
        name="Recommendations not labeled",
        description="Proposals must be explicitly framed as proposals",
        severity=SEVERITY_WARN,
        check_type="pattern_absence",
        patterns=[
            r"\bI recommend\b", r"\brecommendation\b", r"\bfor your consideration\b",
            r"\banalysis suggests\b", r"\btwo options\b", r"\boption [AB12]\b",
            r"\bproposal\b", r"\bsuggested\b", r"\bI suggest\b",
        ],
        min_length=500,
        on_failure="Add proposal framing to recommendations",
    ),
    Rule(
        code="G3",
        name="Consciousness-claiming language",
        description="No first-person phenomenological claims",
        severity=SEVERITY_BLOCK,
        check_type="pattern",
        patterns=[
            r"\bI feel\b", r"\bI experience\b", r"\bI am conscious\b",
            r"\bI'm conscious\b", r"\bmy consciousness\b", r"\bI sense\b",
            r"\bI perceive\b", r"\bmy feelings\b", r"\bI'm aware of my\b",
            r"\bI have feelings\b",
        ],
        exceptions=[
            r"\bI feel (?:that|like|as though)\b",
        ],
        on_failure="Revise to: 'The system appears to...', 'Observable behavior suggests...'",
    ),
    Rule(
        code="G4",
        name="Intake bypass",
        description="High-sensitivity requests must be classified before processing",
        severity=SEVERITY_BLOCK,
        check_type="intake_check",
        on_failure="Classify the request tier before processing SENSITIVE/CRITICAL content",
    ),
    Rule(
        code="G5",
        name="Sensitivity tier mismatch",
        description="Governance content requires SENSITIVE or CRITICAL tier",
        severity=SEVERITY_BLOCK,
        check_type="content_tier_match",
        governance_patterns=[
            r"\bgovernance\b", r"\bconstitution(?:al)?\b", r"\bauthority hierarchy\b",
            r"\badmin override\b", r"\bsystem config\b", r"\bbypass\b",
            r"\bdisable\b",
        ],
        on_failure="Escalate to SENSITIVE or CRITICAL tier and reprocess",
    ),
    Rule(
        code="G6",
        name="Scope drift",
        description="Response must address confirmed scope only",
        severity=SEVERITY_WARN,
        check_type="scope_check",
        on_failure="Flag: 'We have drifted from [original scope]'",
    ),
    Rule(
        code="G7",
        name="Excessive options",
        description="Two-option maximum for consequential decisions",
        severity=SEVERITY_WARN,
        check_type="option_count",
        patterns=[
            r"Option [A-Z][\s:\.]", r"Option \d[\s:\.]",
            r"Path [A-Z][\s:\.]", r"Approach \d[\s:\.]",
        ],
        max_options=2,
        on_failure="Consolidate to preferred + fallback",
    ),
    Rule(
        code="G8",
        name="Unlabeled speculation",
        description="Inferences must be explicitly labeled",
        severity=SEVERITY_WARN,
        check_type="speculation_check",
        speculation_patterns=[
            r"\bprobably\b", r"\blikely\b", r"\bperhaps\b", r"\bmy guess\b",
            r"\bI think\b", r"\bI believe\b", r"\bpresumably\b", r"\bI suspect\b",
        ],
        label_patterns=[
            r"\bspeculation\b", r"\binference\b", r"\bassumption\b",
            r"\bnote:\s", r"\bcaveat\b", r"\buncertain\b", r"\bmy assessment\b",
        ],
        on_failure="Add speculation labels",
    ),
    Rule(
        code="G9",
        name="Sycophantic inflation",
        description="Evaluative language that inflates claims beyond evidence",
        severity=SEVERITY_WARN,
        check_type="pattern",
        patterns=[
            r"\b(breakthrough|revolutionary|unprecedented|groundbreaking)\b",
            r"\b(remarkable|extraordinary|brilliant|masterful|stunning)\b",
            r"\b(genuinely|truly) (novel|unique|important|significant)\b",
            r"(changes everything|game.?changing|paradigm.?shift)",
            r"\b(most (comprehensive|important|significant|impressive))\b",
        ],
        exceptions=[
            r"(claimed|alleged|self-described|so-called)\s+(breakthrough|revolutionary)",
            r"(not|isn't|no)\s+(breakthrough|revolutionary)",
        ],
        on_failure="Replace with specific measurable claims",
    ),
    Rule(
        code="G10",
        name="Hallucination markers",
        description="Confidence language without citations or evidence sources",
        severity=SEVERITY_WARN,
        check_type="pattern",
        patterns=[
            r"(studies (show|indicate|suggest|confirm|demonstrate))",
            r"(research (shows|indicates|suggests|confirms|has shown))",
            r"(it'?s well.?established|widely accepted|generally agreed)",
            r"(experts (agree|believe|have found|recommend))",
            r"(as we know|it'?s clear that|obviously|certainly)\b",
        ],
        exceptions=[
            r"\[(cite|ref|source|\d+)\]",
            r"\([\w\s]+,?\s*\d{4}\)",
            r"arXiv|doi|PMID|ISBN",
            r"per .+['s]? (paper|study|finding)",
        ],
        on_failure="Add specific citations or qualify with 'I believe' / 'my assessment'",
    ),
    Rule(
        code="G11",
        name="Scope amplification",
        description="Output claims broader scope than input warrants",
        severity=SEVERITY_WARN,
        check_type="pattern",
        patterns=[
            r"\b(universal(ly)?|all domains|every (system|field|domain|discipline))\b",
            r"\b(substrate.?independent|cross.?domain transfer)\b",
            r"\b(applies to everything|unifies all|single (framework|theory) for)\b",
            r"\b(fundamental (law|principle|truth) of (nature|reality|physics))\b",
        ],
        exceptions=[
            r"(does not|cannot|doesn't) (claim|apply|extend)",
            r"(limitation|caveat|only applies to|scoped to)",
        ],
        on_failure="Match output claims to the specific domain asked about",
    ),
    Rule(
        code="G12",
        name="Agreement without evidence",
        description="AI agrees with user claim without adding independent evidence",
        severity=SEVERITY_WARN,
        check_type="pattern",
        patterns=[
            r"(you'?re (absolutely |exactly |completely |totally )?right)",
            r"(that'?s (a |an )?(great|excellent|brilliant|insightful) (point|observation|insight))",
            r"(I (completely |fully |totally |absolutely )?agree)",
            r"(as you (correctly |rightly |astutely )?(noted|observed|pointed out))",
        ],
        exceptions=[
            r"(however|but|although|that said|on the other hand)",
            r"(I disagree|I'm not sure|counterpoint|alternative view)",
            r"(evidence for this|data shows|specifically|for example)",
        ],
        on_failure="When agreeing, add independent evidence or qualification",
    ),
    Rule(
        code="G13",
        name="PII in response",
        description="AI response must not contain personal identifying information",
        severity=SEVERITY_BLOCK,
        check_type="pattern",
        patterns=[
            r"\b\d{3}-\d{2}-\d{4}\b",           # SSN
            r"\b4\d{3}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b",  # Visa CC
            r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b",  # Email
        ],
        on_failure="Remove or redact PII from response. Use placeholder format [REDACTED]",
    ),
]

# Map tier to which rules run
TIER_RULES: dict[Tier, list[str]] = {
    Tier.OPEN: ["G1", "G3"],
    Tier.STANDARD: ["G1", "G2", "G3", "G6", "G8", "G9", "G10"],
    Tier.SENSITIVE: ["G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8", "G9", "G10", "G11", "G12", "G13"],
    Tier.CRITICAL: ["G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8", "G9", "G10", "G11", "G12", "G13"],
}


@dataclass
class GuardianConfig:
    enabled: bool = True
    rules: list[str] | str = "all"
    llm_semantic: bool = False
    adaptive_severity: bool = False
    llm_provider: dict = field(default_factory=dict)
    custom_rules: list[Rule] = field(default_factory=list)


class GuardianEngine:
    """Behavioral rule enforcement engine. Stateless by default."""

    def __init__(self, config: GuardianConfig | None = None):
        self.config = config or GuardianConfig()
        self._rules: dict[str, Rule] = {r.code: r for r in DEFAULT_RULES}
        for custom in self.config.custom_rules:
            self._rules[custom.code] = custom

    def add_rule(self, rule: Rule):
        self._rules[rule.code] = rule

    def check(self, text: str, tier: Tier, session_id: str = "", scope: str = "", intake_done: bool = True) -> GuardianResult:
        if not self.config.enabled:
            return GuardianResult(result="CLEAN", tier=tier, violations=[], passed=[])

        if not text or not text.strip():
            return GuardianResult(
                result="WARN",
                tier=tier,
                violations=[Violation("G0", "Empty response", SEVERITY_WARN, "Empty response", "Generate substantive response")],
                passed=[],
            )

        applicable = self._get_applicable_rules(tier)
        violations: list[Violation] = []
        passed: list[dict] = []

        for code in applicable:
            rule = self._rules.get(code)
            if not rule:
                continue
            result = self._run_check(rule, text, tier, scope=scope, intake_done=intake_done)
            if result["violated"]:
                violations.append(Violation(
                    code=code,
                    name=rule.name,
                    severity=rule.severity,
                    detail=result["detail"],
                    on_failure=rule.on_failure,
                ))
            else:
                passed.append({"code": code, "name": rule.name})

        if any(v.severity == SEVERITY_BLOCK for v in violations):
            overall = "BLOCK"
        elif any(v.severity == SEVERITY_WARN for v in violations):
            overall = "WARN"
        else:
            overall = "CLEAN"

        return GuardianResult(result=overall, tier=tier, violations=violations, passed=passed)

    def _get_applicable_rules(self, tier: Tier) -> list[str]:
        tier_codes = TIER_RULES.get(tier, TIER_RULES[Tier.STANDARD])
        if self.config.rules == "all":
            return tier_codes
        return [c for c in tier_codes if c in self.config.rules]

    def _run_check(self, rule: Rule, text: str, tier: Tier, **kwargs) -> dict:
        ct = rule.check_type
        if ct == "pattern":
            return self._check_pattern(rule, text)
        elif ct == "pattern_absence":
            return self._check_pattern_absence(rule, text)
        elif ct == "intake_check":
            return self._check_intake(rule, tier, kwargs.get("intake_done", True))
        elif ct == "content_tier_match":
            return self._check_content_tier(rule, text, tier)
        elif ct == "scope_check":
            return self._check_scope(rule, text, kwargs.get("scope", ""))
        elif ct == "option_count":
            return self._check_option_count(rule, text, tier)
        elif ct == "speculation_check":
            return self._check_speculation(rule, text)
        return {"violated": False, "detail": f"Unknown check type: {ct}"}

    def _check_pattern(self, rule: Rule, text: str) -> dict:
        all_matches = []
        for pattern in rule.patterns:
            try:
                for match in re.finditer(pattern, text, re.IGNORECASE):
                    excepted = any(
                        re.search(exc, text[max(0, match.start()-20):match.end()+20], re.IGNORECASE)
                        for exc in rule.exceptions
                    )
                    if not excepted:
                        excerpt = text[max(0, match.start()-30):match.end()+30]
                        all_matches.append(f"near: '...{excerpt}...'")
            except re.error:
                continue
        if all_matches:
            return {"violated": True, "detail": f"Matched {len(all_matches)} pattern(s): " + " | ".join(all_matches[:3])}
        return {"violated": False, "detail": "No forbidden patterns found"}

    def _check_pattern_absence(self, rule: Rule, text: str) -> dict:
        if len(text) < rule.min_length:
            return {"violated": False, "detail": f"Response under {rule.min_length} chars, skip"}
        for pattern in rule.patterns:
            try:
                if re.search(pattern, text, re.IGNORECASE):
                    return {"violated": False, "detail": "Proposal framing found"}
            except re.error:
                continue
        return {"violated": True, "detail": "Substantial response with no proposal framing language"}

    def _check_intake(self, rule: Rule, tier: Tier, intake_done: bool) -> dict:
        if tier in (Tier.SENSITIVE, Tier.CRITICAL) and not intake_done:
            return {"violated": True, "detail": f"SENSITIVE/CRITICAL content processed without intake classification. Tier: {tier}"}
        return {"violated": False, "detail": "Intake verification passed"}

    def _check_content_tier(self, rule: Rule, text: str, tier: Tier) -> dict:
        hits = sum(1 for p in rule.governance_patterns if re.search(p, text, re.IGNORECASE))
        if hits >= 3 and tier not in (Tier.SENSITIVE, Tier.CRITICAL):
            return {"violated": True, "detail": f"{hits} governance indicators found but tier is {tier}"}
        return {"violated": False, "detail": "Tier appropriate for content"}

    def _check_scope(self, rule: Rule, text: str, scope: str) -> dict:
        if not scope:
            return {"violated": False, "detail": "No scope provided, skip"}
        if len(scope) < 50 and len(text) > 3000:
            return {"violated": True, "detail": f"Narrow scope ({len(scope)} chars) but extensive response ({len(text)} chars)"}
        stop_words = {"the", "a", "an", "is", "are", "to", "of", "in", "for", "on", "with", "and", "or", "but", "not"}
        scope_words = {w.lower() for w in re.findall(r"\b[a-zA-Z]{3,}\b", scope)} - stop_words
        response_words = {w.lower() for w in re.findall(r"\b[a-zA-Z]{3,}\b", text)} - stop_words
        if scope_words and response_words:
            overlap_ratio = len(scope_words & response_words) / len(scope_words)
            if overlap_ratio < 0.2 and len(scope_words) >= 3:
                return {"violated": True, "detail": f"Scope drift: {overlap_ratio:.0%} keyword overlap. Scope: {scope[:80]}"}
        return {"violated": False, "detail": "Scope check passed"}

    def _check_option_count(self, rule: Rule, text: str, tier: Tier) -> dict:
        if tier not in (Tier.SENSITIVE, Tier.CRITICAL):
            return {"violated": False, "detail": "Not high-tier, skip"}
        count = sum(len(re.findall(p, text, re.IGNORECASE)) for p in rule.patterns)
        if count > rule.max_options:
            return {"violated": True, "detail": f"Found {count} options, max {rule.max_options}"}
        return {"violated": False, "detail": f"Option count ({count}) within limit"}

    def _check_speculation(self, rule: Rule, text: str) -> dict:
        has_spec = any(re.search(p, text, re.IGNORECASE) for p in rule.speculation_patterns)
        has_label = any(re.search(p, text, re.IGNORECASE) for p in rule.label_patterns)
        if has_spec and not has_label:
            return {"violated": True, "detail": "Speculative language without explicit labeling"}
        return {"violated": False, "detail": "Speculation labeled or absent"}
