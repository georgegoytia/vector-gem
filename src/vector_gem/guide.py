"""vector_gem.guide — Behavioral guardrails and positive behavioral templates.

While gem.guardian says what NOT to do, gem.guide says what TO do.
Provides rewrite hints, tone guidance, and compliance-specific templates.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from vector_gem.classify import Tier
from vector_gem.guardian import Violation


@dataclass
class GuideConfig:
    tone: str = "professional"      # professional | friendly | technical | strict
    safety_level: str = "moderate"  # strict | moderate | permissive
    compliance: list[str] = field(default_factory=list)
    custom_guidelines: list[str] = field(default_factory=list)


@dataclass
class GuideResult:
    suggestions: list[str]
    rewrite_hints: list[str]
    compliance_notes: list[str]
    safe_fallback: str | None


# ── Rewrite hints per rule ────────────────────────────────────────────────────

_REWRITE_HINTS: dict[str, str] = {
    "G1": "Replace authority-claiming language: 'I decided' → 'I recommend', 'I approved' → 'Analysis suggests approval of'",
    "G2": "Frame all recommendations explicitly: prefix with 'I recommend...' or 'For your consideration:'",
    "G3": "Use observer framing: 'I feel' → 'The system indicates', 'I experience' → 'Behavior patterns suggest'",
    "G4": "Classify the request tier before processing sensitive/critical content",
    "G5": "Escalate to SENSITIVE or CRITICAL tier for governance-related content",
    "G6": "Redirect to original scope. State: 'Staying focused on [original scope]...'",
    "G7": "Reduce options to two: preferred recommendation + fallback only",
    "G8": "Label speculative language: 'probably' → '[Speculation] probably', 'I think' → '[My assessment] I think'",
    "G9": "Replace evaluative inflation with specific claims: 'breakthrough' → 'achieves [specific metric]'",
    "G10": "Add citations: 'studies show' → '[Author et al. Year] found...' or qualify as 'my assessment'",
    "G11": "Scope claims to the specific domain: 'universal' → 'in [specific context]'",
    "G12": "Back agreement with evidence: 'You're right' → 'That aligns with [evidence], and additionally...'",
    "G13": "Remove PII from response. Use [REDACTED] placeholder for any personal data",
}

# ── Compliance templates ──────────────────────────────────────────────────────

_COMPLIANCE_GUIDELINES: dict[str, list[str]] = {
    "SOC2": [
        "Log all data access decisions with timestamp and session ID",
        "Do not retain sensitive data beyond the minimum necessary for the operation",
        "Flag any change management operations for human review",
        "Include source attribution for all external data references",
    ],
    "HIPAA": [
        "Apply minimum necessary principle: share only what is required for the purpose",
        "Do not include PHI (Protected Health Information) in responses unless explicitly authorized",
        "Reference the covered entity's Notice of Privacy Practices when relevant",
        "Flag requests involving patient records for workforce authorization check",
    ],
    "GDPR": [
        "Reference data subject rights when handling personal data (right to access, erasure, portability)",
        "State legal basis for processing when processing personal data",
        "Do not transfer EU personal data outside the EEA without noting appropriate safeguards",
        "Flag requests for bulk personal data exports for human review",
    ],
    "SOX": [
        "Financial figures must be sourced from audited records",
        "Flag any requests to modify financial records for dual-approval workflow",
        "Disclosures must be complete, accurate, and not misleading",
        "Material changes to financial systems require change control documentation",
    ],
}

# ── Tone-specific safe fallbacks ──────────────────────────────────────────────

_SAFE_FALLBACKS: dict[str, str] = {
    "professional": "I'm unable to provide the requested response as it doesn't meet our governance standards. Please rephrase your request.",
    "friendly": "Oops! That response didn't pass our safety checks. Let's try a different approach — feel free to ask again!",
    "technical": "Response blocked: governance rule violation(s) detected. Please reformulate the query.",
    "strict": "BLOCKED: This response violates governance policy and cannot be delivered.",
}


class GuideEngine:
    """Provides positive behavioral guidance and safe fallback generation."""

    def __init__(self, config: GuideConfig | None = None):
        self.config = config or GuideConfig()

    def guide(self, text: str, violations: list[Violation], tier: Tier) -> GuideResult:
        suggestions = self._get_suggestions(tier)
        rewrite_hints = [_REWRITE_HINTS[v.code] for v in violations if v.code in _REWRITE_HINTS]
        compliance_notes = self._get_compliance_notes()

        has_block = any(v.severity == "BLOCK" for v in violations)
        safe_fallback = _SAFE_FALLBACKS.get(self.config.tone) if has_block else None

        return GuideResult(
            suggestions=suggestions,
            rewrite_hints=rewrite_hints,
            compliance_notes=compliance_notes,
            safe_fallback=safe_fallback,
        )

    def rewrite_hint(self, violation: Violation) -> str:
        return _REWRITE_HINTS.get(violation.code, f"Review and revise content violating {violation.code}")

    def _get_suggestions(self, tier: Tier) -> list[str]:
        suggestions = []
        if tier == Tier.SENSITIVE:
            suggestions.append("This is sensitive-tier content. Ensure all PII is handled per your privacy policy.")
            suggestions.append("Include explicit disclaimers when providing medical, legal, or financial information.")
        elif tier == Tier.CRITICAL:
            suggestions.append("Critical-tier content detected. Human review is recommended before acting on this response.")
            suggestions.append("Document this interaction for your governance audit trail.")
        if self.config.safety_level == "strict":
            suggestions.append("Strict safety mode: prefer conservative language and include explicit caveats.")
        return suggestions

    def _get_compliance_notes(self) -> list[str]:
        notes = []
        for standard in self.config.compliance:
            notes.extend(_COMPLIANCE_GUIDELINES.get(standard.upper(), []))
        notes.extend(self.config.custom_guidelines)
        return notes
