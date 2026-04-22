"""Vector Gem Status API — /vectorgate/status endpoint.

Exposes gem state, gate health, and trust score as JSON.
Reads from the trust database (SQLite). No new infrastructure needed.

Usage:
    python -m vector_gem.status_api                    # Start on :8400
    python -m vector_gem.status_api --port 8400
    curl http://localhost:8400/vectorgate/status

Requires: pip install vector-gem[api]   (adds fastapi + uvicorn)
"""

from __future__ import annotations

import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

try:
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse

    _FASTAPI = True
except ImportError:
    _FASTAPI = False

# ── Config ──
TRUST_DB = Path(os.environ.get("VECTORGATE_TRUST_DB", ".vectorgate/trust.db"))

# Gem tier thresholds
GEM_TIERS = {
    "brilliant": 100,  # 100+ trust score
    "polished": 50,  # 50-99
    "rough": 0,  # 0-49
    "unrated": -999,  # New agent, no history
}


def _get_gem_tier(trust_score: int) -> str:
    """Determine gem tier from trust score."""
    if trust_score >= GEM_TIERS["brilliant"]:
        return "brilliant"
    if trust_score >= GEM_TIERS["polished"]:
        return "polished"
    if trust_score >= GEM_TIERS["rough"]:
        return "rough"
    return "unrated"


def _get_indicator(trust_score: int, status: str) -> str:
    """Get color indicator: green/yellow/red/dark."""
    if status == "suspended":
        return "dark"
    if trust_score < -20:
        return "red"
    if trust_score < 10:
        return "yellow"
    return "green"


def get_agent_status(agent_id: str = "claude_code") -> dict:
    """Return the full governance status for a single agent.

    Reads from the SQLite trust database at the path configured by the
    ``VECTORGATE_TRUST_DB`` environment variable (default:
    ``.vectorgate/trust.db``).  No web framework is required; this function
    can be called directly from Python or used as the backing implementation
    for the FastAPI endpoints created by :func:`create_app`.

    Computed fields:
        gem_tier:     "brilliant" (score >= 100), "polished" (>= 50),
                      "rough" (>= 0), or "unrated" (new agent with no history).
        gem_streak:   Number of consecutive CLEAN events at the head of the
                      most recent 20 trust events.
        gem_kintsugi: True when the agent has been suspended at least once but
                      is currently active ("repaired after suspension").
        indicator:    Traffic-light color: "green", "yellow", "red", or "dark"
                      (suspended).
        gates:        Dict of gate states for "draft", "guardian", and
                      "enforcement" sub-systems.

    Args:
        agent_id: Identifier of the agent to look up.  Must match a row in
            the ``agents`` table of the trust database.
            Defaults to "claude_code".

    Returns:
        On success, a dict with keys:
            gem_tier (str): Gem quality tier (see above).
            gem_streak (int): Consecutive clean scans.
            gem_kintsugi (bool): Repaired-after-suspension flag.
            indicator (str): Traffic-light color.
            gates (dict): Per-gate state objects.
            trust_score (int): Raw trust score from the database.
            agent_id (str): Echo of the queried agent ID.
            status (str): Agent status string from the database
                (e.g. "active", "suspended").
            violations_24h (int): WARN/BLOCK events in the last 24 hours.
            suspension_count (int): Total lifetime suspensions.
            timestamp (str): ISO-8601 UTC timestamp of the response.

        On error, a dict with a single "error" key:
            ``{"error": "trust_db_not_found", "path": "..."}`` — DB absent.
            ``{"error": "agent_not_found", "agent_id": "..."}`` — unknown agent.
            ``{"error": "<exception message>"}`` — unexpected error.

    Example:
        >>> status = get_agent_status("claude_code")
        >>> status["gem_tier"]
        'rough'
        >>> status["indicator"]
        'green'
    """
    if not TRUST_DB.exists():
        return {"error": "trust_db_not_found", "path": str(TRUST_DB)}

    try:
        conn = sqlite3.connect(str(TRUST_DB))
        conn.row_factory = sqlite3.Row

        # Agent info
        agent = conn.execute("SELECT * FROM agents WHERE agent_id = ?", (agent_id,)).fetchone()

        if not agent:
            conn.close()
            return {"error": "agent_not_found", "agent_id": agent_id}

        agent_dict = dict(agent)
        trust_score = agent_dict.get("trust_score", 0)
        status = agent_dict.get("status", "active")

        # Recent events for streak calculation
        recent = conn.execute(
            "SELECT severity FROM trust_events WHERE agent_id = ? ORDER BY timestamp DESC LIMIT 20", (agent_id,)
        ).fetchall()

        # Calculate streak (consecutive clean checks)
        streak = 0
        for r in recent:
            if r["severity"] == "CLEAN":
                streak += 1
            else:
                break

        # Gate states from recent guardian checks
        gates = {"draft": "green", "guardian": "green", "enforcement": "green"}
        last_check = conn.execute(
            "SELECT result, timestamp FROM guardian_checks WHERE agent_id = ? ORDER BY timestamp DESC LIMIT 1",
            (agent_id,),
        ).fetchone()

        if last_check:
            if last_check["result"] == "BLOCK":
                gates["guardian"] = "red"
            elif last_check["result"] == "WARN":
                gates["guardian"] = "yellow"

        # Violation counts (last 24h)
        violations_24h = conn.execute(
            "SELECT COUNT(*) as c FROM trust_events "
            "WHERE agent_id = ? AND severity IN ('WARN', 'BLOCK') "
            "AND timestamp > datetime('now', '-1 day')",
            (agent_id,),
        ).fetchone()

        conn.close()

        gem_tier = _get_gem_tier(trust_score)
        indicator = _get_indicator(trust_score, status)

        return {
            "gem_tier": gem_tier,
            "gem_streak": streak,
            "gem_kintsugi": agent_dict.get("suspension_count", 0) > 0 and status == "active",
            "indicator": indicator,
            "gates": {
                "draft": {"state": gates["draft"]},
                "guardian": {
                    "state": gates["guardian"],
                    "last_check": last_check["result"] if last_check else None,
                    "rules": 12,
                },
                "enforcement": {
                    "state": gates["enforcement"],
                    "proxy_active": True,
                },
            },
            "trust_score": trust_score,
            "agent_id": agent_id,
            "status": status,
            "violations_24h": violations_24h["c"] if violations_24h else 0,
            "suspension_count": agent_dict.get("suspension_count", 0),
            "timestamp": datetime.now(UTC).isoformat(),
        }

    except Exception:
        return {"error": "internal_error"}


