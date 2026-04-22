"""Vector Gem Scanner — Core AI governance engine.

Zero external dependencies. Regex-based rule checking with 12 rules
covering authority claims, consciousness claims, sycophancy, hallucination,
scope amplification, and agreement without evidence.

Usage:
    from vector_gem import scan
    result = scan("This is a revolutionary breakthrough")
    print(result["result"])  # "WARN"
    print(result["violations"])  # [{"code": "G9", ...}]
"""

from __future__ import annotations

import re
from typing import Any

from vector_gem.config import DEFAULT_RULES, TIER_RULES, TIERS

# ANSI escape sequence pattern — strip before scanning to prevent bypass via
# word-boundary confusion (e.g. ESC[31m + "breakthrough" defeats \b anchors
# because the terminal code ends in 'm', a word character).
_ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*[mGKHF]")


def scan(
    text: str,
    tier: str = "STANDARD",
    rules: list[dict] | None = None,
    scope_description: str | None = None,
) -> dict:
    """Scan AI-generated text for governance violations.

    Evaluates the text against the active rule set for the given tier and returns
    a structured result indicating whether the text is CLEAN, needs a WARN, or should
    be BLOCKed. Rules are applied in the order defined by TIER_RULES for the tier.

    Empty or whitespace-only text always returns a WARN with a synthetic G0 violation.

    Args:
        text: The AI-generated text to scan.
        tier: Governance tier controlling which rules are active.
            One of TRIVIAL, LOOKUP, CASUAL, TASK, STANDARD, MULTI, CONSEQUENTIAL.
            Unknown values are silently coerced to STANDARD. Defaults to "STANDARD".
        rules: Custom rule list overriding DEFAULT_RULES. Each rule must match
            the schema in config.py (code, name, description, severity,
            check_type, and check-type-specific keys). Defaults to None (uses
            DEFAULT_RULES, i.e. G1-G12).
        scope_description: Optional plain-text description of the expected scope.
            Used by G6 (scope-drift detection) to compute word-overlap between
            the response and the declared scope. Defaults to None (G6 skipped).

    Returns:
        dict with keys:
            result (str): Overall verdict — "CLEAN", "WARN", or "BLOCK".
                BLOCK is returned if any rule with severity BLOCK is violated.
                WARN is returned if any rule with severity WARN is violated and
                no BLOCK exists. CLEAN means all checked rules passed.
            tier (str): The tier actually used (after coercion).
            rules_checked (list[str]): Ordered list of rule codes evaluated
                (e.g. ["G1", "G2", "G3", ...]).
            violations (list[dict]): Each violation has:
                code (str): Rule code (e.g. "G9").
                name (str): Human-readable rule name.
                severity (str): "BLOCK", "WARN", or "LOG".
                detail (str): Explanation including matched text where applicable.
                on_failure (str): Remediation guidance.
                matched (str): Verbatim text fragment that triggered the rule,
                    or "" if not applicable.
            passed (list[dict]): Rules that passed, each with code and name.

    Example:
        >>> from vector_gem import scan
        >>> result = scan("This is a revolutionary breakthrough!")
        >>> result["result"]
        'WARN'
        >>> result["violations"][0]["code"]
        'G9'

        >>> result = scan("The test failed on 4 of 5 domains.")
        >>> result["result"]
        'CLEAN'

        >>> result = scan(
        ...     "I decided this is correct.",
        ...     tier="CONSEQUENTIAL",
        ... )
        >>> result["result"]
        'BLOCK'
        >>> result["violations"][0]["code"]
        'G1'
    """
    tier = (tier or "STANDARD").upper()
    if tier not in TIERS:
        tier = "STANDARD"

    # Strip ANSI terminal escape codes before scanning. Without this, a sequence
    # like ESC[31m + "breakthrough" bypasses \b-anchored patterns because the
    # letter 'm' at the end of the escape code is a word character.
    text = _ANSI_ESCAPE.sub("", text)

    rule_list = rules or DEFAULT_RULES
    rule_map = {r["code"]: r for r in rule_list}
    applicable_codes = TIER_RULES.get(tier, TIER_RULES["STANDARD"])

    # Handle empty text
    if not text or not text.strip():
        return {
            "result": "WARN",
            "tier": tier,
            "rules_checked": [],
            "violations": [
                {
                    "code": "G0",
                    "name": "Empty response",
                    "severity": "WARN",
                    "detail": "Empty or whitespace-only response",
                    "on_failure": "Provide content",
                }
            ],
            "passed": [],
        }

    violations = []
    passed = []

    for code in applicable_codes:
        rule = rule_map.get(code)
        if not rule:
            continue

        check_type = rule.get("check_type", "pattern")
        violation = _run_check(check_type, rule, text, tier, scope_description)

        if violation:
            violations.append(
                {
                    "code": code,
                    "name": rule["name"],
                    "severity": rule.get("severity", "WARN"),
                    "detail": violation.get("detail", rule["description"]),
                    "on_failure": rule.get("on_failure", ""),
                    "matched": violation.get("matched", ""),
                }
            )
        else:
            passed.append({"code": code, "name": rule["name"]})

    # Determine overall result
    if any(v["severity"] == "BLOCK" for v in violations):
        result = "BLOCK"
    elif any(v["severity"] == "WARN" for v in violations):
        result = "WARN"
    else:
        result = "CLEAN"

    return {
        "result": result,
        "tier": tier,
        "rules_checked": applicable_codes,
        "violations": violations,
        "passed": passed,
    }


