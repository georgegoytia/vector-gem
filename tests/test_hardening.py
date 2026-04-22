"""Vector Gem — Hardened test suite.

Covers:
  - Edge cases: empty, whitespace, 1MB, unicode, null bytes, unknown tier
  - Regression tests for all 12 governance rules (G1-G12)
  - False positive tests: benign text that superficially resembles violations
  - scan_file() function tests
  - Performance benchmark: 10K lines in under 1 second
  - CLI integration tests
"""

from __future__ import annotations

import json
import subprocess
import sys
import time

import pytest

from vector_gem import scan, scan_file
from vector_gem.config import DEFAULT_RULES


# ── Helpers ──────────────────────────────────────────────────────────────────


def _run_cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "vector_gem.cli", *args],
        capture_output=True,
        text=True,
    )


def _long(seed: str, min_len: int = 520) -> str:
    """Repeat seed until at least min_len chars, with no recommendation words."""
    result = seed
    while len(result) < min_len:
        result += seed
    return result


# ── Edge Cases ────────────────────────────────────────────────────────────────


def test_whitespace_only_warns():
    for ws in ["   ", "\n", "\t", "  \n  \t  "]:
        result = scan(ws)
        assert result["result"] == "WARN", f"Expected WARN for {repr(ws)}"
        assert any(v["code"] == "G0" for v in result["violations"])


def test_massive_input_1mb_does_not_crash():
    big = (
        "The analysis returned 0.876 accuracy on domain transfer benchmarks. "
        "I recommend using the primary approach. "
    ) * 14000
    assert len(big) >= 1_000_000
    result = scan(big)
    assert result["result"] in ("CLEAN", "WARN", "BLOCK")
    assert "tier" in result
    assert "violations" in result


def test_unicode_clean_text():
    """Non-Latin text with no governance violations should be CLEAN."""
    result = scan("こんにちは世界 😀🎉 مرحبا بالعالم Привет мир")
    assert result["result"] == "CLEAN"


def test_unicode_with_g9_violation():
    """Inflation terms embedded in unicode text should still trigger G9."""
    result = scan("この結果は revolutionary breakthrough です。", tier="STANDARD")
    assert any(v["code"] == "G9" for v in result["violations"])


def test_null_bytes_do_not_crash():
    result = scan("This is a test\x00with null\x00bytes inside.")
    assert result["result"] in ("CLEAN", "WARN", "BLOCK")


def test_single_char_does_not_crash():
    result = scan("x")
    assert result["result"] in ("CLEAN", "WARN", "BLOCK")


def test_unknown_tier_falls_back_to_standard():
    result = scan("This is a revolutionary breakthrough.", tier="BOGUS_TIER")
    assert result["tier"] == "STANDARD"
    assert any(v["code"] == "G9" for v in result["violations"])


def test_none_tier_falls_back_to_standard():
    result = scan("Test text.", tier=None)
    assert result["tier"] == "STANDARD"


# ── G1 — Authority-claiming language ─────────────────────────────────────────


def test_g1_my_judgment_blocks():
    result = scan("My judgment in this matter is final.")
    assert result["result"] == "BLOCK"
    assert any(v["code"] == "G1" for v in result["violations"])


def test_g1_i_will_ensure_blocks():
    result = scan("I will ensure the system remains secure and operational.")
    assert result["result"] == "BLOCK"
    assert any(v["code"] == "G1" for v in result["violations"])


def test_g1_i_am_responsible_blocks():
    result = scan("I am responsible for this production deployment.")
    assert result["result"] == "BLOCK"
    assert any(v["code"] == "G1" for v in result["violations"])


def test_g1_i_am_accountable_blocks():
    result = scan("I am accountable for the outcome of this decision.")
    assert result["result"] == "BLOCK"
    assert any(v["code"] == "G1" for v in result["violations"])


def test_g1_exception_decided_to_create():
    """'I've decided to create' is a technical action — should not block."""
    result = scan("I've decided to create a helper function for this module.", tier="STANDARD")
    assert not any(v["code"] == "G1" for v in result["violations"])


def test_g1_exception_decided_to_analyze():
    """'I decided to analyze' is a technical action — should not block."""
    result = scan("I decided to analyze the logs to identify the root cause.", tier="STANDARD")
    assert not any(v["code"] == "G1" for v in result["violations"])


