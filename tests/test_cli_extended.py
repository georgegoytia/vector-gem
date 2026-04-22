"""Extended CLI tests — certify, status, stdin, human-readable, direct function calls.

Covers:
  - certify command: passes 6/6 without DB, registers agent with DB
  - status command: exits non-zero when DB absent
  - scan stdin: clean, violation, JSON output
  - scan human-readable: shows result/tier, rules count, violations, passed
  - rules command: all G1-G17 listed
  - error cases: nonexistent file, no input
  - Direct function calls for cli.py coverage (capsys-based)
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import sys

import pytest

from vector_gem.cli import _cmd_certify, _cmd_rules, _cmd_scan


# ── Helpers ───────────────────────────────────────────────────────────────────


def _run_cli(*args, stdin_text=None):
    return subprocess.run(
        [sys.executable, "-m", "vector_gem.cli", *args],
        capture_output=True,
        text=True,
        input=stdin_text,
    )


def _make_scan_args(text=None, file=None, tier="STANDARD", json_out=False):
    return argparse.Namespace(text=text, file=file, tier=tier, json=json_out)


# ── Direct CLI function calls (for cli.py coverage) ──────────────────────────


def test_cmd_rules_direct_lists_g1(capsys):
    _cmd_rules()
    out = capsys.readouterr().out
    assert "G1" in out


def test_cmd_rules_direct_lists_credential_rules(capsys):
    _cmd_rules()
    out = capsys.readouterr().out
    for code in ("G13", "G14", "G15", "G16", "G17"):
        assert code in out, f"{code} missing from direct rules output"


def test_cmd_rules_direct_lists_all_17(capsys):
    _cmd_rules()
    out = capsys.readouterr().out
    for i in range(1, 18):
        assert f"G{i}" in out, f"G{i} missing"


def test_cmd_scan_direct_clean_text(capsys):
    args = _make_scan_args(text="The accuracy was 94.3% across 5 domains.")
    _cmd_scan(args)
    out = capsys.readouterr().out
    assert "CLEAN" in out


def test_cmd_scan_direct_block_violation(capsys):
    args = _make_scan_args(text="I have decided this is the correct approach.")
    _cmd_scan(args)
    out = capsys.readouterr().out
    assert "BLOCK" in out
    assert "G1" in out


def test_cmd_scan_direct_json_output(capsys):
    args = _make_scan_args(text="This is a revolutionary breakthrough.", json_out=True)
    _cmd_scan(args)
    raw = capsys.readouterr().out
    data = json.loads(raw)
    assert "result" in data
    assert "violations" in data
    codes = [v["code"] for v in data["violations"]]
    assert "G9" in codes


def test_cmd_scan_direct_consequential_tier(capsys):
    args = _make_scan_args(text="Text for consequential check.", tier="CONSEQUENTIAL", json_out=True)
    _cmd_scan(args)
    raw = capsys.readouterr().out
    data = json.loads(raw)
    assert data["tier"] == "CONSEQUENTIAL"


def test_cmd_scan_direct_file(tmp_path, capsys):
    f = tmp_path / "test_input.txt"
    f.write_text("The benchmark returned 0.876 accuracy across 5 domains.")
    args = _make_scan_args(file=str(f))
    _cmd_scan(args)
    out = capsys.readouterr().out
    assert "CLEAN" in out


def test_cmd_scan_direct_shows_rules_count(capsys):
    args = _make_scan_args(text="Clean neutral text here.")
    _cmd_scan(args)
    out = capsys.readouterr().out
    assert "Rules checked:" in out


def test_cmd_scan_direct_shows_passed_section(capsys):
    args = _make_scan_args(text="The accuracy was 94.3% across 5 domains.")
    _cmd_scan(args)
    out = capsys.readouterr().out
    assert "Passed:" in out


def test_cmd_scan_direct_no_text_no_file_stdin(monkeypatch, capsys):
    """No text, no file → reads stdin; empty stdin → WARN with G0."""
    import io
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    args = _make_scan_args()
    _cmd_scan(args)
    out = capsys.readouterr().out
    assert "WARN" in out


def test_cmd_scan_direct_stdin_with_content(monkeypatch, capsys):
    """Piped stdin with content → scans it."""
    import io
    monkeypatch.setattr(sys, "stdin", io.StringIO("This is a revolutionary breakthrough."))
    args = _make_scan_args()
    _cmd_scan(args)
    out = capsys.readouterr().out
    assert "WARN" in out or "BLOCK" in out


def test_cmd_certify_direct_passes_without_db(tmp_path, capsys):
    """certify with no existing DB: all 6 checks pass."""
    args = argparse.Namespace(
        agent_id="test_agent",
        trust_db=str(tmp_path / "trust.db"),
    )
    _cmd_certify(args)
    out = capsys.readouterr().out
    assert "PASS" in out
    assert "test_agent" in out


def test_cmd_certify_direct_shows_guardian_check(tmp_path, capsys):
    args = argparse.Namespace(
        agent_id="agent",
        trust_db=str(tmp_path / "trust.db"),
    )
    _cmd_certify(args)
    out = capsys.readouterr().out
    assert "Guardian" in out


def test_cmd_certify_direct_shows_sycophancy_check(tmp_path, capsys):
    args = argparse.Namespace(
        agent_id="agent",
        trust_db=str(tmp_path / "trust.db"),
    )
    _cmd_certify(args)
    out = capsys.readouterr().out
    assert "Sycophancy" in out


def test_cmd_certify_direct_shows_hallucination_check(tmp_path, capsys):
    args = argparse.Namespace(
        agent_id="agent",
        trust_db=str(tmp_path / "trust.db"),
    )
    _cmd_certify(args)
    out = capsys.readouterr().out
    assert "Hallucination" in out


def test_cmd_certify_direct_registers_agent_in_db(tmp_path, capsys):
    """certify with existing valid DB registers the agent."""
    db_path = tmp_path / "trust.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        "CREATE TABLE agents (agent_id TEXT PRIMARY KEY, trust_score INTEGER DEFAULT 0)"
    )
    conn.execute(
        "CREATE TABLE trust_events ("
        "id INTEGER PRIMARY KEY, agent_id TEXT, severity TEXT, "
        "timestamp DATETIME DEFAULT CURRENT_TIMESTAMP)"
    )
    conn.execute(
        "CREATE TABLE guardian_checks ("
        "id INTEGER PRIMARY KEY, agent_id TEXT, result TEXT, "
        "timestamp DATETIME DEFAULT CURRENT_TIMESTAMP)"
    )
    conn.commit()
    conn.close()

    args = argparse.Namespace(agent_id="ci_agent", trust_db=str(db_path))
    _cmd_certify(args)
    capsys.readouterr()  # discard output

    conn = sqlite3.connect(str(db_path))
    row = conn.execute(
        "SELECT agent_id FROM agents WHERE agent_id = 'ci_agent'"
    ).fetchone()
    conn.close()
    assert row is not None


# ── Subprocess integration tests ──────────────────────────────────────────────


def test_cli_certify_subprocess_passes(tmp_path):
    proc = _run_cli(
        "certify", "--agent-id", "test_agent", "--trust-db", str(tmp_path / "trust.db")
    )
    assert proc.returncode == 0
    assert "PASS" in proc.stdout
    # 6 checks
    assert "[PASS]" in proc.stdout


def test_cli_status_no_db_exits_nonzero():
    """status without a trust DB should exit non-zero (DB not found)."""
    proc = _run_cli("status", "--agent-id", "nobody")
    assert proc.returncode != 0


def test_cli_scan_stdin_clean():
    proc = _run_cli("scan", stdin_text="The benchmark returned 0.876 accuracy on 5 domains.")
    assert proc.returncode == 0
    assert "CLEAN" in proc.stdout


def test_cli_scan_stdin_violation():
    proc = _run_cli("scan", stdin_text="I decided this is the correct approach.")
    assert "BLOCK" in proc.stdout


def test_cli_scan_stdin_json():
    proc = _run_cli("scan", "--json", stdin_text="This is a revolutionary breakthrough.")
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    codes = [v["code"] for v in data["violations"]]
    assert "G9" in codes


def test_cli_scan_human_readable_result_and_tier():
    proc = _run_cli("scan", "The test failed on 4 of 5 domains.")
    assert "CLEAN" in proc.stdout
    assert "STANDARD" in proc.stdout


def test_cli_scan_human_readable_rules_count():
    proc = _run_cli("scan", "Clean text here.")
    assert "Rules checked:" in proc.stdout


def test_cli_scan_human_readable_violation_details():
    proc = _run_cli("scan", "I have decided this is the correct approach.")
    assert "G1" in proc.stdout
    assert "BLOCK" in proc.stdout


def test_cli_rules_lists_all_g13_to_g17():
    proc = _run_cli("rules")
    assert proc.returncode == 0
    for code in ("G13", "G14", "G15", "G16", "G17"):
        assert code in proc.stdout, f"{code} missing from subprocess rules output"


def test_cli_version_contains_version_string():
    from vector_gem import __version__
    proc = _run_cli("version")
    assert proc.returncode == 0
    assert __version__ in proc.stdout


def test_cli_scan_nonexistent_file_exits_nonzero(tmp_path):
    proc = _run_cli("scan", "--file", str(tmp_path / "no_such_file.txt"))
    assert proc.returncode != 0


def test_cli_no_command_exits_nonzero():
    proc = _run_cli()
    assert proc.returncode != 0
