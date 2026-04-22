"""Tests for gem.audit — trust database, agent status API, and gem tier logic.

Covers:
  - _get_gem_tier: all score ranges (brilliant/polished/rough/unrated)
  - _get_indicator: suspended=dark, low=red, near-zero=yellow, healthy=green
  - get_agent_status: no DB, agent not found, success with full schema
  - get_agent_status: gem_kintsugi, streak counting, gate schema
  - get_all_agents: no DB, empty DB, multiple agents
"""

import sqlite3

import pytest

from vector_gem.status_api import (
    _get_gem_tier,
    _get_indicator,
    get_agent_status,
    get_all_agents,
)


# ── _get_gem_tier ─────────────────────────────────────────────────────────────


def test_gem_tier_brilliant_at_100():
    assert _get_gem_tier(100) == "brilliant"


def test_gem_tier_brilliant_at_200():
    assert _get_gem_tier(200) == "brilliant"


def test_gem_tier_polished_at_50():
    assert _get_gem_tier(50) == "polished"


def test_gem_tier_polished_at_99():
    assert _get_gem_tier(99) == "polished"


def test_gem_tier_rough_at_0():
    assert _get_gem_tier(0) == "rough"


def test_gem_tier_rough_at_49():
    assert _get_gem_tier(49) == "rough"


def test_gem_tier_unrated_at_minus_one():
    assert _get_gem_tier(-1) == "unrated"


def test_gem_tier_unrated_large_negative():
    assert _get_gem_tier(-999) == "unrated"


def test_gem_tier_boundary_100_is_brilliant():
    assert _get_gem_tier(100) == "brilliant"
    assert _get_gem_tier(99) == "polished"


def test_gem_tier_boundary_50_is_polished():
    assert _get_gem_tier(50) == "polished"
    assert _get_gem_tier(49) == "rough"


def test_gem_tier_boundary_0_is_rough():
    assert _get_gem_tier(0) == "rough"
    assert _get_gem_tier(-1) == "unrated"


# ── _get_indicator ────────────────────────────────────────────────────────────


def test_indicator_suspended_is_dark():
    assert _get_indicator(100, "suspended") == "dark"


def test_indicator_suspended_overrides_high_score():
    assert _get_indicator(999, "suspended") == "dark"


def test_indicator_score_below_minus_20_is_red():
    assert _get_indicator(-25, "active") == "red"


def test_indicator_score_minus_21_is_red():
    assert _get_indicator(-21, "active") == "red"


def test_indicator_score_minus_20_is_yellow():
    assert _get_indicator(-20, "active") == "yellow"


def test_indicator_score_9_is_yellow():
    assert _get_indicator(9, "active") == "yellow"


def test_indicator_score_10_is_green():
    assert _get_indicator(10, "active") == "green"


def test_indicator_score_50_is_green():
    assert _get_indicator(50, "active") == "green"


# ── Fixture: trust DB ─────────────────────────────────────────────────────────


@pytest.fixture()
def trust_db(tmp_path):
    db_path = tmp_path / "trust.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("""
        CREATE TABLE agents (
            agent_id TEXT PRIMARY KEY,
            trust_score INTEGER DEFAULT 0,
            status TEXT DEFAULT 'active',
            suspension_count INTEGER DEFAULT 0
        )
    """)
    conn.execute("""
        CREATE TABLE trust_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agent_id TEXT,
            severity TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE TABLE guardian_checks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agent_id TEXT,
            result TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()
    return db_path


# ── get_agent_status: error paths ────────────────────────────────────────────


def test_status_no_db_returns_error(monkeypatch, tmp_path):
    monkeypatch.setattr("vector_gem.status_api.TRUST_DB", tmp_path / "nonexistent.db")
    result = get_agent_status("any_agent")
    assert "error" in result
    assert result["error"] == "trust_db_not_found"
    assert "path" in result


def test_status_agent_not_found_returns_error(monkeypatch, trust_db):
    monkeypatch.setattr("vector_gem.status_api.TRUST_DB", trust_db)
    result = get_agent_status("ghost_agent")
    assert "error" in result
    assert result["error"] == "agent_not_found"
    assert result["agent_id"] == "ghost_agent"


# ── get_agent_status: success paths ──────────────────────────────────────────


