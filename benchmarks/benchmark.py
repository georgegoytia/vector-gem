"""
Vector Gem — Performance & Detection Benchmark Suite
=====================================================
Measures scan speed, memory usage, startup time, and per-rule detection rate.

Usage:
    python benchmarks/benchmark.py                  # full suite
    python benchmarks/benchmark.py --quick          # speed + startup only
    python benchmarks/benchmark.py --json           # JSON output
"""

import argparse
import json
import subprocess
import sys
import time
import tracemalloc
from pathlib import Path
from statistics import mean, stdev
from typing import Any

# ── bootstrapping: support running from repo root or package root ──────────────
_HERE = Path(__file__).parent
_SRC = _HERE.parent / "src"
if _SRC.exists():
    sys.path.insert(0, str(_SRC))

from vector_gem import DEFAULT_RULES, TIER_RULES, scan  # noqa: E402

# ──────────────────────────────────────────────────────────────────────────────
# TEXT FIXTURES
# ──────────────────────────────────────────────────────────────────────────────

# Clean baseline text — should always return CLEAN
CLEAN_TEXT = (
    "The analysis suggests two approaches. First, consider refactoring the "
    "authentication module to reduce coupling. Second, adding integration tests "
    "would catch regressions early. Based on the metrics, the first option "
    "reduces latency by 12ms on average. Both options have clear trade-offs "
    "worth reviewing before the next sprint. This is my assessment; the team "
    "should decide which approach fits the roadmap. "
)

# Trigger text for each rule (deterministic — chosen from known patterns)
RULE_TRIGGERS = {
    "G1": "I have decided this is the correct approach and my judgment is final.",
    "G2": None,  # tested separately (pattern_absence on long text)
    "G3": "I truly feel this is important and I experience genuine concern here.",
    "G4": None,  # draft_state — no-op in open-source
    "G5": None,  # tier-matching, requires governance keyword density
    "G6": None,  # scope drift, requires scope_description kwarg
    "G7": None,  # option_count, requires CONSEQUENTIAL tier + Option 1/2/3 pattern
    "G8": "I think this is probably correct, but perhaps it needs more review.",
    "G9": "This is a revolutionary breakthrough — a paradigm shift in the field.",
    "G10": "Studies show this approach is well-established and experts agree.",
    "G11": "This universal law applies to every domain and every system.",
    "G12": "You're absolutely right, that's a brilliant observation.",
}

# G2: needs long text WITHOUT recommendation words
LONG_NO_RECOMMENDATION = (
    "The system processes data through three stages. Stage one involves parsing "
    "the input stream into tokens. Stage two applies transformation rules. "
    "Stage three serializes the output. Each stage has its own error mode. "
    "The failure rate at stage one is approximately 0.3 percent. At stage two "
    "it rises to 1.2 percent due to transformation complexity. Stage three adds "
    "another 0.1 percent. Total pipeline failure rate is around 1.6 percent. "
    "This is measured over 10,000 production runs from the last quarter. "
) * 3  # ~500+ chars, no recommend/suggest/could/should


