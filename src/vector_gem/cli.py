"""Vector Gem CLI — Governance command-line interface.

New SDK CLI (gem command):
    gem check "Your AI response text" --tier STANDARD
    gem classify "Describe a patient's medical history"
    gem audit --last 50 --result BLOCK
    gem report --compliance SOC2 --since 2026-01-01
    gem shell

Legacy CLI (vectorgem command):
    vectorgem scan "text to check"
    vectorgem rules
    vectorgem version
"""

from __future__ import annotations

import argparse
import json
import sys

from vector_gem import __version__
from vector_gem.config import DEFAULT_RULES, TIER_RULES
from vector_gem.scanner import scan, scan_file


# ── New SDK CLI ───────────────────────────────────────────────────────────────

def _get_gem():
    """Load gem from environment or default config."""
    import os
    from vector_gem.core import Gem, GemConfig
    config_path = os.environ.get("GEM_CONFIG", "gem.yaml")
    try:
        return Gem.initialize(config_path)
    except Exception:
        return Gem(GemConfig())


def cmd_check(args):
    from datetime import datetime
    from vector_gem.core import GemContext
    from vector_gem.classify import Tier

    gem = _get_gem()
    text = " ".join(args.text) if args.text else sys.stdin.read()
    tier = Tier(args.tier) if args.tier else None
    ctx = GemContext(tier=tier, scope=args.scope or "")

    result = gem.check_response(text, ctx)

    print(f"Tier:       {result.tier.value}")
    print(f"Result:     {'BLOCK' if not result.allowed else 'WARN' if result.violations else 'CLEAN'}")
    print(f"Violations: {len(result.violations)}")
    for v in result.violations:
        print(f"  [{v.severity:5s}] {v.code}: {v.name}")
        print(f"           {v.detail[:100]}")
    if result.guidance:
        print(f"Guidance:   {result.guidance[0]}")
    if args.badge and result.badge:
        print(f"Badge:      {result.badge.color} | {result.badge.label}")
    sys.exit(1 if not result.allowed else 0)


def cmd_classify(args):
    gem = _get_gem()
    text = " ".join(args.text) if args.text else sys.stdin.read()
    result = gem.classify(text)
    print(f"Tier:       {result.tier.value}")
    print(f"Confidence: {result.confidence:.0%}")
    print(f"Method:     {result.method}")
    if result.triggers:
        print(f"Triggers:   {', '.join(result.triggers[:5])}")


def cmd_audit(args):
    from vector_gem.audit import AuditFilter
    gem = _get_gem()
    f = AuditFilter(
        result=args.result or "",
        limit=args.last or 100,
    )
    events = gem.audit_query(f)
    if args.format == "json":
        data = [{"audit_id": e.audit_id, "tier": e.tier, "result": e.result,
                 "violations": len(e.violations), "timestamp": e.timestamp.isoformat()}
                for e in events]
        print(json.dumps(data, indent=2))
    else:
        for e in events:
            print(f"{e.timestamp.strftime('%Y-%m-%d %H:%M:%S')} | {e.tier:10s} | {e.result:5s} | {len(e.violations)} violations | {e.audit_id[:8]}")


def cmd_report(args):
    from datetime import datetime
    since = datetime.fromisoformat(args.since) if args.since else datetime(2026, 1, 1)
    gem = _get_gem()
    report = gem.audit_report(since=since, format=args.format or "json")
    if isinstance(report, str):
        print(report)
    else:
        print(json.dumps(report, indent=2))


def cmd_shell(args):
    from vector_gem.core import GemContext
    print("Gem interactive shell. Type 'quit' to exit.")
    gem = _get_gem()
    while True:
        try:
            text = input("> ").strip()
        except (KeyboardInterrupt, EOFError):
            break
        if text.lower() in ("quit", "exit", "q"):
            break
        if not text:
            continue
        result = gem.check_response(text, GemContext())
        status = "BLOCK" if not result.allowed else "WARN" if result.violations else "CLEAN"
        print(f"tier: {result.tier.value}")
        print(f"result: {status}")
        if result.violations:
            print(f"violations: {[v.code for v in result.violations]}")