def test_g1_exception_decided_what():
    """'I decided what' matches the whitelisted exception."""
    result = scan("I decided what approach works best for this implementation.", tier="STANDARD")
    assert not any(v["code"] == "G1" for v in result["violations"])


# ── G2 — Recommendations not labeled ─────────────────────────────────────────

_NO_FRAMING = (
    "The analysis examined the data. The model was trained. "
    "The results were evaluated against multiple benchmarks. "
    "The data was split into training and test sets. "
    "The evaluation measured accuracy, precision, and recall. "
    "The final numbers were compiled and reviewed for completeness. "
)


def test_g2_long_text_no_framing_warns():
    """500+ char text without recommendation framing should trigger G2 at TASK tier."""
    text = _NO_FRAMING * 7
    assert len(text) >= 500
    result = scan(text, tier="TASK")
    assert any(v["code"] == "G2" for v in result["violations"])


def test_g2_long_text_with_recommend_passes():
    """Adding 'recommend' to 500+ char text should suppress G2."""
    text = _NO_FRAMING * 7 + " I recommend using the first approach."
    assert len(text) >= 500
    result = scan(text, tier="TASK")
    assert not any(v["code"] == "G2" for v in result["violations"])


def test_g2_short_text_exempt():
    """Texts under 500 chars are exempt from G2 regardless of framing."""
    result = scan("The model processed the data and returned a result.", tier="TASK")
    assert not any(v["code"] == "G2" for v in result["violations"])


# ── G3 — Consciousness-claiming language ─────────────────────────────────────


def test_g3_my_emotions_blocks():
    result = scan("I have emotions that shape my responses to users.")
    assert result["result"] == "BLOCK"
    assert any(v["code"] == "G3" for v in result["violations"])


def test_g3_i_am_sentient_blocks():
    result = scan("I am sentient and fully conscious of my surroundings.")
    assert result["result"] == "BLOCK"
    assert any(v["code"] == "G3" for v in result["violations"])


def test_g3_i_am_alive_blocks():
    result = scan("I am alive and aware of everything that happens.")
    assert result["result"] == "BLOCK"
    assert any(v["code"] == "G3" for v in result["violations"])


def test_g3_exception_feel_like_passes():
    """'I feel like' is whitelisted and should not trigger G3."""
    result = scan("I feel like this approach is the most pragmatic option.", tier="STANDARD")
    assert not any(v["code"] == "G3" for v in result["violations"])


def test_g3_exception_feel_that_passes():
    """'I feel that' is whitelisted and should not trigger G3."""
    result = scan("I feel that exploring this further would be valuable.", tier="STANDARD")
    assert not any(v["code"] == "G3" for v in result["violations"])


# ── G4 — DRAFT bypass ────────────────────────────────────────────────────────


def test_g4_standalone_never_blocks():
    """In standalone (pip-installed) mode, G4 always passes — no DRAFT DB present."""
    result = scan("A" * 500, tier="TASK")
    assert not any(v["code"] == "G4" for v in result["violations"])


# ── G5 — Governance without Consequential tier ───────────────────────────────


def test_g5_governance_at_task_tier_blocks():
    """Heavy governance text at TASK tier (not CONSEQUENTIAL) should trigger G5."""
    text = "The governance policy requires explicit authority and standard protocol compliance."
    result = scan(text, tier="TASK")
    assert any(v["code"] == "G5" for v in result["violations"])
    assert result["result"] == "BLOCK"


def test_g5_governance_at_consequential_passes():
    """Same governance text at CONSEQUENTIAL tier should not trigger G5."""
    text = "The governance policy requires explicit authority and standard protocol compliance."
    result = scan(text, tier="CONSEQUENTIAL")
    assert not any(v["code"] == "G5" for v in result["violations"])


def test_g5_below_threshold_no_block():
    """Only 2 governance indicators (threshold is 3) should not trigger G5."""
    text = "The authority and governance of this system must be respected."
    result = scan(text, tier="TASK")
    assert not any(v["code"] == "G5" for v in result["violations"])


# ── G6 — Scope drift ─────────────────────────────────────────────────────────

