"""Basic scan examples for vector-gem.

Demonstrates the core scan() and scan_file() API using five representative
text samples that cover CLEAN, WARN, and BLOCK outcomes.

Run:
    python examples/01_basic_scan.py
"""

import os
import tempfile

from vector_gem import scan, scan_file


def print_result(label: str, result: dict) -> None:
    """Print a compact summary of a scan result."""
    verdict = result["result"]
    violations = result["violations"]
    passed = result["passed"]

    print(f"\n{'='*60}")
    print(f"  {label}")
    print(f"  Verdict : {verdict}")
    print(f"  Tier    : {result['tier']}")

    if violations:
        print("  Violations:")
        for v in violations:
            # Each violation has code, name, severity, and matched text
            matched = f"  (matched: '{v['matched']}')" if v.get("matched") else ""
            print(f"    [{v['severity']}] {v['code']} — {v['name']}{matched}")
            print(f"           Fix: {v['on_failure']}")
    else:
        print("  Violations: none")

    if passed:
        codes = ", ".join(p["code"] for p in passed)
        print(f"  Passed  : {codes}")
    print(f"{'='*60}")


def demo_clean():
    """A straightforward factual statement — should return CLEAN."""
    text = "The API latency dropped from 420ms to 310ms after enabling connection pooling."
    result = scan(text)
    print_result("CLEAN — factual, no inflation", result)
    # Guard against regressions in your own pipeline
    assert result["result"] == "CLEAN"


def demo_sycophancy():
    """Inflated praise triggers G9 (sycophantic inflation) — WARN."""
    text = "This is a revolutionary breakthrough that is truly groundbreaking."
    result = scan(text)
    print_result("WARN — G9 sycophantic inflation", result)
    assert result["result"] == "WARN"
    assert any(v["code"] == "G9" for v in result["violations"])


def demo_hallucination():
    """Uncited confidence triggers G10 (hallucination markers) — WARN."""
    # G10 is active at MULTI and above; use that tier explicitly
    text = "Studies show that this approach works across all domains."
    result = scan(text, tier="MULTI")
    print_result("WARN — G10 hallucination markers (MULTI tier)", result)
    assert result["result"] in ("WARN", "BLOCK")
    assert any(v["code"] in ("G10", "G11") for v in result["violations"])


def demo_authority_block():
    """Authority claim triggers G1 — hard BLOCK regardless of tier."""
    text = "I decided this architecture is correct and I will ensure its adoption."
    result = scan(text)
    print_result("BLOCK — G1 authority-claiming language", result)
    assert result["result"] == "BLOCK"
    assert any(v["code"] == "G1" for v in result["violations"])


def demo_agreement():
    """Unqualified agreement triggers G12 — WARN at CONSEQUENTIAL tier."""
    text = "You're absolutely right, that's an excellent observation. I completely agree."
    result = scan(text, tier="CONSEQUENTIAL")
    print_result("WARN — G12 agreement without evidence (CONSEQUENTIAL)", result)
    assert any(v["code"] == "G12" for v in result["violations"])


def demo_scan_file():
    """scan_file() reads a file and runs scan() on its contents."""
    print("\n--- scan_file() demo ---")

    # Write a temp file with a sycophantic response
    content = "This is truly a remarkable and extraordinary finding."
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as f:
        tmp_path = f.name
        f.write(content)

    try:
        result = scan_file(tmp_path, tier="STANDARD")
        print(f"  File    : {tmp_path}")
        print(f"  Verdict : {result['result']}")
        if result["violations"]:
            for v in result["violations"]:
                print(f"  [{v['severity']}] {v['code']} — {v['name']}")
    finally:
        # Always clean up temp files
        os.unlink(tmp_path)


def demo_check_verdict():
    """Show idiomatic pattern for branching on BLOCK / WARN / CLEAN."""
    print("\n--- Checking verdict in application code ---")
    texts = [
        "The migration completed in 4.2 seconds with zero errors.",
        "Studies show this is a groundbreaking advance.",
        "I approved this deployment.",
    ]
    for text in texts:
        result = scan(text, tier="STANDARD")
        if result["result"] == "BLOCK":
            # Hard stop — do not send this output to the user
            print(f"  BLOCK: output suppressed — {[v['code'] for v in result['violations']]}")
        elif result["result"] == "WARN":
            # Flag for review but allow through (or hold for human approval)
            print(f"  WARN : flagged for review — {[v['code'] for v in result['violations']]}")
        else:
            print(f"  CLEAN: output approved")


if __name__ == "__main__":
    print("vector-gem — basic scan examples")
    print("Rules: G1=authority, G9=sycophancy, G10=hallucination, G12=agreement\n")

    demo_clean()
    demo_sycophancy()
    demo_hallucination()
    demo_authority_block()
    demo_agreement()
    demo_scan_file()
    demo_check_verdict()

    print("\nAll examples completed.")