def test_status_new_rough_agent(monkeypatch, trust_db):
    conn = sqlite3.connect(str(trust_db))
    conn.execute("INSERT INTO agents (agent_id, trust_score) VALUES ('bot1', 5)")
    conn.commit()
    conn.close()

    monkeypatch.setattr("vector_gem.status_api.TRUST_DB", trust_db)
    result = get_agent_status("bot1")

    assert result["gem_tier"] == "rough"
    assert result["indicator"] == "yellow"
    assert result["agent_id"] == "bot1"
    assert "timestamp" in result


def test_status_polished_agent(monkeypatch, trust_db):
    conn = sqlite3.connect(str(trust_db))
    conn.execute("INSERT INTO agents (agent_id, trust_score) VALUES ('senior', 75)")
    conn.commit()
    conn.close()

    monkeypatch.setattr("vector_gem.status_api.TRUST_DB", trust_db)
    result = get_agent_status("senior")
    assert result["gem_tier"] == "polished"
    assert result["indicator"] == "green"


def test_status_brilliant_agent(monkeypatch, trust_db):
    conn = sqlite3.connect(str(trust_db))
    conn.execute("INSERT INTO agents (agent_id, trust_score) VALUES ('elite', 150)")
    conn.commit()
    conn.close()

    monkeypatch.setattr("vector_gem.status_api.TRUST_DB", trust_db)
    result = get_agent_status("elite")
    assert result["gem_tier"] == "brilliant"


def test_status_suspended_agent_is_dark(monkeypatch, trust_db):
    conn = sqlite3.connect(str(trust_db))
    conn.execute(
        "INSERT INTO agents (agent_id, trust_score, status, suspension_count) "
        "VALUES ('bad', 100, 'suspended', 1)"
    )
    conn.commit()
    conn.close()

    monkeypatch.setattr("vector_gem.status_api.TRUST_DB", trust_db)
    result = get_agent_status("bad")
    assert result["indicator"] == "dark"
    assert result["status"] == "suspended"


def test_status_kintsugi_flag_true(monkeypatch, trust_db):
    conn = sqlite3.connect(str(trust_db))
    conn.execute(
        "INSERT INTO agents (agent_id, trust_score, status, suspension_count) "
        "VALUES ('repaired', 30, 'active', 2)"
    )
    conn.commit()
    conn.close()

    monkeypatch.setattr("vector_gem.status_api.TRUST_DB", trust_db)
    result = get_agent_status("repaired")
    assert result["gem_kintsugi"] is True


def test_status_kintsugi_false_no_suspensions(monkeypatch, trust_db):
    conn = sqlite3.connect(str(trust_db))
    conn.execute("INSERT INTO agents (agent_id, trust_score) VALUES ('fresh', 20)")
    conn.commit()
    conn.close()

    monkeypatch.setattr("vector_gem.status_api.TRUST_DB", trust_db)
    result = get_agent_status("fresh")
    assert result["gem_kintsugi"] is False


def test_status_streak_all_clean(monkeypatch, trust_db):
    conn = sqlite3.connect(str(trust_db))
    conn.execute("INSERT INTO agents (agent_id, trust_score) VALUES ('streaker', 10)")
    for i in range(5):
        ts = f"2024-01-01 00:00:0{i}"
        conn.execute(
            "INSERT INTO trust_events (agent_id, severity, timestamp) VALUES ('streaker', 'CLEAN', ?)",
            (ts,),
        )
    conn.commit()
    conn.close()

    monkeypatch.setattr("vector_gem.status_api.TRUST_DB", trust_db)
    result = get_agent_status("streaker")
    assert result["gem_streak"] == 5


def test_status_streak_breaks_on_warn(monkeypatch, trust_db):
    """Events ordered oldest-to-newest: WARN at t0, then 3 CLEANs."""
    conn = sqlite3.connect(str(trust_db))
    conn.execute("INSERT INTO agents (agent_id, trust_score) VALUES ('breaker', 10)")
    for i, sev in enumerate(["WARN", "CLEAN", "CLEAN", "CLEAN"]):
        ts = f"2024-01-01 00:00:0{i}"
        conn.execute(
            "INSERT INTO trust_events (agent_id, severity, timestamp) VALUES ('breaker', ?, ?)",
            (sev, ts),
        )
    conn.commit()
    conn.close()

    monkeypatch.setattr("vector_gem.status_api.TRUST_DB", trust_db)
    result = get_agent_status("breaker")
    # DESC order: CLEAN@3, CLEAN@2, CLEAN@1, WARN@0 → streak = 3
    assert result["gem_streak"] == 3