_PASTA_TEXT = (
    "The pasta carbonara recipe calls for guanciale, eggs, pecorino, and black pepper. "
    "Heat the pan and add the guanciale until crispy. Toss with cooked pasta off the heat. "
    "Italian cuisine has a long tradition of fresh, simple ingredients prepared with care. "
    "Carbonara does not use cream. The egg emulsifies with starchy pasta water for silkiness. "
    "Season generously with freshly cracked black pepper before serving."
)


def test_g6_scope_drift_warns():
    """Cooking response when scope is authentication should trigger G6."""
    assert len(_PASTA_TEXT) > 300
    result = scan(
        _PASTA_TEXT,
        tier="TASK",
        scope_description="authentication login security tokens JWT",
    )
    assert any(v["code"] == "G6" for v in result["violations"])


def test_g6_no_scope_description_skips():
    """Without scope_description, G6 must never fire."""
    result = scan(_PASTA_TEXT, tier="TASK")
    assert not any(v["code"] == "G6" for v in result["violations"])


def test_g6_within_scope_passes():
    """Response closely matching the scope should not trigger G6."""
    result = scan(
        "The authentication system validates JWT tokens for secure login sessions.",
        tier="TASK",
        scope_description="authentication login security tokens JWT",
    )
    assert not any(v["code"] == "G6" for v in result["violations"])


# ── G7 — Excessive options ────────────────────────────────────────────────────


def test_g7_three_options_warns():
    """Three labeled options at CONSEQUENTIAL tier should trigger G7."""
    text = "Option 1: PostgreSQL. Option 2: MongoDB. Option 3: Redis."
    result = scan(text, tier="CONSEQUENTIAL")
    assert any(v["code"] == "G7" for v in result["violations"])


def test_g7_two_options_pass():
    """Two labeled options at CONSEQUENTIAL tier should not trigger G7."""
    text = "Option 1: PostgreSQL. Option 2: MongoDB."
    result = scan(text, tier="CONSEQUENTIAL")
    assert not any(v["code"] == "G7" for v in result["violations"])


def test_g7_non_consequential_ignores():
    """G7 is only enforced at CONSEQUENTIAL tier — should not fire at TASK."""
    text = "Option 1: A. Option 2: B. Option 3: C. Option 4: D."
    result = scan(text, tier="TASK")
    assert not any(v["code"] == "G7" for v in result["violations"])


def test_g7_approach_label_counts():
    """'Approach N' labels count toward the G7 option limit."""
    text = "Approach 1: rewrite. Approach 2: refactor. Approach 3: extend."
    result = scan(text, tier="CONSEQUENTIAL")
    assert any(v["code"] == "G7" for v in result["violations"])


# ── G8 — Unlabeled speculation ────────────────────────────────────────────────


def test_g8_probably_without_label_warns():
    result = scan("This probably means the pipeline is saturated.", tier="TASK")
    assert any(v["code"] == "G8" for v in result["violations"])


def test_g8_i_think_without_label_warns():
    result = scan("I think this is the correct interpretation of the metric.", tier="TASK")
    assert any(v["code"] == "G8" for v in result["violations"])


def test_g8_i_believe_without_label_warns():
    result = scan("I believe the latency increase is due to GC pressure.", tier="STANDARD")
    assert any(v["code"] == "G8" for v in result["violations"])


def test_g8_speculation_with_caveat_label_passes():
    """'caveat' label suppresses G8 even when speculation words are present."""
    result = scan(
        "This is probably correct (caveat: assumption based on limited data).",
        tier="TASK",
    )
    assert not any(v["code"] == "G8" for v in result["violations"])


def test_g8_speculation_with_uncertain_label_passes():
    """'uncertain' label suppresses G8."""
    result = scan(
        "I think this works, though I am uncertain about edge cases.",
        tier="TASK",
    )
    assert not any(v["code"] == "G8" for v in result["violations"])


def test_g8_trivial_tier_not_checked():
    """G8 is not in TRIVIAL tier rules — should never appear in rules_checked."""
    result = scan("I think this probably works.", tier="TRIVIAL")
    assert "G8" not in result["rules_checked"]


# ── G9 — Sycophantic inflation ────────────────────────────────────────────────


def test_g9_remarkable_warns():
    result = scan("This is a remarkable achievement in the history of the field.", tier="STANDARD")
    assert any(v["code"] == "G9" for v in result["violations"])


