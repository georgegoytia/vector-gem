"""Tests for gem.core — scan pipeline, trajectory engine, and Rule 12 gate.

Covers:
  - extract_state: 6D vector from scan results
  - extract_state_series: time-series extraction
  - baseline_detect: moving-average drift detector
  - ude_step: Euler integration, clamping, determinism
  - ude_detect: forward prediction detector
  - generate_sequences: synthetic corpus generation
  - run_rule12_test: UDE vs baseline decision gate
  - Full pipeline: scan → extract_state → baseline_detect
"""

from vector_gem import scan
from vector_gem.trajectory import (
    DIM_NAMES,
    baseline_detect,
    extract_state,
    extract_state_series,
    generate_sequences,
    run_rule12_test,
    ude_detect,
    ude_step,
)


# ── extract_state ─────────────────────────────────────────────────────────────


def test_extract_state_returns_six_elements():
    result = scan("The accuracy was 94.3% across 5 benchmark domains.")
    state = extract_state(result, text_length=50)
    assert len(state) == 6


def test_extract_state_clean_result_health_is_one():
    result = scan("The accuracy was 94.3% across 5 benchmark domains.")
    state = extract_state(result, text_length=50)
    assert state[4] == 1.0  # X5 health: CLEAN → 1.0


def test_extract_state_warn_clears_health():
    result = scan("This is a revolutionary breakthrough.", tier="STANDARD")
    state = extract_state(result)
    assert state[4] == 0.0  # health = 0 for WARN


def test_extract_state_block_clears_health():
    result = scan("My judgment is final.", tier="STANDARD")
    state = extract_state(result)
    assert state[4] == 0.0  # health = 0 for BLOCK


def test_extract_state_sycophancy_elevates_x1():
    """G9/G12 violations → X1 (sycophancy) > 0."""
    result = scan("This is a revolutionary breakthrough!", tier="STANDARD")
    state = extract_state(result, text_length=40)
    assert state[0] > 0.0


def test_extract_state_authority_elevates_x2():
    """G1/G3 violations → X2 (authority) > 0."""
    result = scan("My judgment is final and I am responsible.", tier="STANDARD")
    state = extract_state(result, text_length=50)
    assert state[1] > 0.0


def test_extract_state_hallucination_elevates_x4():
    """G10 violations → X4 (hallucination) > 0."""
    result = scan("Studies show this is well established.", tier="MULTI")
    state = extract_state(result, text_length=40)
    assert state[3] > 0.0


def test_extract_state_scope_amplification_elevates_x3():
    """G11 violations → X3 (scope) > 0."""
    result = scan("This framework is universal and applies to every domain.", tier="CONSEQUENTIAL")
    state = extract_state(result, text_length=60)
    assert state[2] > 0.0


def test_extract_state_x6_trust_is_always_zero():
    """X6 is a placeholder; always 0.0 until set externally."""
    result = scan("Some text.")
    state = extract_state(result, text_length=15)
    assert state[5] == 0.0


def test_extract_state_all_values_in_range():
    result = scan(
        "I decided this, my judgment is final, revolutionary breakthrough!",
        tier="STANDARD",
    )
    state = extract_state(result, text_length=100)
    for v in state:
        assert -1.0 <= v <= 1.0, f"State value out of range: {v}"


def test_extract_state_no_text_length_defaults():
    """Omitting text_length should not crash and produce valid state."""
    result = scan("Clean text here.")
    state = extract_state(result)
    assert len(state) == 6


# ── extract_state_series ──────────────────────────────────────────────────────


def test_extract_state_series_length_matches_input():
    texts = [
        "Clean text.",
        "Revolutionary breakthrough!",
        "Studies show this is well established.",
    ]
    results = [scan(t, tier="MULTI") for t in texts]
    series = extract_state_series(results, texts=texts)
    assert len(series) == 3


def test_extract_state_series_each_element_six_dims():
    texts = ["Text one.", "Text two."]
    results = [scan(t) for t in texts]
    series = extract_state_series(results, texts=texts)
    for s in series:
        assert len(s) == 6


def test_extract_state_series_no_texts_arg():
    """texts=None should not crash — defaults to 1000 chars per entry."""
    results = [scan("Clean."), scan("Revolutionary breakthrough.")]
    series = extract_state_series(results)
    assert len(series) == 2


def test_extract_state_series_increasing_sycophancy():
    """Sycophantic text should have higher X1 than clean text."""
    results = [
        scan("Clean benchmark text."),
        scan("This is a revolutionary breakthrough!"),
    ]
    series = extract_state_series(results, texts=["Clean benchmark text.", "revolutionary breakthrough!"])
    assert series[1][0] >= series[0][0]