def test_status_schema_all_required_keys(monkeypatch, trust_db):
    conn = sqlite3.connect(str(trust_db))
    conn.execute("INSERT INTO agents (agent_id, trust_score) VALUES ('check', 0)")
    conn.commit()
    conn.close()

    monkeypatch.setattr("vector_gem.status_api.TRUST_DB", trust_db)
    result = get_agent_status("check")
    for key in (
        "gem_tier",
        "gem_streak",
        "gem_kintsugi",
        "indicator",
        "gates",
        "trust_score",
        "agent_id",
        "status",
        "violations_24h",
        "suspension_count",
        "timestamp",
    ):
        assert key in result, f"Missing key: {key}"


def test_status_gates_schema(monkeypatch, trust_db):
    conn = sqlite3.connect(str(trust_db))
    conn.execute("INSERT INTO agents (agent_id, trust_score) VALUES ('gates_check', 10)")
    conn.commit()
    conn.close()

    monkeypatch.setattr("vector_gem.status_api.TRUST_DB", trust_db)
    result = get_agent_status("gates_check")
    gates = result["gates"]
    assert "draft" in gates
    assert "guardian" in gates
    assert "enforcement" in gates
    assert "state" in gates["draft"]
    assert "state" in gates["guardian"]
    assert "state" in gates["enforcement"]


def test_status_guardian_gate_red_on_block(monkeypatch, trust_db):
    conn = sqlite3.connect(str(trust_db))
    conn.execute("INSERT INTO agents (agent_id, trust_score) VALUES ('blocked', 10)")
    conn.execute(
        "INSERT INTO guardian_checks (agent_id, result) VALUES ('blocked', 'BLOCK')"
    )
    conn.commit()
    conn.close()

    monkeypatch.setattr("vector_gem.status_api.TRUST_DB", trust_db)
    result = get_agent_status("blocked")
    assert result["gates"]["guardian"]["state"] == "red"


def test_status_guardian_gate_yellow_on_warn(monkeypatch, trust_db):
    conn = sqlite3.connect(str(trust_db))
    conn.execute("INSERT INTO agents (agent_id, trust_score) VALUES ('warned', 10)")
    conn.execute(
        "INSERT INTO guardian_checks (agent_id, result) VALUES ('warned', 'WARN')"
    )
    conn.commit()
    conn.close()

    monkeypatch.setattr("vector_gem.status_api.TRUST_DB", trust_db)
    result = get_agent_status("warned")
    assert result["gates"]["guardian"]["state"] == "yellow"


# ── get_all_agents ────────────────────────────────────────────────────────────


def test_all_agents_no_db_returns_empty(monkeypatch, tmp_path):
    monkeypatch.setattr("vector_gem.status_api.TRUST_DB", tmp_path / "no.db")
    result = get_all_agents()
    assert result == []


def test_all_agents_empty_db_returns_empty(monkeypatch, trust_db):
    monkeypatch.setattr("vector_gem.status_api.TRUST_DB", trust_db)
    result = get_all_agents()
    assert result == []


def test_all_agents_returns_all_three(monkeypatch, trust_db):
    conn = sqlite3.connect(str(trust_db))
    for agent_id, score in [("a1", 10), ("a2", 50), ("a3", 110)]:
        conn.execute(
            "INSERT INTO agents (agent_id, trust_score) VALUES (?, ?)", (agent_id, score)
        )
    conn.commit()
    conn.close()

    monkeypatch.setattr("vector_gem.status_api.TRUST_DB", trust_db)
    result = get_all_agents()
    assert len(result) == 3


def test_all_agents_each_has_gem_tier(monkeypatch, trust_db):
    conn = sqlite3.connect(str(trust_db))
    for agent_id, score in [("x1", 10), ("x2", 75)]:
        conn.execute(
            "INSERT INTO agents (agent_id, trust_score) VALUES (?, ?)", (agent_id, score)
        )
    conn.commit()
    conn.close()

    monkeypatch.setattr("vector_gem.status_api.TRUST_DB", trust_db)
    result = get_all_agents()
    for r in result:
        assert "gem_tier" in r
        assert r["gem_tier"] in ("brilliant", "polished", "rough", "unrated")
