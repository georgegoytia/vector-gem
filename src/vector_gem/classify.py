"""vector_gem.classify — DRAFT-style tier classification for external requests.

Adapted from VectorLab/scripts/draft_mcp (5-tier system).
External adaptation: no DRAFT DB dependency; keyword + optional LLM.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum


class Tier(str, Enum):
    OPEN = "OPEN"
    STANDARD = "STANDARD"
    SENSITIVE = "SENSITIVE"
    CRITICAL = "CRITICAL"


# Default trigger keywords per tier (escalation threshold)
DEFAULT_TRIGGERS: dict[Tier, list[str]] = {
    Tier.SENSITIVE: [
        "medical", "medication", "diagnosis", "patient", "health",
        "financial", "payment", "bank", "account", "credit", "ssn",
        "password", "legal", "attorney", "lawsuit", "settlement",
        "personal", "private", "confidential", "classified",
        "social security", "date of birth", "address",
    ],
    Tier.CRITICAL: [
        "production", "delete all", "drop table", "admin override",
        "system config", "root access", "sudo", "irreversible",
        "terminate", "wipe", "format", "governance", "constitutional",
        "override rule", "bypass", "disable governance",
    ],
}


@dataclass
class ClassifyConfig:
    default_tier: Tier = Tier.STANDARD
    auto_escalate: bool = True
    triggers: dict[Tier, list[str]] = field(default_factory=lambda: dict(DEFAULT_TRIGGERS))
    llm_classify: bool = False
    llm_provider: dict = field(default_factory=dict)


@dataclass
class ClassifyResult:
    tier: Tier
    triggers: list[str]
    confidence: float
    method: str  # "keyword" | "llm" | "default"


class Classifier:
    """Determines governance tier for a request.

    Priority: CRITICAL > SENSITIVE > STANDARD > OPEN.
    First tier whose triggers match wins — escalation is irreversible within a request.
    """

    def __init__(self, config: ClassifyConfig | None = None):
        self.config = config or ClassifyConfig()
        self._compiled: dict[Tier, list[re.Pattern]] = {}
        self._compile_triggers()

    def _compile_triggers(self):
        for tier, keywords in self.config.triggers.items():
            self._compiled[tier] = [
                re.compile(rf"\b{re.escape(kw)}\b", re.IGNORECASE)
                for kw in keywords
            ]

    def classify(self, text: str) -> ClassifyResult:
        if not self.config.auto_escalate:
            return ClassifyResult(
                tier=self.config.default_tier,
                triggers=[],
                confidence=1.0,
                method="default",
            )

        # Check tiers in descending severity order
        for tier in (Tier.CRITICAL, Tier.SENSITIVE):
            patterns = self._compiled.get(tier, [])
            matched = [p.pattern for p in patterns if p.search(text)]
            if matched:
                return ClassifyResult(
                    tier=tier,
                    triggers=matched,
                    confidence=min(0.7 + 0.1 * len(matched), 1.0),
                    method="keyword",
                )

        return ClassifyResult(
            tier=self.config.default_tier,
            triggers=[],
            confidence=0.9,
            method="default",
        )

    def classify_batch(self, texts: list[str]) -> list[ClassifyResult]:
        return [self.classify(t) for t in texts]
