"""vector_gem.ui — Gem widget Python bindings.

Generates configuration for the @vector/gem-widget React component.
Also produces standalone HTML badge snippets for non-React apps.
"""

from __future__ import annotations

from dataclasses import dataclass, field


# Badge color logic mirrors GovMCP trust tier visual language
_TIER_COLORS = {
    "OPEN":      "green",
    "STANDARD":  "blue",
    "SENSITIVE": "yellow",
    "CRITICAL":  "orange",
}

_RESULT_COLORS = {
    "BLOCK": "red",
    "WARN":  "yellow",
    "CLEAN": None,  # Use tier color
}

_TIER_LABELS = {
    "OPEN":      "Open",
    "STANDARD":  "Gem Governed",
    "SENSITIVE":  "Sensitive • Governed",
    "CRITICAL":  "Critical • Review Required",
}


@dataclass
class UIConfig:
    widget: bool = True
    position: str = "bottom-right"     # bottom-right | bottom-left | inline
    compact: bool = False               # True = icon only, no label
    show_violations: bool = True
    theme: str = "light"               # light | dark


@dataclass
class BadgeConfig:
    color: str
    tier: str
    result: str
    label: str
    violation_count: int
    violations: list[dict]
    position: str
    compact: bool
    theme: str
    show_violations: bool


class GemWidget:
    """Generates badge configuration for the Gem UI widget."""

    def __init__(self, config: UIConfig | None = None):
        self.config = config or UIConfig()

    def badge(self, result) -> BadgeConfig:
        """Build badge config from a GemResult."""
        tier = result.tier if isinstance(result.tier, str) else result.tier.value
        res = result.violations  # list of Violation
        guardian_result = "BLOCK" if any(getattr(v, "severity", "") == "BLOCK" for v in res) else \
                          "WARN" if res else "CLEAN"

        color = _RESULT_COLORS.get(guardian_result) or _TIER_COLORS.get(tier, "blue")
        label = _TIER_LABELS.get(tier, "Gem Governed")
        if guardian_result == "BLOCK":
            label = "Blocked • Governance"
        elif guardian_result == "WARN" and not self.config.compact:
            label = f"{label} • {len(res)} Warning{'s' if len(res) != 1 else ''}"

        violations_serialized = [
            {"code": getattr(v, "code", ""), "name": getattr(v, "name", ""), "severity": getattr(v, "severity", "")}
            for v in res
        ]

        return BadgeConfig(
            color=color,
            tier=tier,
            result=guardian_result,
            label=label,
            violation_count=len(res),
            violations=violations_serialized,
            position=self.config.position,
            compact=self.config.compact,
            theme=self.config.theme,
            show_violations=self.config.show_violations,
        )

    def render_json(self, result) -> dict:
        """Serialize badge config for passing to the React component via JSON."""
        b = self.badge(result)
        return {
            "color": b.color,
            "tier": b.tier,
            "result": b.result,
            "label": b.label,
            "violationCount": b.violation_count,
            "violations": b.violations,
            "position": b.position,
            "compact": b.compact,
            "theme": b.theme,
            "showViolations": b.show_violations,
        }

    def render_html(self, result) -> str:
        """Render a standalone HTML badge snippet (no React dependency)."""
        b = self.badge(result)
        colors = {
            "green": ("#d1fae5", "#065f46"),
            "blue":  ("#dbeafe", "#1e40af"),
            "yellow": ("#fef3c7", "#92400e"),
            "orange": ("#ffedd5", "#9a3412"),
            "red":   ("#fee2e2", "#991b1b"),
        }
        bg, fg = colors.get(b.color, ("#f3f4f6", "#374151"))
        gem_icon = "◆"
        violations_html = ""
        if b.show_violations and b.violations and not b.compact:
            items = "".join(
                f'<li style="margin:2px 0;font-size:11px">{v["code"]}: {v["name"]}</li>'
                for v in b.violations[:5]
            )
            violations_html = f'<ul style="margin:4px 0 0 0;padding-left:16px;list-style:disc">{items}</ul>'
        label_html = "" if b.compact else f'<span style="margin-left:4px;font-weight:500">{b.label}</span>'
        return (
            f'<div class="gem-badge gem-{b.color}" '
            f'style="display:inline-flex;align-items:center;padding:4px 10px;'
            f'border-radius:9999px;background:{bg};color:{fg};font-size:13px;'
            f'font-family:system-ui,sans-serif;cursor:default;user-select:none">'
            f'{gem_icon}{label_html}'
            f'</div>'
            f'{violations_html}'
        )

    def render_react_props(self, result) -> str:
        """Render JSX props string for embedding in React code."""
        import json
        config = self.render_json(result)
        props = " ".join(
            f'{k}={{{json.dumps(v)}}}'
            for k, v in config.items()
        )
        return f"<GemBadge {props} />"
