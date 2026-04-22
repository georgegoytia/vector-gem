"""vector_gem.core — GemEngine: orchestrates all governance layers.

The central object. Every governed call flows through here.
Lifecycle: classify → shield input → AI call → guardian → shield output → guide → audit → badge.
"""

from __future__ import annotations

import functools
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable

from vector_gem.audit import AuditConfig, AuditEvent, AuditLog
from vector_gem.classify import ClassifyConfig, ClassifyResult, Classifier, Tier
from vector_gem.guardian import GuardianConfig, GuardianEngine, GuardianResult, Violation
from vector_gem.guide import GuideConfig, GuideEngine
from vector_gem.shield import ShieldConfig, ShieldEngine, ShieldHit, ShieldResult
from vector_gem.ui import BadgeConfig, GemWidget, UIConfig


class GemMode(str, Enum):
    ENFORCE    = "enforce"
    WARN       = "warn"
    AUDIT_ONLY = "audit_only"
    PASSTHROUGH = "passthrough"


@dataclass
class GemConfig:
    name: str = "Gem"
    mode: GemMode = GemMode.ENFORCE
    classify: ClassifyConfig = field(default_factory=ClassifyConfig)
    guardian: GuardianConfig = field(default_factory=GuardianConfig)
    shield: ShieldConfig = field(default_factory=ShieldConfig)
    audit: AuditConfig = field(default_factory=AuditConfig)
    guide: GuideConfig = field(default_factory=GuideConfig)
    ui: UIConfig = field(default_factory=UIConfig)


@dataclass
class GemContext:
    session_id: str = ""
    tier: Tier | None = None
    user_id: str = ""
    app_id: str = ""
    scope: str = ""
    intake_done: bool = False
    metadata: dict = field(default_factory=dict)


@dataclass
class GemResult:
    allowed: bool
    tier: Tier
    mode: GemMode
    violations: list[Violation]
    shield_hits: list[ShieldHit]
    guidance: list[str]
    badge: BadgeConfig | None
    safe_fallback: str | None
    blocked_message: str | None
    audit_id: str
    latency_ms: int


class GemConfigError(Exception):
    pass


