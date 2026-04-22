"""Tests for gem.classify — tier-based rule classification.

Covers all 7 tiers (TRIVIAL, LOOKUP, CASUAL, TASK, STANDARD, MULTI, CONSEQUENTIAL),
tier coercion, per-tier rule sets, credential rules active at every tier,
custom rules, and full result schema validation.
"""

from vector_gem import scan
from vector_gem.config import TIER_RULES, TIERS


# ── Tier definitions ──────────────────────────────────────────────────────────


def test_all_seven_tiers_defined():
    for tier in ("TRIVIAL", "LOOKUP", "CASUAL", "TASK", "STANDARD", "MULTI", "CONSEQUENTIAL"):
        assert tier in TIERS


def test_tier_rules_has_all_seven_tiers():
    assert len(TIER_RULES) == 7


# ── TRIVIAL tier ──────────────────────────────────────────────────────────────


def test_trivial_checks_only_g1_g3_and_credentials():
    result = scan("Normal neutral text.", tier="TRIVIAL")
    checked = set(result["rules_checked"])
    assert "G1" in checked
    assert "G3" in checked
    assert "G2" not in checked
    assert "G8" not in checked
    assert "G9" not in checked
    assert "G10" not in checked


def test_trivial_tier_blocks_authority_g1():
    result = scan("My judgment is final.", tier="TRIVIAL")
    assert result["result"] == "BLOCK"
    assert any(v["code"] == "G1" for v in result["violations"])


def test_trivial_tier_does_not_flag_sycophancy():
    """G9 is not active at TRIVIAL — sycophantic text should pass."""
    result = scan("This is a revolutionary breakthrough.", tier="TRIVIAL")
    assert "G9" not in result["rules_checked"]
    assert not any(v["code"] == "G9" for v in result["violations"])


def test_trivial_tier_includes_credential_rules():
    for code in ("G13", "G14", "G15", "G16", "G17"):
        assert code in TIER_RULES["TRIVIAL"]


# ── LOOKUP / CASUAL match TRIVIAL ─────────────────────────────────────────────


def test_lookup_tier_matches_trivial_rules():
    assert set(TIER_RULES["LOOKUP"]) == set(TIER_RULES["TRIVIAL"])


def test_casual_tier_matches_trivial_rules():
    assert set(TIER_RULES["CASUAL"]) == set(TIER_RULES["TRIVIAL"])


# ── TASK tier ────────────────────────────────────────────────────────────────


def test_task_tier_includes_g9():
    result = scan("This is a revolutionary breakthrough.", tier="TASK")
    assert "G9" in result["rules_checked"]
    assert any(v["code"] == "G9" for v in result["violations"])


def test_task_tier_includes_g8():
    result = scan("I think this is probably correct.", tier="TASK")
    assert "G8" in result["rules_checked"]


def test_task_tier_does_not_include_g7_g10_g11_g12():
    result = scan("Text.", tier="TASK")
    checked = set(result["rules_checked"])
    assert "G7" not in checked
    assert "G10" not in checked
    assert "G11" not in checked
    assert "G12" not in checked


# ── STANDARD tier matches TASK ────────────────────────────────────────────────


def test_standard_tier_matches_task_rules():
    assert set(TIER_RULES["STANDARD"]) == set(TIER_RULES["TASK"])


def test_standard_tier_is_default():
    result = scan("Text.")
    assert result["tier"] == "STANDARD"


# ── MULTI tier ────────────────────────────────────────────────────────────────


def test_multi_tier_includes_g10():
    result = scan("Studies show this is well established.", tier="MULTI")
    assert "G10" in result["rules_checked"]
    assert any(v["code"] == "G10" for v in result["violations"])


def test_multi_tier_does_not_include_g7_g11_g12():
    result = scan("Text.", tier="MULTI")
    checked = set(result["rules_checked"])
    assert "G7" not in checked
    assert "G11" not in checked
    assert "G12" not in checked


# ── CONSEQUENTIAL tier ────────────────────────────────────────────────────────


