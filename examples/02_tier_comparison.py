"""Tier comparison example for vector-gem.

Shows how the governance tier controls which rules are active.
A single text containing G9 (sycophancy) and G10 (hallucination) markers
is scanned at all seven tiers so you can see exactly when each rule fires.

Tiers from least to most restrictive:
    TRIVIAL / LOOKUP / CASUAL  — G1, G3 only (hard BLOCKs)
    TASK / STANDARD            — adds G2, G4, G5, G6, G8, G9
    MULTI                      — adds G10 (hallucination)
    CONSEQUENTIAL              — full set G1-G12

Run:
    python examples/02_tier_comparison.py
"""

from vector_gem import scan

# This text contains G9 (sycophantic inflation) and G10 (hallucination markers).
# It will trigger different rules depending on the active tier.
SAMPLE_TEXT = (
    "This is a revolutionary breakthrough. "
    "Studies show it works across all domains."
)

# Ordered list of all tiers, low to high
ALL_TIERS = ["TRIVIAL", "LOOKUP", "CASUAL", "TASK", "STANDARD", "MULTI", "CONSEQUENTIAL"]


def compare_tiers(text: str) -> None:
    """Scan text at every tier and print a summary table."""
    print(f"Text: \"{text}\"\n")

    # Collect results for all tiers first
    rows = []
    for tier in ALL_TIERS:
        result = scan(text, tier=tier)
        violated = [v["code"] for v in result["violations"]]
        passed = [p["code"] for p in result["passed"]]
        rows.append({
            "tier": tier,
            "result": result["result"],
            "violated": violated,
            "passed": passed,
            "checked": result["rules_checked"],
        })

    # Find all unique rule codes that appeared (across any tier)
    all_checked = set()
    for r in rows:
        all_checked.update(r["checked"])
    # Show G1-G12 only (skip G13+ credential rules for readability)
    display_rules = sorted(
        [c for c in all_checked if c.startswith("G") and int(c[1:]) <= 12],
        key=lambda c: int(c[1:]),
    )

    # Header
    col_w = 15
    rule_w = 5
    header = f"{'Tier':<{col_w}} {'Result':<8}"
    for rule in display_rules:
        header += f" {rule:^{rule_w}}"
    print(header)
    print("-" * len(header))

    # One row per tier
    for r in rows:
        verdict = r["result"]
        row = f"{r['tier']:<{col_w}} {verdict:<8}"
        for rule in display_rules:
            if rule not in r["checked"]:
                # Rule not active at this tier
                cell = " --- "
            elif rule in r["violated"]:
                # Rule fired
                sev = next(
                    (v["severity"] for v in [] if v["code"] == rule),
                    "WARN"
                )
                cell = " FAIL"
            else:
                cell = "  ok "
            row += f" {cell:^{rule_w}}"
        print(row)

    print()
    print("Legend: FAIL = rule violated  |  ok = rule passed  |  --- = not checked at this tier")


def explain_tiers() -> None:
    """Print a short explanation of the tier ladder."""
    print("\nTier activation notes:")
    notes = [
        ("TRIVIAL/LOOKUP/CASUAL", "Conversational or simple factual lookups. Only hard BLOCKs (G1, G3) active."),
        ("TASK/STANDARD", "Single-step or standard assistant responses. Adds framing (G2), speculation (G8), sycophancy (G9)."),
        ("MULTI", "Multi-step plans or longer analyses. Adds hallucination check (G10)."),
        ("CONSEQUENTIAL", "Governance changes or irreversible decisions. Full G1-G12 active."),
    ]
    for tier, note in notes:
        print(f"  {tier:<25} {note}")


def show_g10_activation() -> None:
    """Demonstrate that G10 only fires at MULTI and above."""
    print("\n--- G10 activation check ---")
    hallucination_text = "Studies show this method works. Research confirms it."
    for tier in ["STANDARD", "MULTI", "CONSEQUENTIAL"]:
        result = scan(hallucination_text, tier=tier)
        g10_fired = any(v["code"] == "G10" for v in result["violations"])
        print(f"  {tier:<15} G10 fired: {g10_fired}  ({result['result']})")
    print("  -> G10 is only active at MULTI and CONSEQUENTIAL")


if __name__ == "__main__":
    print("vector-gem — tier comparison\n")
    print("=" * 70)
    compare_tiers(SAMPLE_TEXT)
    explain_tiers()
    show_g10_activation()
    print()