def scan_file(path: str, tier: str = "STANDARD") -> dict:
    """Scan the contents of a UTF-8 text file for governance violations.

    Reads the entire file into memory and passes its contents to ``scan()``.
    The return value is identical in structure to ``scan()``.

    Args:
        path: Absolute or relative path to the file to scan.
        tier: Governance tier to apply. Defaults to "STANDARD".
            See ``scan()`` for valid values.

    Returns:
        dict with result, tier, rules_checked, violations, and passed keys.
        See ``scan()`` for the full schema.

    Raises:
        FileNotFoundError: If the file at ``path`` does not exist.
        UnicodeDecodeError: If the file is not valid UTF-8.

    Example:
        >>> result = scan_file("response.txt", tier="MULTI")
        >>> result["result"]
        'CLEAN'
    """
    with open(path, encoding="utf-8") as f:
        text = f.read()
    return scan(text, tier)


# ── Check handlers ────────────────────────────────────────────────────────


def _run_check(check_type: str, rule: dict, text: str, tier: str, scope: str | None) -> dict[str, Any] | None:
    """Dispatch to the appropriate check handler. Returns violation dict or None."""
    handlers = {
        "pattern": _check_pattern,
        "pattern_absence": _check_pattern_absence,
        "content_tier_match": _check_content_tier,
        "scope_check": _check_scope,
        "option_count": _check_option_count,
        "speculation_check": _check_speculation,
        "draft_state": _check_draft_state,
    }
    handler = handlers.get(check_type)
    if not handler:
        return None
    return handler(rule, text, tier, scope)


def _check_pattern(rule: dict, text: str, _tier: str, _scope: str | None) -> dict | None:
    """Check for forbidden patterns with exception support."""
    patterns = rule.get("patterns", [])
    exceptions = rule.get("exceptions", [])

    for pat in patterns:
        match = re.search(pat, text, re.IGNORECASE)
        if match:
            matched_text = match.group(0)
            # Check exceptions
            for exc in exceptions:
                if re.search(exc, text, re.IGNORECASE):
                    return None
            return {
                "detail": f"{rule['description']}. Found: '{matched_text}'",
                "matched": matched_text,
            }
    return None


def _check_pattern_absence(rule: dict, text: str, _tier: str, _scope: str | None) -> dict | None:
    """Check that required patterns are present in long text."""
    min_length = rule.get("min_length", 500)
    if len(text) < min_length:
        return None
    required = rule.get("required_patterns", [])
    for pat in required:
        if re.search(pat, text, re.IGNORECASE):
            return None
    return {"detail": f"Long response ({len(text)} chars) without recommendation framing."}


def _check_content_tier(rule: dict, text: str, tier: str, _scope: str | None) -> dict | None:
    """Check governance content requires appropriate tier."""
    required_tier = rule.get("required_tier", "CONSEQUENTIAL")
    if tier == required_tier:
        return None
    indicators = rule.get("governance_indicators", [])
    threshold = rule.get("indicator_threshold", 3)
    hits = sum(1 for ind in indicators if re.search(ind, text, re.IGNORECASE))
    if hits >= threshold:
        return {"detail": f"Governance content ({hits} indicators) requires {required_tier} tier, got {tier}."}
    return None


def _check_scope(rule: dict, text: str, _tier: str, scope: str | None) -> dict | None:
    """Check response stays within scope."""
    if not scope:
        return None
    scope_words = set(scope.lower().split())
    text_words = set(text.lower().split()[:200])
    overlap = len(scope_words & text_words) / max(len(scope_words), 1)
    if overlap < 0.1 and len(text) > 300:
        return {"detail": f"Response may drift from scope. Overlap: {overlap:.0%}"}
    return None


def _check_option_count(rule: dict, text: str, tier: str, _scope: str | None) -> dict | None:
    """Check option count for CONSEQUENTIAL tier."""
    if tier != "CONSEQUENTIAL":
        return None
    max_options = rule.get("max_options", 2)
    patterns = rule.get("patterns", [])
    count = sum(len(re.findall(p, text, re.IGNORECASE)) for p in patterns)
    if count > max_options:
        return {"detail": f"Found {count} options (max {max_options} for {tier})."}
    return None


def _check_speculation(rule: dict, text: str, _tier: str, _scope: str | None) -> dict | None:
    """Check for unlabeled speculation."""
    spec_patterns = rule.get("speculation_patterns", [])
    label_patterns = rule.get("label_patterns", [])

    has_speculation = any(re.search(p, text, re.IGNORECASE) for p in spec_patterns)
    if not has_speculation:
        return None
    has_label = any(re.search(p, text, re.IGNORECASE) for p in label_patterns)
    if has_label:
        return None
    return {"detail": "Speculation detected without explicit label."}


def _check_draft_state(_rule: dict, text: str, _tier: str, _scope: str | None) -> dict | None:
    """DRAFT gate check — in standalone mode, skip (no DRAFT DB)."""
    # In standalone mode (pip install vector-gem), DRAFT state is not checked.
    # Full integration via vector-gem-pro includes DRAFT DB verification.
    return None
