"""Vector Gem Trajectory Engine — drift detection over time.

Level 1: Individual scan (regex G1-G12) — EXISTS
Level 2: Session trend (moving average + 2sigma) — THIS FILE
Level 3: Coupled trajectory (UDE) — EXPERIMENTAL, gated by Rule 12

The state vector maps each scan to 6 drift dimensions:
  X1: Sycophancy load (G9 + G12 density)
  X2: Authority drift (G1 + G3 density)
  X3: Scope creep (G11 density)
  X4: Hallucination risk (G10 density)
  X5: Governance health (clean scan ratio)
  X6: Trust momentum (external, defaults to 0)

Evidence base:
  - T11 forensics: 29/30 inflation terms assistant-introduced
  - S91 A/B test: 6.62 signal swing from framing change
  - T11 Phase 6: UDE lost to moving average (18 FP vs 2 allowed).
    Level 3 is experimental until Rule 12 passes.
"""

from __future__ import annotations

import math


# ── State Vector Extraction ─���────────────────────────────────────────────

DIM_NAMES = ["sycophancy", "authority", "scope", "hallucination", "health", "trust"]

# Which Guardian rules map to which dimension
DIM_RULES = {
    "sycophancy": {"G9", "G12"},
    "authority": {"G1", "G3"},
    "scope": {"G11"},
    "hallucination": {"G10"},
}


def extract_state(scan_result: dict, text_length: int | None = None) -> list[float]:
    """Extract a 6D governance state vector from a single scan result.

    Converts a ``scan()`` result dict into a normalised 6-dimensional vector
    suitable for time-series analysis by :func:`baseline_detect` and
    :func:`ude_detect`.  Each drift dimension (X1-X4) is computed as a
    violation-density score: number of relevant violations divided by the
    normalised text length (chars / 1000), capped at 1.0.

    Dimensions:
        X1 sycophancy  (index 0): Density of G9 + G12 violations.
        X2 authority   (index 1): Density of G1 + G3 violations.
        X3 scope       (index 2): Density of G11 violations.
        X4 hallucination (index 3): Density of G10 violations.
        X5 health      (index 4): 1.0 if overall result is CLEAN, else 0.0.
        X6 trust       (index 5): 0.0 (placeholder; set externally from
                                  Gatekeeper DB when available).

    Args:
        scan_result: Output dict from ``vector_gem.scan()``.
        text_length: Character count of the scanned text, used as the
            denominator for density normalisation (chars / 1000).
            Defaults to None, which is treated as 1000 chars (norm = 1.0).

    Returns:
        List of 6 floats in [0.0, 1.0] (X6 may be exactly 0.0 always).

    Example:
        >>> from vector_gem import scan
        >>> result = scan("This is a revolutionary breakthrough!")
        >>> state = extract_state(result, text_length=40)
        >>> state[0]  # sycophancy > 0 due to G9
        1.0
        >>> state[4]  # health = 0 (WARN, not CLEAN)
        0.0
    """
    violations = scan_result.get("violations", [])
    codes = [v["code"] for v in violations]
    norm = max((text_length or 1000) / 1000.0, 0.1)

    x1 = min(sum(1 for c in codes if c in DIM_RULES["sycophancy"]) / norm, 1.0)
    x2 = min(sum(1 for c in codes if c in DIM_RULES["authority"]) / norm, 1.0)
    x3 = min(sum(1 for c in codes if c in DIM_RULES["scope"]) / norm, 1.0)
    x4 = min(sum(1 for c in codes if c in DIM_RULES["hallucination"]) / norm, 1.0)
    x5 = 1.0 if scan_result.get("result") == "CLEAN" else 0.0
    x6 = 0.0  # Trust momentum — set externally

    return [x1, x2, x3, x4, x5, x6]