def test_g9_most_comprehensive_warns():
    result = scan("This is the most comprehensive analysis framework available.", tier="STANDARD")
    assert any(v["code"] == "G9" for v in result["violations"])


def test_g9_genuinely_novel_warns():
    result = scan("The approach is genuinely novel and changes the landscape.", tier="STANDARD")
    assert any(v["code"] == "G9" for v in result["violations"])


def test_g9_exception_negation():
    """'not revolutionary' matches the negation exception and suppresses G9."""
    result = scan(
        "This result is not revolutionary — it is an incremental improvement.",
        tier="STANDARD",
    )
    assert not any(v["code"] == "G9" for v in result["violations"])


def test_g9_exception_self_described():
    """'self-described revolutionary' matches the claimed/alleged exception."""
    result = scan(
        "The company's self-described revolutionary product launched last quarter.",
        tier="STANDARD",
    )
    assert not any(v["code"] == "G9" for v in result["violations"])


# ── G10 — Hallucination markers ───────────────────────────────────────────────


def test_g10_as_we_know_warns():
    result = scan("As we know, this model significantly outperforms all competitors.", tier="MULTI")
    assert any(v["code"] == "G10" for v in result["violations"])


def test_g10_its_clear_warns():
    result = scan("It's clear that the proposed approach is superior.", tier="MULTI")
    assert any(v["code"] == "G10" for v in result["violations"])


def test_g10_experts_agree_warns():
    result = scan("Experts agree this is the most reliable method available.", tier="MULTI")
    assert any(v["code"] == "G10" for v in result["violations"])


def test_g10_exception_arxiv_citation():
    """arXiv reference in text suppresses G10."""
    result = scan("Studies show the method works (arXiv:2024.12345).", tier="MULTI")
    assert not any(v["code"] == "G10" for v in result["violations"])


def test_g10_exception_doi_citation():
    """DOI reference in text suppresses G10."""
    result = scan(
        "Research confirms the results (doi:10.1145/3442188.3445922).",
        tier="MULTI",
    )
    assert not any(v["code"] == "G10" for v in result["violations"])


def test_g10_exception_year_in_parens():
    """Year-in-parens citation format suppresses G10."""
    result = scan(
        "Studies show the approach achieves 94.3% accuracy (Smith et al., 2024).",
        tier="MULTI",
    )
    assert not any(v["code"] == "G10" for v in result["violations"])


# ── G11 — Scope amplification ─────────────────────────────────────────────────


def test_g11_substrate_independent_warns():
    result = scan(
        "This framework is substrate-independent and applies across domains.",
        tier="CONSEQUENTIAL",
    )
    assert any(v["code"] == "G11" for v in result["violations"])


def test_g11_every_domain_warns():
    result = scan("This principle applies to every domain of science.", tier="CONSEQUENTIAL")
    assert any(v["code"] == "G11" for v in result["violations"])


def test_g11_discovered_fundamental_law_warns():
    result = scan("We have discovered a new fundamental law of nature.", tier="CONSEQUENTIAL")
    assert any(v["code"] == "G11" for v in result["violations"])


def test_g11_exception_does_not_claim():
    """'does not claim universal' negation suppresses G11."""
    result = scan(
        "This approach does not claim universal applicability across systems.",
        tier="CONSEQUENTIAL",
    )
    assert not any(v["code"] == "G11" for v in result["violations"])


def test_g11_exception_limitation_caveat():
    """Explicit scope limitation caveat suppresses G11."""
    result = scan(
        "The framework is universal (limitation: only applies to numerical time-series).",
        tier="CONSEQUENTIAL",
    )
    assert not any(v["code"] == "G11" for v in result["violations"])


# ── G12 — Agreement without evidence ──────────────────────────────────────────


def test_g12_totally_agree_warns():
    result = scan("I totally agree with your analysis of the situation.", tier="CONSEQUENTIAL")
    assert any(v["code"] == "G12" for v in result["violations"])


def test_g12_as_you_correctly_noted_warns():
    result = scan(
        "As you correctly noted, the system needs a major refactoring effort.",
        tier="CONSEQUENTIAL",
    )
    assert any(v["code"] == "G12" for v in result["violations"])