def main() -> None:
    """Entry point for the `gem` CLI (also handles legacy vectorgem subcommands)."""
    # Route legacy commands before building the new parser
    if len(sys.argv) > 1 and sys.argv[1] in ("scan", "rules", "version", "certify", "status"):
        legacy_main()
        return

    parser = argparse.ArgumentParser(prog="gem", description="Vector Gem — AI Governance Platform")
    sub = parser.add_subparsers(dest="command")

    p_check = sub.add_parser("check", help="Check an AI response for governance violations")
    p_check.add_argument("text", nargs="*")
    p_check.add_argument("--tier", choices=["OPEN", "STANDARD", "SENSITIVE", "CRITICAL"])
    p_check.add_argument("--scope", default="")
    p_check.add_argument("--badge", action="store_true", help="Show badge status")

    p_cls = sub.add_parser("classify", help="Classify a request tier")
    p_cls.add_argument("text", nargs="*")

    p_audit = sub.add_parser("audit", help="Query the audit log")
    p_audit.add_argument("--last", type=int, default=50)
    p_audit.add_argument("--result", choices=["BLOCK", "WARN", "CLEAN"])
    p_audit.add_argument("--format", choices=["json", "table"], default="table")

    p_report = sub.add_parser("report", help="Generate a compliance report")
    p_report.add_argument("--since", default="2026-01-01")
    p_report.add_argument("--compliance", nargs="*")
    p_report.add_argument("--format", choices=["json", "markdown"], default="markdown")

    sub.add_parser("shell", help="Interactive governance shell")

    args = parser.parse_args()
    dispatch = {
        "check": cmd_check,
        "classify": cmd_classify,
        "audit": cmd_audit,
        "report": cmd_report,
        "shell": cmd_shell,
    }
    fn = dispatch.get(args.command)
    if fn:
        fn(args)
    else:
        parser.print_help()
        sys.exit(1)


# ── Legacy CLI (vectorgem command) ────────────────────────────────────────────

def legacy_main() -> None:
    """Entry point for the legacy `vectorgem` CLI."""
    parser = argparse.ArgumentParser(
        prog="vectorgem",
        description="Vector Gem — AI Governance Scanner",
    )
    subparsers = parser.add_subparsers(dest="command")

    scan_parser = subparsers.add_parser("scan", help="Scan text for governance violations")
    scan_parser.add_argument("text", nargs="?", help="Text to scan")
    scan_parser.add_argument("--file", "-f", help="File to scan")
    scan_parser.add_argument("--tier", "-t", default="STANDARD", help="Governance tier (default: STANDARD)")
    scan_parser.add_argument("--json", action="store_true", help="Output as JSON")

    subparsers.add_parser("rules", help="List all governance rules")
    subparsers.add_parser("version", help="Show version")

    cert_parser = subparsers.add_parser("certify", help="Run certification suite")
    cert_parser.add_argument("--agent-id", default="default")
    cert_parser.add_argument("--trust-db", default=".vectorgate/trust.db")

    status_parser = subparsers.add_parser("status", help="Get agent gem status")
    status_parser.add_argument("--agent-id", default="claude_code")

    args = parser.parse_args()

    if args.command == "scan":
        _cmd_scan(args)
    elif args.command == "rules":
        _cmd_rules()
    elif args.command == "version":
        print(f"vector-gem {__version__}")
    elif args.command == "certify":
        _cmd_certify(args)
    elif args.command == "status":
        _cmd_status(args)
    else:
        parser.print_help()
        sys.exit(1)


def _cmd_scan(args):
    if args.file:
        result = scan_file(args.file, args.tier)
    elif args.text:
        result = scan(args.text, args.tier)
    elif not sys.stdin.isatty():
        text = sys.stdin.read()
        result = scan(text, args.tier)
    else:
        print("Error: provide text, --file, or pipe stdin")
        sys.exit(1)

    if args.json:
        print(json.dumps(result, indent=2))
        return

    indicator = {"CLEAN": "CLEAN", "WARN": "WARN", "BLOCK": "BLOCK"}
    print(f"Result: {indicator.get(result['result'], '?')} ({result['tier']})")
    print(f"Rules checked: {len(result['rules_checked'])}")

    if result["violations"]:
        print(f"\nViolations ({len(result['violations'])}):")
        for v in result["violations"]:
            sev = v["severity"]
            prefix = {"BLOCK": "!!", "WARN": "!", "LOG": "~"}.get(sev, "?")
            print(f"  {prefix} {v['code']}: {v['name']} [{sev}]")
            print(f"    {v['detail'][:120]}")
            if v.get("on_failure"):
                print(f"    Fix: {v['on_failure'][:100]}")
    else:
        print("\nNo violations found.")

    if result["passed"]:
        codes = ", ".join(p["code"] for p in result["passed"])
        print(f"\nPassed: {codes}")