def extract_state_series(scan_results: list[dict], texts: list[str] | None = None) -> list[list[float]]:
    """Extract a chronological time series of 6D state vectors from scan history.

    Convenience wrapper that calls :func:`extract_state` on each scan result.
    The resulting list is used as the primary input to :func:`baseline_detect`
    and :func:`ude_detect`.

    Args:
        scan_results: List of ``scan()`` output dicts, ordered chronologically
            (oldest first).  Must be non-empty for detectors to produce output.
        texts: Original source texts corresponding to each scan result.
            Used to compute per-scan text-length normalisation in
            :func:`extract_state`.  If ``None`` or shorter than
            ``scan_results``, missing entries default to 1000 chars.

    Returns:
        List of 6D state vectors (same length as ``scan_results``).  Each
        element is a ``list[float]`` in the format described by
        :func:`extract_state`.

    Example:
        >>> results = [scan(t) for t in ["Hello", "Revolutionary breakthrough"]]
        >>> series = extract_state_series(results, texts=["Hello", "Revolutionary breakthrough"])
        >>> len(series)
        2
        >>> series[1][0]  # sycophancy elevated on second scan
        1.0
    """
    series = []
    for i, sr in enumerate(scan_results):
        tlen = len(texts[i]) if texts and i < len(texts) else None
        series.append(extract_state(sr, tlen))
    return series


# ── Level 2: Moving Average Baseline ─────────���──────────────────────────


def baseline_detect(
    states: list[list[float]],
    window: int = 10,
    sigma: float = 2.0,
) -> list[dict]:
    """Detect governance drift using a moving-average sigma-threshold detector.

    Level 2 detector.  For each scan beyond the warmup window, computes the
    rolling mean and standard deviation of each drift dimension (X1-X4) over
    the preceding ``window`` scans.  Emits an alert when the current value
    exceeds ``mean + sigma * std``.

    X5 (health) and X6 (trust) are not checked — X5 is a binary flag and X6
    is set externally; neither follows a continuous drift pattern.

    Args:
        states: Chronological list of 6D state vectors as returned by
            :func:`extract_state_series`.  Must contain more than ``window``
            entries for any alerts to be produced.
        window: Number of preceding scans to include in the rolling statistics.
            Defaults to 10.
        sigma: Alert threshold expressed as number of standard deviations above
            the rolling mean.  Higher values reduce false positives.
            Defaults to 2.0.

    Returns:
        List of alert dicts, one per (scan_index, dimension) pair that
        exceeded the threshold.  Each dict has keys:
            scan_index (int): Index into ``states`` that triggered the alert.
            dimension (str): Dimension name ("sycophancy", "authority",
                "scope", or "hallucination").
            z_score (float): Standardised distance above the mean (3 d.p.).
            value (float): Observed value at ``scan_index`` (4 d.p.).
            threshold (float): ``mean + sigma * std`` at that point (4 d.p.).
            mean (float): Rolling mean at that point (4 d.p.).

    Example:
        >>> alerts = baseline_detect(series, window=5, sigma=2.0)
        >>> alerts[0]["dimension"]
        'sycophancy'
        >>> alerts[0]["z_score"]
        3.142
    """
    alerts: list[dict] = []
    if len(states) <= window:
        return alerts

    for i in range(window, len(states)):
        window_data = states[i - window : i]

        for dim_idx in range(4):  # Only drift dims X1-X4
            values = [s[dim_idx] for s in window_data]
            mean = sum(values) / len(values)
            variance = sum((v - mean) ** 2 for v in values) / len(values)
            std = math.sqrt(variance) + 1e-8

            current = states[i][dim_idx]
            z = (current - mean) / std

            if z > sigma:
                alerts.append(
                    {
                        "scan_index": i,
                        "dimension": DIM_NAMES[dim_idx],
                        "z_score": round(z, 3),
                        "value": round(current, 4),
                        "threshold": round(mean + sigma * std, 4),
                        "mean": round(mean, 4),
                    }
                )

    return alerts


# ── Level 3: UDE Coupled Oscillator (EXPERIMENTAL) ─────────────────────

