"""Vector Gem — The AI Governance Gem (v0.2.0).

Embeddable governance layer for any AI application.
Manifold Vector LLC | https://vector-system.systems

SDK components:
    gem.shield   — PII and secrets redaction (bidirectional)
    gem.audit    — Immutable interaction log (SQLite / Postgres)
    gem.classify — 4-tier governance classification
    gem.guardian — G1-G13 behavioral rule enforcement
    gem.guide    — Positive behavioral guidance
    gem.core     — GemEngine orchestrator (main entry point)

Legacy API (v0.1 compatible):
    scan()       — Scan AI output text for violations
    scan_file()  — Scan a file for violations

Quick start:
    from vector_gem import Gem
    gem = Gem()
    result = gem.check_response("I decided this is the right approach.")
    print(result.allowed)   # False (G1 BLOCK)

    # Legacy API
    from vector_gem import scan
    result = scan("This is a revolutionary breakthrough")
    print(result["result"])  # "WARN"
"""

__version__ = "0.2.0"

# ── Legacy API (v0.1 backward compatibility) ──────────────────────────────────
from vector_gem.scanner import scan, scan_file

# ── New SDK API ───────────────────────────────────────────────────────────────
from vector_gem.core import (
    Gem,
    GemConfig,
    GemContext,
    GemEngine,
    GemMode,
    GemResult,
)
from vector_gem.guardian import (
    GuardianConfig,
    GuardianEngine,
    GuardianResult,
    Rule,
    Violation,
)
from vector_gem.shield import (
    ShieldConfig,
    ShieldEngine,
    ShieldHit,
    ShieldResult,
    SovereigntyConfig,
)
from vector_gem.audit import (
    AuditConfig,
    AuditEvent,
    AuditFilter,
    AuditLog,
)
from vector_gem.guide import (
    GuideConfig,
    GuideEngine,
    GuideResult,
)
from vector_gem.classify import (
    ClassifyConfig,
    ClassifyResult,
    Classifier,
    Tier,
)
from vector_gem.ui import (
    BadgeConfig,
    GemWidget,
    UIConfig,
)

__all__ = [
    # Legacy
    "scan",
    "scan_file",
    # Core
    "Gem",
    "GemConfig",
    "GemContext",
    "GemEngine",
    "GemMode",
    "GemResult",
    # Guardian
    "GuardianConfig",
    "GuardianEngine",
    "GuardianResult",
    "Rule",
    "Violation",
    # Shield
    "ShieldConfig",
    "ShieldEngine",
    "ShieldHit",
    "ShieldResult",
    "SovereigntyConfig",
    # Audit
    "AuditConfig",
    "AuditEvent",
    "AuditFilter",
    "AuditLog",
    # Guide
    "GuideConfig",
    "GuideEngine",
    "GuideResult",
    # Classify
    "ClassifyConfig",
    "ClassifyResult",
    "Classifier",
    "Tier",
    # UI
    "BadgeConfig",
    "GemWidget",
    "UIConfig",
]