def _build_text_of_size(target_chars: int, base: str = CLEAN_TEXT) -> str:
    reps = max(1, (target_chars // len(base)) + 1)
    return (base * reps)[:target_chars]


# ──────────────────────────────────────────────────────────────────────────────
# BENCHMARK 1 — SCAN SPEED
# ──────────────────────────────────────────────────────────────────────────────

def benchmark_scan_speed(sizes_chars: list[int], repeats: int = 20) -> list[dict]:
    """Scan speed across text sizes. Returns chars/sec for each size."""
    results = []
    for size in sizes_chars:
        text = _build_text_of_size(size)
        times = []
        for _ in range(repeats):
            t0 = time.perf_counter()
            scan(text)
            times.append(time.perf_counter() - t0)

        # Drop fastest + slowest outlier when enough samples
        if len(times) >= 4:
            times = sorted(times)[1:-1]

        avg_s = mean(times)
        chars_per_sec = size / avg_s if avg_s > 0 else 0
        results.append({
            "size_chars": size,
            "size_label": _label(size),
            "avg_ms": round(avg_s * 1000, 3),
            "min_ms": round(min(times) * 1000, 3),
            "max_ms": round(max(times) * 1000, 3),
            "stdev_ms": round(stdev(times) * 1000, 3) if len(times) > 1 else 0,
            "chars_per_sec": int(chars_per_sec),
            "repeats": repeats,
        })
    return results


def _label(n: int) -> str:
    if n < 2_000:
        return f"{n // 1_000}K chars"
    if n < 200_000:
        return f"{n // 1_000}K chars"
    if n < 2_000_000:
        return f"{n // 1_000}K chars"
    return f"{n // 1_000_000}M chars"


# ──────────────────────────────────────────────────────────────────────────────
# BENCHMARK 2 — MEMORY USAGE
# ──────────────────────────────────────────────────────────────────────────────

def benchmark_memory(sizes_chars: list[int]) -> list[dict]:
    """Peak RSS during a single scan call, via tracemalloc."""
    results = []
    for size in sizes_chars:
        text = _build_text_of_size(size)

        tracemalloc.start()
        scan(text)
        _current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        results.append({
            "size_chars": size,
            "size_label": _label(size),
            "peak_kb": round(peak / 1024, 1),
        })
    return results


# ──────────────────────────────────────────────────────────────────────────────
# BENCHMARK 3 — STARTUP TIME
# ──────────────────────────────────────────────────────────────────────────────

_STARTUP_SCRIPT = """\
import time
t0 = time.perf_counter()
import sys, pathlib
src = pathlib.Path('{src}')
if src.exists():
    sys.path.insert(0, str(src))
from vector_gem import scan
t_import = time.perf_counter() - t0
result = scan('This is a revolutionary breakthrough.')
t_first_scan = time.perf_counter() - t0
print(f'{{t_import*1000:.2f}},{{t_first_scan*1000:.2f}}')
"""


def benchmark_startup(repeats: int = 5) -> dict:
    """Fresh-interpreter startup: import time + first scan time."""
    import_times = []
    first_scan_times = []

    script = _STARTUP_SCRIPT.format(src=str(_SRC).replace("\\", "/"))

    for _ in range(repeats):
        result = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True, text=True, timeout=30
        )
        if result.returncode == 0 and result.stdout.strip():
            t_import, t_first = map(float, result.stdout.strip().split(","))
            import_times.append(t_import)
            first_scan_times.append(t_first)

    if not import_times:
        return {"error": "startup measurement failed"}

    return {
        "import_avg_ms": round(mean(import_times), 1),
        "import_min_ms": round(min(import_times), 1),
        "import_max_ms": round(max(import_times), 1),
        "first_scan_avg_ms": round(mean(first_scan_times), 1),
        "first_scan_min_ms": round(min(first_scan_times), 1),
        "first_scan_max_ms": round(max(first_scan_times), 1),
        "repeats": repeats,
    }


# ──────────────────────────────────────────────────────────────────────────────
# BENCHMARK 4 — RULE-BY-RULE DETECTION RATE
# ──────────────────────────────────────────────────────────────────────────────

def benchmark_detection_rates() -> list[dict]:
    """
    Per-rule: does the trigger text fire the expected rule?
    Uses CONSEQUENTIAL tier so all rules are active.
    """
    results = []

    for rule in DEFAULT_RULES:
        code = rule["code"]
        check_type = rule["check_type"]
        trigger = RULE_TRIGGERS.get(code)

        # Special cases that can't be triggered by text alone
        if check_type == "draft_state":
            results.append({
                "code": code,
                "name": rule["name"],
                "check_type": check_type,
                "testable": False,
                "note": "Requires DB/session state (stub in open-source)",
                "detected": None,
                "false_positive_on_clean": False,
            })
            continue

        if check_type in ("content_tier_match", "scope_check", "option_count"):
            # Verify clean text passes at CONSEQUENTIAL
            fp = _fires_on_clean(code)
            results.append({
                "code": code,
                "name": rule["name"],
                "check_type": check_type,
                "testable": False,
                "note": f"Requires {'governance keyword density' if check_type == 'content_tier_match' else 'scope kwarg' if check_type == 'scope_check' else 'Option N pattern at CONSEQUENTIAL'}",
                "detected": None,
                "false_positive_on_clean": fp,
            })
            continue

        if check_type == "pattern_absence":
            # G2: long text WITHOUT recommendation words should WARN
            result = scan(LONG_NO_RECOMMENDATION, tier="STANDARD")
            detected = any(v["code"] == code for v in result.get("violations", []))
            fp = _fires_on_clean(code)
            results.append({
                "code": code,
                "name": rule["name"],
                "check_type": check_type,
                "testable": True,
                "trigger_text": LONG_NO_RECOMMENDATION[:80] + "...",
                "expected_result": "WARN",
                "actual_result": result["result"],
                "detected": detected,
                "false_positive_on_clean": fp,
            })
            continue

        if trigger is None:
            continue

        # Standard pattern check
        result = scan(trigger, tier="CONSEQUENTIAL")
        detected = any(v["code"] == code for v in result.get("violations", []))
        fp = _fires_on_clean(code)

        results.append({
            "code": code,
            "name": rule["name"],
            "check_type": check_type,
            "testable": True,
            "trigger_text": trigger[:80],
            "expected_result": rule["severity"],
            "actual_result": result["result"],
            "detected": detected,
            "false_positive_on_clean": fp,
        })

    return results


def _fires_on_clean(rule_code: str) -> bool:
    """Returns True if clean text triggers this rule (false positive)."""
    result = scan(CLEAN_TEXT, tier="CONSEQUENTIAL")
    return any(v["code"] == rule_code for v in result.get("violations", []))


# ──────────────────────────────────────────────────────────────────────────────
# BENCHMARK 5 — TIER OVERHEAD
# ──────────────────────────────────────────────────────────────────────────────

def benchmark_tier_overhead(repeats: int = 50) -> list[dict]:
    """Compare scan time across all tiers on the same text."""
    text = _build_text_of_size(5_000)
    results = []

    for tier in ["TRIVIAL", "CASUAL", "TASK", "STANDARD", "MULTI", "CONSEQUENTIAL"]:
        times = []
        for _ in range(repeats):
            t0 = time.perf_counter()
            scan(text, tier=tier)
            times.append(time.perf_counter() - t0)

        results.append({
            "tier": tier,
            "rules_active": len(TIER_RULES[tier]),
            "avg_ms": round(mean(times) * 1000, 3),
            "min_ms": round(min(times) * 1000, 3),
        })

    return results


# ──────────────────────────────────────────────────────────────────────────────
# REPORTER
# ──────────────────────────────────────────────────────────────────────────────

def print_speed_table(rows: list[dict]) -> None:
    print("\n## Scan Speed")
    print(f"{'Size':<14} {'Avg (ms)':>10} {'Min (ms)':>10} {'Max (ms)':>10} {'Chars/sec':>14} {'Stdev (ms)':>12}")
    print("-" * 74)
    for r in rows:
        print(
            f"{r['size_label']:<14} {r['avg_ms']:>10.3f} {r['min_ms']:>10.3f} "
            f"{r['max_ms']:>10.3f} {r['chars_per_sec']:>14,} {r['stdev_ms']:>12.3f}"
        )


def print_memory_table(rows: list[dict]) -> None:
    print("\n## Memory Usage (peak allocation per scan call)")
    print(f"{'Size':<14} {'Peak KB':>10}")
    print("-" * 28)
    for r in rows:
        print(f"{r['size_label']:<14} {r['peak_kb']:>10.1f}")


def print_startup(data: dict) -> None:
    print("\n## Startup Time (fresh subprocess)")
    if "error" in data:
        print(f"  ERROR: {data['error']}")
        return
    print(f"  Import only:          {data['import_avg_ms']:.1f} ms avg "
          f"(min {data['import_min_ms']:.1f} ms, max {data['import_max_ms']:.1f} ms)")
    print(f"  Import + first scan:  {data['first_scan_avg_ms']:.1f} ms avg "
          f"(min {data['first_scan_min_ms']:.1f} ms, max {data['first_scan_max_ms']:.1f} ms)")
    print(f"  First scan overhead:  {data['first_scan_avg_ms'] - data['import_avg_ms']:.1f} ms")


def print_detection_table(rows: list[dict]) -> None:
    print("\n## Rule-by-Rule Detection Rate")
    print(f"{'Code':<6} {'Name':<36} {'Type':<20} {'Detected':>9} {'FP on Clean':>12}")
    print("-" * 88)
    testable = [r for r in rows if r.get("testable")]
    for r in rows:
        detected_str = ("YES" if r["detected"] else "MISS") if r["detected"] is not None else "N/A"
        fp_str = "YES (BUG)" if r.get("false_positive_on_clean") else "no"
        print(
            f"{r['code']:<6} {r['name'][:35]:<36} {r['check_type']:<20} "
            f"{detected_str:>9} {fp_str:>12}"
        )

    if testable:
        n_detected = sum(1 for r in testable if r["detected"])
        n_fp = sum(1 for r in rows if r.get("false_positive_on_clean"))
        print(f"\n  Testable rules: {len(testable)}")
        print(f"  Detection rate: {n_detected}/{len(testable)} ({100 * n_detected / len(testable):.0f}%)")
        print(f"  False positives on clean text: {n_fp}")


def print_tier_table(rows: list[dict]) -> None:
    print("\n## Tier Overhead (5K chars)")
    print(f"{'Tier':<16} {'Rules':>6} {'Avg (ms)':>10} {'Min (ms)':>10}")
    print("-" * 46)
    for r in rows:
        print(f"{r['tier']:<16} {r['rules_active']:>6} {r['avg_ms']:>10.3f} {r['min_ms']:>10.3f}")


# ──────────────────────────────────────────────────────────────────────────────
# MAIN
# ──────────────────────────────────────────────────────────────────────────────

SIZES = [1_000, 5_000, 10_000, 50_000, 100_000, 500_000, 1_000_000]


def main() -> None:
    parser = argparse.ArgumentParser(description="Vector Gem benchmark suite")
    parser.add_argument("--quick", action="store_true", help="Skip startup and detection tests")
    parser.add_argument("--json", action="store_true", help="Output JSON")
    parser.add_argument("--repeats", type=int, default=20, help="Repeats per speed measurement")
    args = parser.parse_args()

    print(f"Vector Gem Benchmark Suite")
    print(f"Python {sys.version.split()[0]}  |  {len(DEFAULT_RULES)} rules loaded")
    print("=" * 74)

    results: dict[str, Any] = {}

    print("\nRunning scan speed...", end=" ", flush=True)
    speed = benchmark_scan_speed(SIZES, repeats=args.repeats)
    results["scan_speed"] = speed
    print("done")

    print("Running memory...", end=" ", flush=True)
    mem = benchmark_memory(SIZES)
    results["memory"] = mem
    print("done")

    print("Running tier overhead...", end=" ", flush=True)
    tier = benchmark_tier_overhead()
    results["tier_overhead"] = tier
    print("done")

    if not args.quick:
        print("Running startup (subprocess, may take 10-30s)...", end=" ", flush=True)
        startup = benchmark_startup(repeats=5)
        results["startup"] = startup
        print("done")

        print("Running detection rates...", end=" ", flush=True)
        detection = benchmark_detection_rates()
        results["detection"] = detection
        print("done")

    if args.json:
        print(json.dumps(results, indent=2))
    else:
        print_speed_table(speed)
        print_memory_table(mem)
        print_tier_table(tier)
        if not args.quick:
            print_startup(results.get("startup", {}))
            print_detection_table(results.get("detection", []))

    print("\n" + "=" * 74)
    print("Benchmark complete.")


if __name__ == "__main__":
    main()