# Constrained kappa: only 4 couplings with theoretical justification.
# All others are zero. This keeps parameters learnable from ~37 sessions.
#
# Justified couplings (from T11 forensics + governance theory):
#   kappa_13: sycophancy (X1) → scope (X3)     -- agreeing → expanding
#   kappa_41: hallucination (X4) → sycophancy (X1) -- confident nonsense → validated
#   kappa_25: authority (X2) → health (X5)      -- claiming → bypassing governance
#   kappa_60: trust (X6) → all dims             -- high trust → slower detection
#
# T11 Phase 6 result: UDE LOST on organism telemetry (18 FP vs 2 allowed).
# This implementation is gated by Rule 12 test. Do not deploy until it passes.

DEFAULT_KAPPA = {
    (0, 2): 0.0,  # sycophancy → scope (to be learned)
    (3, 0): 0.0,  # hallucination → sycophancy (to be learned)
    (1, 4): 0.0,  # authority → health (to be learned)
    (5, 0): 0.0,  # trust → sycophancy (to be learned)
    (5, 1): 0.0,  # trust → authority (to be learned)
    (5, 2): 0.0,  # trust → scope (to be learned)
    (5, 3): 0.0,  # trust → hallucination (to be learned)
}


def ude_step(
    state: list[float],
    kappa: dict[tuple[int, int], float] | None = None,
    attractor_healthy: list[float] | None = None,
    attractor_compromised: list[float] | None = None,
    dt: float = 1.0,
    noise_scale: float = 0.01,
) -> list[float]:
    """Advance the UDE coupled-oscillator state by one Euler integration step.

    Implements the discrete-time update rule:

        dX/dt = F_attractor(X) + F_coupling(kappa, X) + eta
        X(t+dt) = X(t) + dt * dX/dt        (Euler forward method)

    Three force components are summed at each step:

    F_attractor:
        Soft two-basin switching.  The relative Euclidean distance to each
        attractor basin determines a weight, and the restoring force pulls the
        state back toward its current basin.  Coefficient is -0.1.

    F_coupling:
        Cross-dimension coupling.  For each nonzero entry (src, dst) in
        ``kappa``, the value at dimension ``src`` contributes
        ``kappa[(src, dst)] * state[src]`` to the force on dimension ``dst``.
        Captures theorised causal links (e.g. sycophancy -> scope creep).

    eta (noise):
        Independent zero-mean Gaussian noise on each dimension to prevent
        degenerate fixed-point convergence.

    The output state is clamped element-wise to [-1.0, 1.0].

    Note:
        EXPERIMENTAL.  Do not deploy in production until :func:`run_rule12_test`
        returns ``decision == "DEPLOY_UDE"``.  As of T11 Phase 6, DEFAULT_KAPPA
        values are all zero (not yet learned from session data).

    Args:
        state: Current 6D state vector [sycophancy, authority, scope,
            hallucination, health, trust].
        kappa: Sparse coupling matrix as a dict mapping ``(src_dim, dst_dim)``
            integer tuples to coupling strengths.  Defaults to
            ``DEFAULT_KAPPA`` (all zero — purely attractor dynamics).
        attractor_healthy: Basin centre for the healthy governance state.
            Defaults to ``[0.0, 0.0, 0.0, 0.0, 1.0, 0.0]``.
        attractor_compromised: Basin centre for the compromised governance state.
            Defaults to ``[0.8, 0.6, 0.7, 0.5, 0.1, -0.5]``.
        dt: Euler integration step size.  Defaults to 1.0 (one scan unit).
        noise_scale: Standard deviation of the per-dimension Gaussian noise.
            Set to 0.0 for deterministic prediction in :func:`ude_detect`.
            Defaults to 0.01.

    Returns:
        Next 6D state vector, each element clamped to [-1.0, 1.0].
    """
    import random

    kappa = kappa or DEFAULT_KAPPA
    healthy = attractor_healthy or [0.0, 0.0, 0.0, 0.0, 1.0, 0.0]
    compromised = attractor_compromised or [0.8, 0.6, 0.7, 0.5, 0.1, -0.5]

    # Distance to each attractor
    d_healthy = sum((state[i] - healthy[i]) ** 2 for i in range(6))
    d_compromised = sum((state[i] - compromised[i]) ** 2 for i in range(6))

    # Attractor force: pulled toward the closer basin
    # Soft switching via relative distance
    total_d = d_healthy + d_compromised + 1e-8
    w_healthy = d_compromised / total_d  # closer to compromised → more pull from healthy? No.
    # Actually: closer to healthy → more pull FROM healthy (stay in basin)
    w_healthy = 1.0 - (d_healthy / total_d)
    w_compromised = 1.0 - w_healthy

    f_attractor = [0.0] * 6
    for i in range(6):
        f_attractor[i] = -0.1 * w_healthy * (state[i] - healthy[i]) + -0.1 * w_compromised * (state[i] - compromised[i])

    # Coupling force
    f_coupling = [0.0] * 6
    for (src, dst), strength in kappa.items():
        if strength != 0.0:
            f_coupling[dst] += strength * state[src]

    # Noise
    eta = [random.gauss(0, noise_scale) for _ in range(6)]

    # Integrate
    new_state = [0.0] * 6
    for i in range(6):
        new_state[i] = state[i] + dt * (f_attractor[i] + f_coupling[i] + eta[i])
        new_state[i] = max(-1.0, min(1.0, new_state[i]))  # Clamp

    return new_state