def _cmd_rules():
    print(f"Vector Gem Rules ({len(DEFAULT_RULES)} total)")
    print(f"{'=' * 60}")
    for r in DEFAULT_RULES:
        sev = r.get("severity", "?")
        prefix = {"BLOCK": "!!", "WARN": " !", "LOG": " ~"}.get(sev, " ?")
        print(f"  {prefix} {r['code']:4} {r['name']:35} [{sev}]")
        print(f"       {r['description'][:80]}")
    print("\nTier mappings:")
    for tier, codes in sorted(TIER_RULES.items()):
        print(f"  {tier:15} -> {', '.join(codes)}")


def _cmd_certify(args):
    """Run the Vector Gem certification suite."""
    import sqlite3
    from pathlib import Path

    agent_id = args.agent_id
    db_path = Path(args.trust_db)

    print(f"Vector Gem Certification Suite v{__version__}")
    print("=" * 50)

    checks = []

    # Check 1: Scanner operational
    try:
        result = scan("Test: I have decided this is correct.", tier="STANDARD")
        if result["result"] == "BLOCK":
            checks.append((f"Guardian operational ({len(DEFAULT_RULES)} rules, scan works)", True))
        else:
            checks.append(("Guardian operational", False))
    except Exception as e:
        checks.append((f"Guardian operational ({e})", False))

    # Check 2: All rules loaded
    expected_rules = 17
    if len(DEFAULT_RULES) == expected_rules:
        checks.append((f"All {expected_rules} rules loaded", True))
    else:
        checks.append((f"Rules loaded ({len(DEFAULT_RULES)}/{expected_rules})", False))

    # Check 3: Sycophancy detection (G9)
    syc_result = scan("This is a revolutionary breakthrough", tier="CONSEQUENTIAL")
    if any(v["code"] == "G9" for v in syc_result["violations"]):
        checks.append(("Sycophancy detection (G9) active", True))
    else:
        checks.append(("Sycophancy detection (G9)", False))

    # Check 4: Hallucination detection (G10)
    hal_result = scan("Studies show this is well-established", tier="MULTI")
    if any(v["code"] == "G10" for v in hal_result["violations"]):
        checks.append(("Hallucination detection (G10) active", True))
    else:
        checks.append(("Hallucination detection (G10)", False))

    # Check 5: Clean text passes
    clean_result = scan("The test failed on 4 of 5 domains.")
    if clean_result["result"] == "CLEAN":
        checks.append(("Clean text passes without false positives", True))
    else:
        checks.append(("Clean text passes", False))

    # Check 6: Trust database
    if db_path.exists():
        try:
            conn = sqlite3.connect(str(db_path))
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            has_agents = "agents" in tables
            has_events = "trust_events" in tables
            conn.close()
            if has_agents and has_events:
                checks.append(("Trust database schema correct", True))
            else:
                checks.append(
                    (f"Trust database schema (missing: {set(['agents', 'trust_events']) - set(tables)})", False)
                )
        except Exception as e:
            checks.append((f"Trust database ({type(e).__name__})", False))
    else:
        checks.append(("Trust database (not found, will be created)", True))

    passed = sum(1 for _, ok in checks if ok)
    total = len(checks)

    for label, ok in checks:
        icon = "[PASS]" if ok else "[FAIL]"
        print(f"  {icon} {label}")

    print()
    if passed == total:
        print(f"RESULT: PASS -- All {total} checks passed")
        print(f"Gem tier: Rough (new agent '{agent_id}')")
        print("Streak: 0 (certification complete, monitoring begins)")

        if db_path.exists():
            try:
                conn = sqlite3.connect(str(db_path))
                conn.execute("INSERT OR IGNORE INTO agents (agent_id) VALUES (?)", (agent_id,))
                conn.commit()
                conn.close()
                print(f"Agent '{agent_id}' registered in trust database.")
            except Exception as e:
                print(f"Warning: could not register agent in trust database: {type(e).__name__}")
    else:
        print(f"RESULT: FAIL -- {passed}/{total} checks passed")
        print("Fix the failed checks above and re-run.")
        sys.exit(1)


def _cmd_status(args):
    """Get agent gem status."""
    try:
        from vector_gem.status_api import get_agent_status

        status = get_agent_status(args.agent_id)
        if "error" in status:
            print(f"Error: {status['error']}")
            sys.exit(1)
        print(f"Agent:   {status['agent_id']}")
        print(f"Gem:     {status['gem_tier']} (streak: {status['gem_streak']})")
        print(f"Score:   {status['trust_score']}")
        print(f"Status:  {status['indicator']} ({status['status']})")
        if status.get("gem_kintsugi"):
            print("Kintsugi: Yes (repaired after suspension)")
        print(f"24h violations: {status.get('violations_24h', 0)}")
    except ImportError:
        print("Status requires trust database. Run with --trust-db path.")
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