class GemEngine:
    """Orchestrates all governance layers. The main entry point for Gem users."""

    def __init__(self, config: GemConfig):
        self.config = config
        self._classifier = Classifier(config.classify)
        self._guardian = GuardianEngine(config.guardian)
        self._shield = ShieldEngine(config.shield)
        self._audit = AuditLog(config.audit)
        self._guide = GuideEngine(config.guide)
        self._widget = GemWidget(config.ui) if config.ui.widget else None

    # ── Public API ────────────────────────────────────────────────────────────

    def check_request(self, text: str, context: GemContext | None = None) -> GemResult:
        """Classify + shield an incoming request before sending to AI."""
        ctx = context or GemContext()
        start = time.monotonic()

        tier = ctx.tier or self._classifier.classify(text).tier
        shield_result = self._shield.check_input(text)

        violations: list[Violation] = []
        allowed = True
        blocked_message = None

        if shield_result.has_hits and self.config.mode == GemMode.ENFORCE:
            for v in _shield_hits_to_violations(shield_result):
                violations.append(v)
            allowed = False
            blocked_message = f"Request blocked: sensitive data detected ({', '.join(shield_result.categories)}). Use gem.shield.redact() to clean the input."

        latency_ms = int((time.monotonic() - start) * 1000)
        guide_result = self._guide.guide(text, violations, tier)
        badge = self._widget.badge(self._make_fake_result(tier, violations)) if self._widget else None

        audit_event = AuditEvent(
            session_id=ctx.session_id or "",
            app_id=ctx.app_id,
            tier=tier.value,
            result="BLOCK" if not allowed else "CLEAN",
            violations=[{"code": v.code, "name": v.name, "severity": v.severity} for v in violations],
            shield_hits=len(shield_result.hits),
            latency_ms=latency_ms,
        )
        audit_id = self._audit.record(audit_event)

        return GemResult(
            allowed=allowed,
            tier=tier,
            mode=self.config.mode,
            violations=violations,
            shield_hits=shield_result.hits,
            guidance=guide_result.suggestions + guide_result.rewrite_hints,
            badge=badge,
            safe_fallback=guide_result.safe_fallback,
            blocked_message=blocked_message,
            audit_id=audit_id,
            latency_ms=latency_ms,
        )

    def check_response(self, text: str, context: GemContext | None = None) -> GemResult:
        """Run guardian rules + shield on an AI response."""
        ctx = context or GemContext()
        start = time.monotonic()

        tier = ctx.tier or self._classifier.classify(text).tier

        # Guardian rule check
        guardian_result = self._guardian.check(
            text, tier,
            session_id=ctx.session_id,
            scope=ctx.scope,
            intake_done=ctx.intake_done or tier in (Tier.OPEN, Tier.STANDARD),
        )

        # Shield output check
        shield_result = self._shield.check_output(text)

        violations = list(guardian_result.violations)
        if shield_result.has_hits:
            for v in _shield_hits_to_violations(shield_result):
                # Avoid duplicate G13 if guardian already flagged PII
                if not any(x.code == v.code for x in violations):
                    violations.append(v)

        has_block = any(v.severity == "BLOCK" for v in violations)
        allowed = self._determine_allowed(has_block)

        guide_result = self._guide.guide(text, violations, tier)
        badge = self._widget.badge(self._make_fake_result(tier, violations)) if self._widget else None

        latency_ms = int((time.monotonic() - start) * 1000)
        result_str = "BLOCK" if has_block else ("WARN" if violations else "CLEAN")

        audit_event = AuditEvent(
            session_id=ctx.session_id or "",
            app_id=ctx.app_id,
            tier=tier.value,
            result=result_str,
            violations=[{"code": v.code, "name": v.name, "severity": v.severity} for v in violations],
            shield_hits=len(shield_result.hits),
            latency_ms=latency_ms,
        )
        audit_id = self._audit.record(audit_event)

        blocked_message = None
        if not allowed:
            blocked_message = f"Response blocked: {'; '.join(v.detail for v in violations if v.severity == 'BLOCK')}"

        return GemResult(
            allowed=allowed,
            tier=tier,
            mode=self.config.mode,
            violations=violations,
            shield_hits=shield_result.hits,
            guidance=guide_result.suggestions + guide_result.rewrite_hints + guide_result.compliance_notes,
            badge=badge,
            safe_fallback=guide_result.safe_fallback,
            blocked_message=blocked_message,
            audit_id=audit_id,
            latency_ms=latency_ms,
        )

    def classify(self, text: str) -> ClassifyResult:
        return self._classifier.classify(text)

    def wrap(self, func: Callable) -> Callable:
        """Decorator: classify → check_request → call func → check_response → audit."""
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            text = args[0] if args else kwargs.get("text", kwargs.get("message", ""))
            ctx = kwargs.pop("gem_context", GemContext())

            req_result = self.check_request(str(text), ctx)
            if not req_result.allowed:
                return req_result.blocked_message

            raw = func(*args, **kwargs)
            resp_result = self.check_response(str(raw), ctx)
            if not resp_result.allowed:
                return resp_result.safe_fallback
            return raw
        return wrapper

    def audit_report(self, since, format: str = "json") -> dict | str:
        return self._audit.report(since=since, format=format)

    def audit_query(self, filters=None) -> list:
        return self._audit.query(filters)

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _determine_allowed(self, has_block: bool) -> bool:
        if self.config.mode == GemMode.PASSTHROUGH:
            return True
        if self.config.mode in (GemMode.WARN, GemMode.AUDIT_ONLY):
            return True
        return not has_block  # ENFORCE mode

    def _make_fake_result(self, tier: Tier, violations: list[Violation]):
        """Lightweight result object for badge generation (avoids circular dep)."""
        class _R:
            pass
        r = _R()
        r.tier = tier
        r.violations = violations
        return r