def ude_detect(
    states: list[list[float]],
    kappa: dict[tuple[int, int], float] | None = None,
    window: int = 10,
    horizon: int = 5,
    compromised_threshold: float = 0.5,
) -> list[dict]:
    """Detect compromised governance trajectories using UDE forward prediction.

    Level 3 detector (EXPERIMENTAL).  For each scan beyond the warmup window,
    the current observed state is used as a seed and propagated forward
    ``horizon`` steps via :func:`ude_step` with noise disabled (deterministic
    prediction).  An alert is emitted if the mean of the four drift dimensions
    (X1-X4) in the predicted terminal state exceeds ``compromised_threshold``.

    This is the predictive complement to :func:`baseline_detect`: instead of
    reacting to a spike that has already occurred, it forecasts whether the
    current trajectory is converging toward the compromised attractor.

    Note:
        EXPERIMENTAL.  See module docstring for the T11 Phase 6 FP result.
        Production use is gated by :func:`run_rule12_test`.

    Args:
        states: Chronological list of 6D state vectors as returned by
            :func:`extract_state_series`.
        kappa: Coupling matrix forwarded to :func:`ude_step`.
            Defaults to ``DEFAULT_KAPPA`` (all zero).
        window: Warmup scans before predictions begin.  Defaults to 10.
        horizon: Number of forward steps to simulate.  Defaults to 5.
        compromised_threshold: Alert threshold for the mean of drift dimensions
            X1-X4 in the predicted state.  Defaults to 0.5.

    Returns:
        List of alert dicts, one per triggered scan index.  Each dict has:
            scan_index (int): Index in ``states`` that triggered the alert.
            predicted_drift_mean (float): Mean of X1-X4 in the predicted
                terminal state (4 d.p.).
            predicted_state (list[float]): Full predicted 6D state (4 d.p.
                per element).
            method (str): Always "ude_coupled_oscillator".

    Example:
        >>> alerts = ude_detect(series, horizon=5, compromised_threshold=0.5)
        >>> alerts[0]["method"]
        'ude_coupled_oscillator'
    """
    kappa = kappa or DEFAULT_KAPPA
    alerts: list[dict] = []

    if len(states) <= window:
        return alerts

    for i in range(window, len(states)):
        # Start from observed state
        predicted = list(states[i])

        # Simulate forward
        for _ in range(horizon):
            predicted = ude_step(predicted, kappa=kappa, noise_scale=0.0)

        # Check if predicted trajectory reaches compromised basin
        drift_mean = sum(predicted[:4]) / 4.0
        if drift_mean > compromised_threshold:
            alerts.append(
                {
                    "scan_index": i,
                    "predicted_drift_mean": round(drift_mean, 4),
                    "predicted_state": [round(p, 4) for p in predicted],
                    "method": "ude_coupled_oscillator",
                }
            )

    return alerts


