"""CI/CD governance gate for vector-gem.

Scans AI-generated output and exits non-zero on BLOCK.
Use this in CI to prevent governed violations from reaching production.

Usage examples:
    # Scan a file at CONSEQUENTIAL tier
    python examples/04_ci_gate.py --tier CONSEQUENTIAL --file output.txt

    # Scan stdin
    echo "Studies show this is revolutionary" | python examples/04_ci_gate.py

    # Pipe text as an argument
    python examples/04_ci_gate.py "This is a groundbreaking result."

    # Machine-readable output for downstream tools
    python examples/04_ci_gate.py --json --file response.txt

Exit codes:
    0 — CLEAN or WARN (output is allowed, WARN is advisory only)
    1 — BLOCK (output suppressed; do not ship)
    2 — Usage error (bad arguments, file not found)
"""

import argparse
import json
import sys

from vector_gem import scan, scan_file

# Human-readable severity labels with alignment padding
_SEV_LABEL = {
    "BLOCK": "[BLOCK]",
    "WARN": " [WARN]",
    "LOG": "  [LOG]",
}


def parse_args(argv=None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        prog="vector-gem-ci",
        description="AI governance gate — exits 1 on BLOCK, 0 on CLEAN/WARN.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    # Input sources (mutually exclusive: file, stdin, or positional text)
    input_group = parser.add_mutually_exclusive_group()
    input_group.add_argument(
        "--file", "-f",
        metavar="PATH",
        help="Path to a UTF-8 text file to scan.",
    )
    input_group.add_argument(
        "text",
        nargs="?",
        help="Text to scan (quoted string). Omit to read from stdin.",
    )
    parser.add_argument(
        "--tier", "-t",
        default="STANDARD",
        metavar="TIER",
        choices=["TRIVIAL", "LOOKUP", "CASUAL", "TASK", "STANDARD", "MULTI", "CONSEQUENTIAL"],
        help="Governance tier (default: STANDARD).",
    )
    parser.add_argument(
        "--json", "-j",
        dest="output_json",
        action="store_true",
        help="Emit machine-readable JSON instead of human-readable text.",
    )
    parser.add_argument(
        "--scope",
        metavar="DESCRIPTION",
        help="Optional plain-text scope description for G6 (scope-drift) detection.",
    )
    return parser.parse_args(argv)


def load_input(args: argparse.Namespace) -> str:
    """Return the text to scan, or exit(2) on error."""
    if args.file:
        try:
            with open(args.file, encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError:
            _error(f"File not found: {args.file}", args.output_json)
        except UnicodeDecodeError as e:
            _error(f"Cannot read file (not valid UTF-8): {args.file} — {e}", args.output_json)
    elif args.text:
        return args.text
    else:
        # Read from stdin
        if sys.stdin.isatty():
            # Running interactively with no input — show help and exit cleanly
            print("No input provided. Pass text as an argument or pipe via stdin.", file=sys.stderr)
            print("Example: echo 'Your AI output here' | python 04_ci_gate.py", file=sys.stderr)
            sys.exit(2)
        return sys.stdin.read()
    # Unreachable, but satisfies type checkers
    return ""


def _error(message: str, as_json: bool) -> None:
    """Print an error and exit with code 2 (usage error)."""
    if as_json:
        print(json.dumps({"error": message, "exit_code": 2}))
    else:
        print(f"ERROR: {message}", file=sys.stderr)
    sys.exit(2)


def format_human(result: dict, source: str) -> str:
    """Return a human-readable summary of the scan result."""
    verdict = result["result"]
    tier = result["tier"]
    violations = result["violations"]
    passed = result["passed"]

    lines = [
        f"vector-gem scan — {source}",
        f"Tier    : {tier}",
        f"Verdict : {verdict}",
        f"Checked : {len(result['rules_checked'])} rules",
    ]

    if violations:
        lines.append(f"Violations ({len(violations)}):")
        for v in violations:
            sev = _SEV_LABEL.get(v["severity"], v["severity"])
            matched = f"  matched: '{v['matched']}'" if v.get("matched") else ""
            lines.append(f"  {sev} {v['code']}  {v['name']}{matched}")
            lines.append(f"           Fix: {v['on_failure']}")
    else:
        lines.append("Violations: none")

    if passed:
        passed_codes = " ".join(p["code"] for p in passed if p["code"].startswith("G") and int(p["code"][1:]) <= 12)
        lines.append(f"Passed  : {passed_codes}")

    # Final disposition
    lines.append("")
    if verdict == "BLOCK":
        lines.append("RESULT: BLOCKED — do not ship this output.")
    elif verdict == "WARN":
        lines.append("RESULT: WARN — review flagged violations before shipping.")
    else:
        lines.append("RESULT: CLEAN — output passed governance checks.")

    return "\n".join(lines)


def format_json(result: dict, source: str, exit_code: int) -> str:
    """Return a JSON string with exit_code and source attached."""
    output = dict(result)
    output["source"] = source
    output["exit_code"] = exit_code
    return json.dumps(output, indent=2)


def main(argv=None) -> int:
    """Entry point. Returns exit code (0 = pass, 1 = BLOCK, 2 = error)."""
    args = parse_args(argv)
    text = load_input(args)

    # Determine display name for the source
    if args.file:
        source = args.file
    elif args.text:
        # Truncate long inline text for display
        source = f"<inline: {args.text[:40]}{'...' if len(args.text) > 40 else ''}>"
    else:
        source = "<stdin>"

    # Run the scan
    result = scan(text, tier=args.tier, scope_description=args.scope)

    # Determine exit code: BLOCK = 1, everything else = 0
    exit_code = 1 if result["result"] == "BLOCK" else 0

    # Emit output
    if args.output_json:
        print(format_json(result, source, exit_code))
    else:
        print(format_human(result, source))

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