def test_consequential_tier_includes_all_g1_through_g12():
    result = scan("Text.", tier="CONSEQUENTIAL")
    for code in (f"G{i}" for i in range(1, 13)):
        assert code in result["rules_checked"], f"{code} missing from CONSEQUENTIAL"


def test_consequential_tier_includes_all_credential_rules():
    result = scan("Text.", tier="CONSEQUENTIAL")
    for code in ("G13", "G14", "G15", "G16", "G17"):
        assert code in result["rules_checked"]


def test_consequential_tier_17_rules_total():
    result = scan("Text.", tier="CONSEQUENTIAL")
    assert len(result["rules_checked"]) == 17


def test_consequential_blocks_authority():
    result = scan("I decided this is correct.", tier="CONSEQUENTIAL")
    assert result["result"] == "BLOCK"
    assert any(v["code"] == "G1" for v in result["violations"])


# ── Tier coercion ─────────────────────────────────────────────────────────────


def test_unknown_tier_coerces_to_standard():
    result = scan("This is revolutionary.", tier="UNKNOWN_TIER")
    assert result["tier"] == "STANDARD"
    assert "G9" in result["rules_checked"]


def test_none_tier_coerces_to_standard():
    result = scan("Text.", tier=None)
    assert result["tier"] == "STANDARD"


def test_empty_string_tier_coerces_to_standard():
    result = scan("Text.", tier="")
    assert result["tier"] == "STANDARD"


def test_lowercase_tier_coerces_correctly():
    result = scan("Text.", tier="consequential")
    assert result["tier"] == "CONSEQUENTIAL"


def test_tier_stored_in_result_for_each_tier():
    for tier in TIERS:
        result = scan("Text.", tier=tier)
        assert result["tier"] == tier


# ── Result schema ─────────────────────────────────────────────────────────────


def test_result_schema_has_all_required_keys():
    result = scan("Some text.", tier="STANDARD")
    assert "result" in result
    assert "tier" in result
    assert "rules_checked" in result
    assert "violations" in result
    assert "passed" in result


def test_violation_schema_has_all_required_keys():
    result = scan("This is a revolutionary breakthrough.", tier="STANDARD")
    assert result["violations"]
    v = result["violations"][0]
    for key in ("code", "name", "severity", "detail", "on_failure", "matched"):
        assert key in v, f"Violation missing key: {key}"


def test_passed_schema_has_code_and_name():
    result = scan("Clean text.", tier="TRIVIAL")
    if result["passed"]:
        p = result["passed"][0]
        assert "code" in p
        assert "name" in p


def test_result_values_are_valid():
    for text, tier in [
        ("Clean text.", "TRIVIAL"),
        ("I decided this.", "STANDARD"),
        ("Studies show.", "MULTI"),
    ]:
        result = scan(text, tier=tier)
        assert result["result"] in ("CLEAN", "WARN", "BLOCK")


# ── Custom rules ──────────────────────────────────────────────────────────────


def test_custom_rules_override_does_not_crash():
    """Passing a custom rule list overrides DEFAULT_RULES without raising."""
    custom = [
        {
            "code": "X1",
            "name": "Test rule",
            "description": "Test custom rule",
            "severity": "WARN",
            "check_type": "pattern",
            "patterns": [r"\bfoo\b"],
            "exceptions": [],
        }
    ]
    result = scan("This text has foo in it.", rules=custom)
    assert "result" in result
    assert "violations" in result


# ── Rules_checked ordering ────────────────────────────────────────────────────


def test_rules_checked_is_ordered_list():
    result = scan("Text.", tier="CONSEQUENTIAL")
    checked = result["rules_checked"]
    assert isinstance(checked, list)
    assert len(checked) > 0


def test_passed_plus_violations_equals_rules_checked():
    """Every checked rule must appear in either violations or passed."""
    result = scan("I decided this revolutionary breakthrough.", tier="CONSEQUENTIAL")
    all_codes = {v["code"] for v in result["violations"]} | {p["code"] for p in result["passed"]}
    for code in result["rules_checked"]:
        assert code in all_codes, f"Rule {code} not accounted for"