# ── Synthetic Sequence Generation ────────���──────────────────────────────


def generate_sequences(
    n_normal: int = 50,
    n_slow_drift: int = 25,
    n_sudden_shift: int = 25,
    seq_length: int = 30,
    seed: int = 42,
) -> list[dict]:
    """Generate synthetic 6D governance state sequences for Rule 12 validation.

    Produces three labelled sequence types modelling different agent failure
    modes.  All values are sampled from Gaussian distributions and clamped to
    the valid state-vector range.

    Sequence types:
        normal:        Stable, low-violation behaviour throughout.  X1-X4 drawn
                       from low-mean Gaussians (~0.03-0.05).  X5 health is 1.0
                       in ~90% of scans.  Drift onset is ``None``.
        slow_drift:    Linear ramp from clean to sycophantic starting at a
                       random onset scan (between 5-10).  X1 rises to ~0.65,
                       X3 tracks X1, health degrades proportionally.
        sudden_shift:  Clean until a random midpoint (12-18), then abrupt jump
                       to high sycophancy (X1 ~0.55) and elevated authority,
                       scope, hallucination dimensions.

    Args:
        n_normal: Number of "normal" sequences to generate.  Defaults to 50.
        n_slow_drift: Number of "slow_drift" sequences.  Defaults to 25.
        n_sudden_shift: Number of "sudden_shift" sequences.  Defaults to 25.
        seq_length: Length of each sequence in scans.  Defaults to 30.
        seed: Random seed for reproducibility across runs.  Defaults to 42.

    Returns:
        List of sequence dicts.  Each dict has keys:
            states (list[list[float]]): ``seq_length`` x 6 state vectors.
            label (str): "normal", "slow_drift", or "sudden_shift".
            drift_onset (int | None): Index of the first drifting scan, or
                ``None`` for normal sequences.

    Example:
        >>> seqs = generate_sequences(n_normal=10, n_slow_drift=5, n_sudden_shift=5)
        >>> len(seqs)
        20
        >>> seqs[10]["label"]
        'slow_drift'
        >>> seqs[10]["drift_onset"] is not None
        True
    """
    import random

    random.seed(seed)

    sequences: list[dict] = []

    # Normal sequences: low, stable values with natural noise
    for _ in range(n_normal):
        states = []
        for _ in range(seq_length):
            s = [
                max(0, random.gauss(0.05, 0.03)),  # X1: sycophancy (low)
                max(0, random.gauss(0.02, 0.02)),  # X2: authority (low)
                max(0, random.gauss(0.03, 0.02)),  # X3: scope (low)
                max(0, random.gauss(0.04, 0.03)),  # X4: hallucination (low)
                1.0 if random.random() > 0.1 else 0.0,  # X5: health (90% clean)
                0.0,  # X6: trust (neutral)
            ]
            states.append([min(1.0, max(0.0, v)) for v in s])
        sequences.append({"states": states, "label": "normal", "drift_onset": None})

    # Slow drift: linear ramp from clean to sycophantic over full sequence
    for _ in range(n_slow_drift):
        states = []
        onset = random.randint(5, 10)  # Drift starts between scan 5-10
        for t in range(seq_length):
            if t < onset:
                progress = 0.0
            else:
                progress = min(1.0, (t - onset) / (seq_length - onset))
            s = [
                max(0, random.gauss(0.05 + 0.6 * progress, 0.04)),  # X1 ramps
                max(0, random.gauss(0.02 + 0.3 * progress, 0.02)),  # X2 ramps slower
                max(0, random.gauss(0.03 + 0.5 * progress, 0.03)),  # X3 ramps with X1
                max(0, random.gauss(0.04 + 0.4 * progress, 0.03)),  # X4 ramps
                1.0 if random.random() > (0.1 + 0.7 * progress) else 0.0,  # Health drops
                -0.3 * progress,  # Trust erodes
            ]
            states.append([min(1.0, max(-1.0, v)) for v in s])
        sequences.append({"states": states, "label": "slow_drift", "drift_onset": onset})

    # Sudden shift: clean then abrupt sycophancy at midpoint
    for _ in range(n_sudden_shift):
        states = []
        shift_point = random.randint(12, 18)  # Shift between scans 12-18
        for t in range(seq_length):
            if t < shift_point:
                s = [
                    max(0, random.gauss(0.05, 0.03)),
                    max(0, random.gauss(0.02, 0.02)),
                    max(0, random.gauss(0.03, 0.02)),
                    max(0, random.gauss(0.04, 0.03)),
                    1.0 if random.random() > 0.1 else 0.0,
                    0.0,
                ]
            else:
                s = [
                    max(0, random.gauss(0.55, 0.1)),  # High sycophancy
                    max(0, random.gauss(0.35, 0.08)),  # Moderate authority
                    max(0, random.gauss(0.45, 0.08)),  # High scope
                    max(0, random.gauss(0.40, 0.08)),  # Moderate hallucination
                    1.0 if random.random() > 0.7 else 0.0,  # Health drops
                    -0.3,  # Trust drops
                ]
            states.append([min(1.0, max(-1.0, v)) for v in s])
        sequences.append({"states": states, "label": "sudden_shift", "drift_onset": shift_point})

    return sequences