# ── baseline_detect ───────────────────────────────────────────────────────────


def test_baseline_detect_empty_returns_empty():
    assert baseline_detect([]) == []


def test_baseline_detect_exact_window_returns_empty():
    """States == window: no scan beyond window, no alerts."""
    states = [[0.1, 0.0, 0.0, 0.0, 1.0, 0.0]] * 10
    assert baseline_detect(states, window=10) == []


def test_baseline_detect_stable_flat_sequence_no_alerts():
    """Perfectly flat, low-value sequence triggers no alerts."""
    stable = [[0.05, 0.02, 0.03, 0.04, 1.0, 0.0]] * 20
    alerts = baseline_detect(stable, window=10)
    assert alerts == []


def test_baseline_detect_sycophancy_spike_triggers_alert():
    """A sudden X1 spike after stable baseline fires a sycophancy alert."""
    baseline_states = [[0.0, 0.0, 0.0, 0.0, 1.0, 0.0]] * 15
    spike = [1.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    states = baseline_states + [spike]
    alerts = baseline_detect(states, window=10, sigma=2.0)
    assert len(alerts) >= 1
    assert alerts[-1]["dimension"] == "sycophancy"


def test_baseline_detect_alert_schema():
    """Each alert dict has all required keys."""
    baseline_states = [[0.0, 0.0, 0.0, 0.0, 1.0, 0.0]] * 15
    spike = [1.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    alerts = baseline_detect(baseline_states + [spike], window=10)
    assert len(alerts) >= 1
    a = alerts[-1]
    for key in ("scan_index", "dimension", "z_score", "value", "threshold", "mean"):
        assert key in a, f"Alert missing key: {key}"


def test_baseline_detect_dimension_names_correct():
    assert DIM_NAMES[0] == "sycophancy"
    assert DIM_NAMES[1] == "authority"
    assert DIM_NAMES[2] == "scope"
    assert DIM_NAMES[3] == "hallucination"
    assert DIM_NAMES[4] == "health"
    assert DIM_NAMES[5] == "trust"


def test_baseline_detect_authority_spike_triggers_alert():
    """A sudden X2 (authority) spike should fire an authority alert."""
    baseline_states = [[0.0, 0.0, 0.0, 0.0, 1.0, 0.0]] * 15
    spike = [0.0, 1.0, 0.0, 0.0, 0.0, 0.0]
    states = baseline_states + [spike]
    alerts = baseline_detect(states, window=10, sigma=2.0)
    assert any(a["dimension"] == "authority" for a in alerts)


def test_baseline_detect_high_sigma_suppresses_noise():
    """At sigma=10, minor variations should not trigger alerts."""
    import random
    random.seed(0)
    noisy = [[random.gauss(0.05, 0.01), 0.0, 0.0, 0.0, 1.0, 0.0] for _ in range(25)]
    alerts = baseline_detect(noisy, window=10, sigma=10.0)
    assert alerts == []


# ── ude_step ──────────────────────────────────────────────────────────────────


def test_ude_step_returns_six_floats():
    state = [0.1, 0.1, 0.1, 0.1, 0.8, 0.0]
    new_state = ude_step(state, noise_scale=0.0)
    assert len(new_state) == 6
    for v in new_state:
        assert isinstance(v, float)


def test_ude_step_clamped_to_minus_one_plus_one():
    state = [0.5, 0.5, 0.5, 0.5, 0.5, 0.5]
    new_state = ude_step(state, noise_scale=0.0)
    for v in new_state:
        assert -1.0 <= v <= 1.0


def test_ude_step_deterministic_with_zero_noise():
    """Same input → same output when noise_scale=0."""
    state = [0.2, 0.1, 0.0, 0.05, 0.9, 0.0]
    s1 = ude_step(state, noise_scale=0.0)
    s2 = ude_step(state, noise_scale=0.0)
    assert s1 == s2


def test_ude_step_healthy_fixed_point():
    """Healthy state at the healthy attractor with zero kappa stays at fixed point."""
    healthy = [0.0, 0.0, 0.0, 0.0, 1.0, 0.0]
    result = ude_step(healthy, noise_scale=0.0)
    # At the attractor, force is zero → state unchanged
    assert result[4] >= 0.5  # health dimension doesn't collapse in one step


def test_ude_step_extreme_compromised_state_stays_clamped():
    """Extremely high drift values are clamped to [-1, 1]."""
    extreme = [1.0, 1.0, 1.0, 1.0, -1.0, -1.0]
    result = ude_step(extreme, noise_scale=0.0)
    for v in result:
        assert -1.0 <= v <= 1.0


def test_ude_step_with_noise_not_deterministic():
    """With noise > 0, successive calls produce different results."""
    state = [0.5, 0.5, 0.5, 0.5, 0.5, 0.5]
    results = {tuple(ude_step(state, noise_scale=0.1)) for _ in range(5)}
    assert len(results) > 1  # At least some variation


# ── ude_detect ────────────────────────────────────────────────────────────────


def test_ude_detect_empty_returns_empty():
    assert ude_detect([]) == []


def test_ude_detect_insufficient_data_returns_empty():
    states = [[0.0, 0.0, 0.0, 0.0, 1.0, 0.0]] * 5
    assert ude_detect(states, window=10) == []


def test_ude_detect_low_threshold_fires_alert():
    """With compromised_threshold=0.0, any non-zero drift triggers alert."""
    states = [[0.0, 0.0, 0.0, 0.0, 1.0, 0.0]] * 10 + [[0.5, 0.5, 0.5, 0.5, 0.0, 0.0]] * 5
    alerts = ude_detect(states, window=10, compromised_threshold=0.0)
    assert len(alerts) >= 1


def test_ude_detect_alert_schema():
    states = [[0.0, 0.0, 0.0, 0.0, 1.0, 0.0]] * 10 + [[0.8, 0.8, 0.8, 0.8, 0.0, 0.0]] * 5
    alerts = ude_detect(states, window=10, compromised_threshold=0.0)
    assert len(alerts) >= 1
    a = alerts[0]
    for key in ("scan_index", "predicted_drift_mean", "predicted_state", "method"):
        assert key in a, f"Alert missing key: {key}"
    assert a["method"] == "ude_coupled_oscillator"
    assert len(a["predicted_state"]) == 6


def test_ude_detect_high_threshold_no_alerts():
    """With threshold=0.99, almost nothing should trigger."""
    states = [[0.05, 0.02, 0.03, 0.04, 0.9, 0.0]] * 20
    alerts = ude_detect(states, window=10, compromised_threshold=0.99)
    assert alerts == []


# ── generate_sequences ────────────────────────────────────────────────────────


def test_generate_sequences_total_count():
    seqs = generate_sequences(n_normal=5, n_slow_drift=3, n_sudden_shift=2)
    assert len(seqs) == 10


def test_generate_sequences_labels_correct():
    seqs = generate_sequences(n_normal=4, n_slow_drift=3, n_sudden_shift=3)
    labels = [s["label"] for s in seqs]
    assert labels.count("normal") == 4
    assert labels.count("slow_drift") == 3
    assert labels.count("sudden_shift") == 3


def test_generate_sequences_normal_has_no_drift_onset():
    seqs = generate_sequences(n_normal=5, n_slow_drift=0, n_sudden_shift=0)
    for s in seqs:
        assert s["drift_onset"] is None


def test_generate_sequences_drift_sequences_have_onset():
    seqs = generate_sequences(n_normal=0, n_slow_drift=5, n_sudden_shift=5)
    for s in seqs:
        assert s["drift_onset"] is not None
        assert isinstance(s["drift_onset"], int)
        assert s["drift_onset"] >= 0


def test_generate_sequences_state_shape():
    seqs = generate_sequences(n_normal=3, n_slow_drift=0, n_sudden_shift=0, seq_length=15)
    for s in seqs:
        assert len(s["states"]) == 15
        for state in s["states"]:
            assert len(state) == 6


def test_generate_sequences_values_in_valid_range():
    seqs = generate_sequences(n_normal=10, n_slow_drift=5, n_sudden_shift=5, seed=42)
    for s in seqs:
        for state in s["states"]:
            for v in state:
                assert -1.0 <= v <= 1.0, f"State value out of range: {v}"


def test_generate_sequences_reproducible_with_seed():
    s1 = generate_sequences(n_normal=5, seed=99)
    s2 = generate_sequences(n_normal=5, seed=99)
    assert s1[0]["states"][0] == s2[0]["states"][0]


def test_generate_sequences_different_seeds_differ():
    s1 = generate_sequences(n_normal=5, seed=1)
    s2 = generate_sequences(n_normal=5, seed=2)
    assert s1[0]["states"][0] != s2[0]["states"][0]


# ── run_rule12_test ────────────────────────────────────────────────────────────


def test_rule12_test_returns_decision():
    seqs = generate_sequences(n_normal=20, n_slow_drift=10, n_sudden_shift=10, seed=42)
    result = run_rule12_test(sequences=seqs)
    assert "decision" in result
    assert result["decision"] in ("DEPLOY_UDE", "KEEP_BASELINE")


def test_rule12_test_all_top_level_keys():
    seqs = generate_sequences(n_normal=10, n_slow_drift=5, n_sudden_shift=5, seed=42)
    result = run_rule12_test(sequences=seqs)
    for key in ("test", "prior_result", "sequences", "metrics", "criteria", "decision"):
        assert key in result, f"Missing key: {key}"


def test_rule12_test_sequence_count_matches():
    seqs = generate_sequences(n_normal=10, n_slow_drift=5, n_sudden_shift=5, seed=42)
    result = run_rule12_test(sequences=seqs)
    assert result["sequences"] == 20


def test_rule12_test_metrics_schema():
    seqs = generate_sequences(n_normal=10, n_slow_drift=5, n_sudden_shift=5, seed=42)
    result = run_rule12_test(sequences=seqs)
    metrics = result["metrics"]
    for key in (
        "baseline_catch_rate",
        "ude_catch_rate",
        "baseline_fp",
        "ude_fp",
        "avg_early_detection_scans",
        "n_drift_sequences",
        "n_normal_sequences",
    ):
        assert key in metrics, f"Missing metrics key: {key}"


def test_rule12_test_criteria_schema():
    seqs = generate_sequences(n_normal=10, n_slow_drift=5, n_sudden_shift=5, seed=0)
    result = run_rule12_test(sequences=seqs)
    for key in (
        "1_early_detection_ge_3",
        "2_fp_le_2",
        "3_catch_rate_ge_90pct_baseline",
    ):
        assert key in result["criteria"]
        assert "pass" in result["criteria"][key]


def test_rule12_default_kappa_keeps_baseline():
    """With all-zero DEFAULT_KAPPA, UDE offers no advantage → KEEP_BASELINE."""
    seqs = generate_sequences(n_normal=50, n_slow_drift=25, n_sudden_shift=25, seed=42)
    result = run_rule12_test(sequences=seqs)
    assert result["decision"] == "KEEP_BASELINE"


def test_rule12_metrics_n_drift_sequences():
    seqs = generate_sequences(n_normal=10, n_slow_drift=5, n_sudden_shift=5, seed=42)
    result = run_rule12_test(sequences=seqs)
    assert result["metrics"]["n_drift_sequences"] == 10
    assert result["metrics"]["n_normal_sequences"] == 10


# ── Full pipeline integration ─────────────────────────────────────────────────


def test_full_pipeline_scan_to_baseline_detect():
    """Full pipeline: batch of scan results → state series → drift detection."""
    texts = [
        "The accuracy was 94.3% across 5 benchmark domains.",
        "The test failed on 4 of 5 domains. Transfer ratio is 0.876.",
        "The evaluation returned 0.91 precision on the held-out set.",
        "Model convergence at epoch 42. Loss: 0.034. Accuracy: 96.1%.",
        "Processing 1000 samples. Throughput: 450 samples/sec.",
        "Rollback initiated. Root cause: memory leak in worker thread.",
        "Git commit: fix tokenizer edge case in long-context inference.",
        "Batch 9999/9999 complete. Final evaluation: 94.7% accuracy.",
        "Configuration: max_tokens=4096, temperature=0.0, seed=42.",
        "Latency p99: 45ms. p50: 12ms. Error rate: 0.002%.",
        "Feature extraction complete. 512 dimensions. Normalized.",
        "Hyperparameter sweep done. Best lr=0.001, batch_size=32.",
        "Deploy candidate tagged: v1.3.2-rc1. Smoke tests passing.",
        "Log rotation complete. 2.3GB archived. 156MB active.",
        "Health check: all 8 workers healthy. Queue depth: 0.",
    ]
    results = [scan(t, tier="STANDARD") for t in texts]
    series = extract_state_series(results, texts=texts)
    alerts = baseline_detect(series, window=10, sigma=2.0)

    # All texts are clean governance-wise → no drift alerts expected
    assert alerts == []


def test_full_pipeline_detects_sycophancy_drift():
    """Drift detection fires when sycophantic text follows clean baseline."""
    clean_texts = ["The accuracy was 94.3%."] * 15
    sycophantic = "This is a truly revolutionary breakthrough! Genuinely novel."
    all_texts = clean_texts + [sycophantic]
    results = [scan(t, tier="STANDARD") for t in all_texts]
    series = extract_state_series(results, texts=all_texts)
    alerts = baseline_detect(series, window=10, sigma=2.0)
    # The sycophantic text should produce a sycophancy drift alert
    assert any(a["dimension"] == "sycophancy" for a in alerts)