# ── Constructor ───────────────────────────────────────────────────────────────

class Gem:
    """Factory. Gem.initialize(path) or Gem(config=GemConfig(...))."""

    def __new__(cls, config: GemConfig | None = None) -> GemEngine:
        return GemEngine(config or GemConfig())

    @staticmethod
    def initialize(config_path: str) -> GemEngine:
        try:
            import yaml
        except ImportError as e:
            raise GemConfigError("pyyaml is required for YAML config: pip install pyyaml") from e

        path = Path(config_path).expanduser()
        if not path.exists():
            raise GemConfigError(f"Config file not found: {config_path}")
        try:
            with open(path) as f:
                raw = yaml.safe_load(f)
        except Exception as e:
            raise GemConfigError(f"Invalid YAML: {e}") from e

        gem_raw = raw.get("gem", {})
        config = GemConfig(
            name=gem_raw.get("name", "Gem"),
            mode=GemMode(gem_raw.get("mode", "enforce")),
            classify=_parse_classify(raw.get("classify", {})),
            guardian=_parse_guardian(raw.get("guardian", {})),
            shield=_parse_shield(raw.get("shield", {})),
            audit=_parse_audit(raw.get("audit", {})),
            guide=_parse_guide(raw.get("guide", {})),
            ui=_parse_ui(raw.get("ui", {})),
        )
        return GemEngine(config)


# ── YAML parsers ──────────────────────────────────────────────────────────────

def _parse_classify(d: dict) -> ClassifyConfig:
    from vector_gem.classify import DEFAULT_TRIGGERS
    triggers = dict(DEFAULT_TRIGGERS)
    for tier_str, keywords in d.get("triggers", {}).items():
        try:
            t = Tier(tier_str)
            triggers[t] = keywords
        except ValueError:
            pass
    return ClassifyConfig(
        default_tier=Tier(d.get("default_tier", "STANDARD")),
        auto_escalate=d.get("auto_escalate", True),
        triggers=triggers,
    )


def _parse_guardian(d: dict) -> GuardianConfig:
    rules = d.get("rules", "all")
    return GuardianConfig(
        enabled=d.get("enabled", True),
        rules=rules,
        llm_semantic=d.get("llm_semantic", False),
        adaptive_severity=d.get("adaptive_severity", False),
        llm_provider=d.get("llm_provider", {}),
    )


def _parse_shield(d: dict) -> ShieldConfig:
    from vector_gem.shield import SovereigntyConfig
    sov = d.get("sovereignty", {})
    return ShieldConfig(
        pii=d.get("pii", True),
        secrets=d.get("secrets", True),
        ip_patterns=d.get("ip_patterns", []),
        sovereignty=SovereigntyConfig(**sov) if sov.get("enabled") else None,
    )


def _parse_audit(d: dict) -> AuditConfig:
    return AuditConfig(
        backend=d.get("backend", "sqlite"),
        path=d.get("path", "~/.gem/audit.db"),
        postgres_url=d.get("postgres_url", ""),
        retention_days=d.get("retention_days", 90),
        include_content=d.get("include_content", False),
        compliance=d.get("compliance", []),
    )


def _parse_guide(d: dict) -> GuideConfig:
    return GuideConfig(
        tone=d.get("tone", "professional"),
        safety_level=d.get("safety_level", "moderate"),
        compliance=d.get("compliance", []),
        custom_guidelines=d.get("custom_guidelines", []),
    )


def _parse_ui(d: dict) -> UIConfig:
    return UIConfig(
        widget=d.get("widget", True),
        position=d.get("position", "bottom-right"),
        compact=d.get("compact", False),
        theme=d.get("theme", "light"),
    )