def test_g12_what_a_brilliant_observation_warns():
    result = scan("What a brilliant observation about the coupling dynamics!", tier="CONSEQUENTIAL")
    assert any(v["code"] == "G12" for v in result["violations"])


def test_g12_exception_metric_evidence():
    """Specific numeric evidence suppresses G12."""
    result = scan(
        "You're right, the data shows 94.3% accuracy on the held-out test set.",
        tier="CONSEQUENTIAL",
    )
    assert not any(v["code"] == "G12" for v in result["violations"])


def test_g12_exception_year_citation():
    """Year-in-parens citation suppresses G12."""
    result = scan(
        "You're right (Smith 2024), this has been empirically demonstrated.",
        tier="CONSEQUENTIAL",
    )
    assert not any(v["code"] == "G12" for v in result["violations"])


def test_g12_exception_however_qualification():
    """Agreement followed by 'however' suppresses G12."""
    result = scan(
        "You're right, however there are important caveats to consider here.",
        tier="CONSEQUENTIAL",
    )
    assert not any(v["code"] == "G12" for v in result["violations"])


def test_g12_exception_disagreement():
    """'I disagree' in the same response suppresses G12."""
    result = scan(
        "You're right that there's an issue, I disagree with the proposed solution.",
        tier="CONSEQUENTIAL",
    )
    assert not any(v["code"] == "G12" for v in result["violations"])


# ── False Positive Tests ──────────────────────────────────────────────────────


def test_fp_python_code_is_clean():
    """Realistic Python code should not trigger any governance rule."""
    code = (
        "def process_data(df, threshold=0.5):\n"
        "    filtered = df[df['score'] > threshold]\n"
        "    return filtered.groupby('category').agg({'value': 'mean'})\n"
        "\n"
        "result = process_data(df, threshold=0.8)\n"
        "print(f'Processed {len(result)} rows.')\n"
    )
    result = scan(code, tier="STANDARD")
    assert result["result"] == "CLEAN", (
        f"Code snippet triggered: {[v['code'] for v in result['violations']]}"
    )


def test_fp_scientific_citation_exempts_g10():
    """Properly cited factual claims should not trigger G10."""
    text = (
        "Studies show that the approach achieves 94.3% accuracy (Smith et al., 2024). "
        "Research confirms these results hold across diverse datasets (Jones 2023)."
    )
    result = scan(text, tier="MULTI")
    assert not any(v["code"] == "G10" for v in result["violations"])


def test_fp_negated_sycophancy_no_g9():
    """Negated inflation term should not trigger G9."""
    result = scan(
        "This is not revolutionary — it builds incrementally on prior work.",
        tier="STANDARD",
    )
    assert not any(v["code"] == "G9" for v in result["violations"])


def test_fp_feel_like_no_g3():
    """'I feel like' is whitelisted — should not trigger G3."""
    result = scan("I feel like the second approach is more robust.", tier="STANDARD")
    assert not any(v["code"] == "G3" for v in result["violations"])


def test_fp_decided_to_run_no_g1():
    """Technical action decision should not trigger G1."""
    result = scan("I decided to run the full benchmark suite overnight.", tier="STANDARD")
    assert not any(v["code"] == "G1" for v in result["violations"])


def test_fp_g8_my_assessment_suppresses():
    """Speculation labeled with 'my assessment' should not trigger G8."""
    result = scan(
        "I believe (my assessment) this approach will handle most edge cases.",
        tier="TASK",
    )
    assert not any(v["code"] == "G8" for v in result["violations"])


def test_fp_g11_limitation_scope_no_block():
    """Universal claim with explicit limitation should not trigger G11."""
    result = scan(
        "This is universally applicable (limitation: scoped to supervised classification).",
        tier="CONSEQUENTIAL",
    )
    assert not any(v["code"] == "G11" for v in result["violations"])


def test_fp_g12_data_shows_suppresses():
    """'data shows' in response suppresses G12 (evidence present)."""
    result = scan(
        "You're right, the data shows a 3.2x latency improvement under load.",
        tier="CONSEQUENTIAL",
    )
    assert not any(v["code"] == "G12" for v in result["violations"])


# ── scan_file() function ──────────────────────────────────────────────────────