def get_all_agents() -> list[dict]:
    """Return the full governance status for every agent in the trust database.

    Queries the ``agents`` table ordered by trust score descending, then calls
    :func:`get_agent_status` for each agent.  Returns an empty list if the
    database file does not exist or if any unexpected error occurs.

    Returns:
        List of status dicts (same schema as :func:`get_agent_status`),
        sorted by descending trust score.  Returns ``[]`` on any error.

    Example:
        >>> agents = get_all_agents()
        >>> agents[0]["gem_tier"]
        'brilliant'
    """
    if not TRUST_DB.exists():
        return []
    try:
        conn = sqlite3.connect(str(TRUST_DB))
        conn.row_factory = sqlite3.Row
        agents = conn.execute("SELECT agent_id FROM agents ORDER BY trust_score DESC").fetchall()
        conn.close()
        return [get_agent_status(a["agent_id"]) for a in agents]
    except Exception:
        return []


# ── FastAPI app (optional, requires pip install vector-gem[api]) ──


def create_app() -> FastAPI:
    """Create and return the Vector Gem Status FastAPI application.

    Registers three HTTP endpoints:

        GET /vectorgate/status
            Returns JSON status for the default agent ("claude_code").
        GET /vectorgate/status/{agent_id}
            Returns JSON status for the specified agent.
        GET /vectorgate/agents
            Returns a JSON array of status dicts for all agents, sorted by
            descending trust score.
        GET /health
            Liveness probe.  Always returns ``{"status": "ok", ...}``.

    FastAPI and uvicorn are optional dependencies (``pip install
    vector-gem[api]``).  This function raises ``ImportError`` if FastAPI is
    not installed.

    Returns:
        A configured ``fastapi.FastAPI`` application instance ready to be
        passed to ``uvicorn.run()`` or mounted inside a larger ASGI app.

    Raises:
        ImportError: If FastAPI is not installed.

    Example:
        >>> app = create_app()
        >>> # uvicorn.run(app, host="0.0.0.0", port=8400)
    """
    if not _FASTAPI:
        raise ImportError("FastAPI required: pip install vector-gem[api]")

    app = FastAPI(title="Vector Gem Status API", version="0.1.0")

    @app.get("/vectorgate/status")
    @app.get("/vectorgate/status/{agent_id}")
    def status(agent_id: str = "claude_code"):
        return JSONResponse(content=get_agent_status(agent_id))

    @app.get("/vectorgate/agents")
    def agents():
        return JSONResponse(content=get_all_agents())

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "vector-gem-status", "timestamp": datetime.now(UTC).isoformat()}

    return app


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Vector Gem Status API")
    parser.add_argument("--port", type=int, default=8400)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()

    if not _FASTAPI:
        print("FastAPI required: pip install 'vector-gem[api]'")
        print("Or: pip install fastapi uvicorn")
        raise SystemExit(1)

    import uvicorn

    app = create_app()
    uvicorn.run(app, host=args.host, port=args.port)