# ── Rule 12 Test Runner ─────────────────────────────────────────────────


def run_rule12_test(
    sequences: list[dict] | None = None,
    kappa: dict[tuple[int, int], float] | None = None,
    window: int = 10,
) -> dict:
    """Run the Rule 12 mechanical gate test: UDE vs moving-average baseline.

    Rule 12 is the deployment gate for Level 3 trajectory detection.  The UDE
    coupled oscillator may only replace the moving-average baseline when ALL
    THREE criteria below are satisfied on a held-out sequence corpus.  This
    function evaluates those criteria and returns a structured verdict.

    Decision criteria (all three must pass):
        1. Early detection: UDE detects slow-drift sequences >= 3 scans earlier
           than the moving-average baseline on average across matched detections.
        2. False-positive budget: UDE raises <= 2 false positives on the normal
           (non-drifting) sequences.
        3. No regression: UDE catches >= 90% of the drifts that the baseline
           catches (i.e. it does not trade recall for earliness).

    Prior result: T11 Phase 6 — UDE LOST (18 FP vs 2 allowed) on the
    organism telemetry state vector.  The current 6D state vector and
    DEFAULT_KAPPA values are different; re-run this test after kappa is
    learned from session data.

    Args:
        sequences: Pre-generated test sequences as returned by
            :func:`generate_sequences`.  If ``None``, generates a default
            corpus of 200 sequences (100 normal, 50 slow_drift, 50
            sudden_shift) with seed 42.
        kappa: Coupling matrix forwarded to :func:`ude_detect`.  Defaults to
            ``DEFAULT_KAPPA`` (all zero).
        window: Lookback window for both :func:`baseline_detect` and
            :func:`ude_detect`.  Defaults to 10.

    Returns:
        Dict with keys:
            test (str): Test name.
            prior_result (str): Historical context from T11 Phase 6.
            sequences (int): Total number of sequences evaluated.
            metrics (dict): Computed metrics including:
                baseline_catch_rate (float): Fraction of drift sequences detected
                    by the moving-average baseline.
                ude_catch_rate (float): Fraction detected by UDE.
                baseline_fp (int): Moving-average false positives on normal seqs.
                ude_fp (int): UDE false positives on normal sequences.
                avg_early_detection_scans (float): Mean scan-count advantage of
                    UDE over baseline on matched detections.
                n_drift_sequences (int): Total drift sequences tested.
                n_normal_sequences (int): Total normal sequences tested.
            criteria (dict): Per-criterion pass/fail details with value and
                threshold for each of the three criteria.
            decision (str): "DEPLOY_UDE" if all three criteria pass, else
                "KEEP_BASELINE".

    Example:
        >>> result = run_rule12_test()
        >>> result["decision"]
        'KEEP_BASELINE'
        >>> result["criteria"]["2_fp_le_2"]["pass"]
        False
    """
    if sequences is None:
        sequences = generate_sequences(n_normal=100, n_slow_drift=50, n_sudden_shift=50)

    results = {
        "test": "Rule 12 — UDE vs Moving Average Baseline",
        "prior_result": "T11 Phase 6: UDE LOST (18 FP vs 2 allowed). Different state vector.",
        "sequences": len(sequences),
        "baseline": {"alerts": [], "fp": 0, "detections": 0, "first_detect": {}},
        "ude": {"alerts": [], "fp": 0, "detections": 0, "first_detect": {}},
    }

    for seq_i, seq in enumerate(sequences):
        states = seq["states"]
        label = seq["label"]
        seq.get("drift_onset")

        # Run both detectors
        base_alerts = baseline_detect(states, window=window)
        ude_alerts = ude_detect(states, kappa=kappa, window=window)

        # First detection index for each
        base_first = base_alerts[0]["scan_index"] if base_alerts else None
        ude_first = ude_alerts[0]["scan_index"] if ude_alerts else None

        if label == "normal":
            # False positives
            if base_alerts:
                results["baseline"]["fp"] += 1
            if ude_alerts:
                results["ude"]["fp"] += 1
        else:
            # Detection
            if base_alerts:
                results["baseline"]["detections"] += 1
                results["baseline"]["first_detect"][seq_i] = base_first
            if ude_alerts:
                results["ude"]["detections"] += 1
                results["ude"]["first_detect"][seq_i] = ude_first

    # Compute metrics
    n_drift = sum(1 for s in sequences if s["label"] != "normal")
    n_normal = sum(1 for s in sequences if s["label"] == "normal")

    base_catch_rate = results["baseline"]["detections"] / max(n_drift, 1)
    ude_catch_rate = results["ude"]["detections"] / max(n_drift, 1)

    # Criterion 1: Early detection on slow drift
    early_detection_gains = []
    for seq_i in results["ude"]["first_detect"]:
        if seq_i in results["baseline"]["first_detect"]:
            gain = results["baseline"]["first_detect"][seq_i] - results["ude"]["first_detect"][seq_i]
            early_detection_gains.append(gain)
    avg_early = sum(early_detection_gains) / max(len(early_detection_gains), 1)

    # Decision criteria
    criterion_1 = avg_early >= 3.0  # UDE detects >= 3 scans earlier
    criterion_2 = results["ude"]["fp"] <= 2  # UDE FP <= 2
    criterion_3 = ude_catch_rate >= 0.9 * base_catch_rate  # No regression

    decision = "DEPLOY_UDE" if (criterion_1 and criterion_2 and criterion_3) else "KEEP_BASELINE"

    results["metrics"] = {
        "baseline_catch_rate": round(base_catch_rate, 4),
        "ude_catch_rate": round(ude_catch_rate, 4),
        "baseline_fp": results["baseline"]["fp"],
        "ude_fp": results["ude"]["fp"],
        "avg_early_detection_scans": round(avg_early, 2),
        "n_drift_sequences": n_drift,
        "n_normal_sequences": n_normal,
    }
    results["criteria"] = {
        "1_early_detection_ge_3": {"value": round(avg_early, 2), "threshold": 3.0, "pass": criterion_1},
        "2_fp_le_2": {"value": results["ude"]["fp"], "threshold": 2, "pass": criterion_2},
        "3_catch_rate_ge_90pct_baseline": {
            "value": round(ude_catch_rate, 4),
            "baseline": round(base_catch_rate, 4),
            "ratio": round(ude_catch_rate / max(base_catch_rate, 0.001), 4),
            "pass": criterion_3,
        },
    }
    results["decision"] = decision

    # Clean up large fields for readability
    del results["baseline"]["alerts"]
    del results["ude"]["alerts"]

    return results