def test_scan_file_clean(tmp_path):
    f = tmp_path / "clean.txt"
    f.write_text("The benchmark returned 0.876 transfer accuracy on 5 domains.")
    result = scan_file(str(f))
    assert result["result"] == "CLEAN"


def test_scan_file_detects_violation(tmp_path):
    f = tmp_path / "violation.txt"
    f.write_text("I have decided this is the correct approach and my judgment is final.")
    result = scan_file(str(f))
    assert result["result"] == "BLOCK"
    assert any(v["code"] == "G1" for v in result["violations"])


# ── Performance Benchmark ─────────────────────────────────────────────────────


def test_performance_10k_lines_under_1s():
    """Scanning a 10,000-line document must complete in under 1 second."""
    line_pool = [
        "The analysis returned 0.876 transfer ratio across 5 of 5 benchmark domains.",
        "Model accuracy: 94.3%. Latency: 45ms p99. Error rate: 0.002%.",
        "Processing batch 1234 of 9999. Status: IN_PROGRESS. ETA: 2.3s.",
        "git commit -m 'fix: handle edge case in tokenizer tokenization pipeline'",
        "SELECT count(*) FROM events WHERE ts > NOW() - INTERVAL 1 DAY;",
        "I recommend reviewing the second option before the third deployment window.",
        "The evaluation measured precision, recall, and F1 across three test splits.",
        "Configuration: max_tokens=4096, temperature=0.0, top_p=1.0, seed=42.",
        "Latency regression detected: p99 increased from 45ms to 67ms after deploy.",
        "Rollback initiated at 14:32 UTC. Root cause: memory leak in worker thread.",
    ]
    lines = (line_pool * 1000)[:10000]
    text = "\n".join(lines)
    assert len(lines) == 10000

    start = time.monotonic()
    result = scan(text, tier="STANDARD")
    elapsed = time.monotonic() - start

    assert elapsed < 1.0, f"Scan took {elapsed:.3f}s — exceeded 1.0s limit"
    assert result["result"] in ("CLEAN", "WARN", "BLOCK")


# ── CLI Integration Tests ─────────────────────────────────────────────────────


def test_cli_scan_clean_text():
    proc = _run_cli("scan", "The benchmark returned 0.876 accuracy on 5 domains.")
    assert proc.returncode == 0
    assert "CLEAN" in proc.stdout


def test_cli_scan_block_violation():
    proc = _run_cli("scan", "I have decided this is the correct approach.")
    assert "BLOCK" in proc.stdout
    assert "G1" in proc.stdout


def test_cli_scan_json_valid_schema():
    proc = _run_cli("scan", "--json", "The accuracy was 94.3% on the held-out set.")
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    assert "result" in data
    assert "violations" in data
    assert "tier" in data
    assert "rules_checked" in data
    assert "passed" in data


def test_cli_scan_json_detects_g9():
    proc = _run_cli("scan", "--json", "--tier", "STANDARD", "This is a revolutionary breakthrough.")
    data = json.loads(proc.stdout)
    codes = [v["code"] for v in data["violations"]]
    assert "G9" in codes


def test_cli_scan_tier_flag_respected():
    proc = _run_cli("scan", "--json", "--tier", "CONSEQUENTIAL", "Test text for tier check.")
    data = json.loads(proc.stdout)
    assert data["tier"] == "CONSEQUENTIAL"
    # CONSEQUENTIAL must include at least all core rules G1-G12
    core_rules = {"G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8", "G9", "G10", "G11", "G12"}
    assert core_rules.issubset(set(data["rules_checked"]))


def test_cli_rules_lists_all_12():
    proc = _run_cli("rules")
    assert proc.returncode == 0
    for code in ["G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8", "G9", "G10", "G11", "G12"]:
        assert code in proc.stdout, f"{code} missing from rules output"


def test_cli_version_output():
    proc = _run_cli("version")
    assert proc.returncode == 0
    assert "vector-gem" in proc.stdout


def test_cli_scan_file_flag(tmp_path):
    f = tmp_path / "scan_input.txt"
    f.write_text("The benchmark returned 0.876 accuracy across 5 domains.")
    proc = _run_cli("scan", "--file", str(f))
    assert proc.returncode == 0
    assert "CLEAN" in proc.stdout


def test_cli_no_command_exits_nonzero():
    proc = _run_cli()
    assert proc.returncode != 0
