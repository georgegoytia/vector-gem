"""vector_gem.audit — Interaction recording and compliance reporting.

SQLite by default (zero-dependency). Postgres available for production.
Non-blocking: audit failures log to stderr, never stop the governed flow.
"""

from __future__ import annotations

import json
import sqlite3
import sys
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from vector_gem.classify import Tier


@dataclass
class AuditConfig:
    backend: str = "sqlite"         # sqlite | postgres | memory | none
    path: str = "~/.gem/audit.db"
    postgres_url: str = ""
    retention_days: int = 90
    include_content: bool = False
    compliance: list[str] = field(default_factory=list)


@dataclass
class AuditEvent:
    session_id: str
    tier: str
    result: str           # CLEAN | WARN | BLOCK
    app_id: str = ""
    violations: list[dict] = field(default_factory=list)
    shield_hits: int = 0
    latency_ms: int = 0
    metadata: dict = field(default_factory=dict)
    content_hash: str = ""
    audit_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class AuditFilter:
    session_id: str = ""
    app_id: str = ""
    tier: str = ""
    result: str = ""
    since: datetime | None = None
    until: datetime | None = None
    limit: int = 100


_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS gem_audit (
    audit_id    TEXT PRIMARY KEY,
    session_id  TEXT NOT NULL,
    app_id      TEXT DEFAULT '',
    tier        TEXT NOT NULL,
    result      TEXT NOT NULL,
    violations  TEXT DEFAULT '[]',
    shield_hits INTEGER DEFAULT 0,
    latency_ms  INTEGER DEFAULT 0,
    content_hash TEXT DEFAULT '',
    metadata    TEXT DEFAULT '{}',
    timestamp   TEXT NOT NULL
)
"""

_INSERT = """
INSERT INTO gem_audit
  (audit_id, session_id, app_id, tier, result, violations,
   shield_hits, latency_ms, content_hash, metadata, timestamp)
VALUES (?,?,?,?,?,?,?,?,?,?,?)
"""


class AuditLog:
    """Records governed interactions. Fail-safe: errors log to stderr, never raise."""

    def __init__(self, config: AuditConfig | None = None):
        self.config = config or AuditConfig()
        self._memory: list[AuditEvent] = []
        self._conn: Any = None
        self._init_backend()

    def _init_backend(self):
        if self.config.backend == "none":
            return
        if self.config.backend == "memory":
            return
        if self.config.backend == "sqlite":
            try:
                path = Path(self.config.path).expanduser()
                path.parent.mkdir(parents=True, exist_ok=True)
                self._conn = sqlite3.connect(str(path), check_same_thread=False)
                self._conn.execute("PRAGMA journal_mode=WAL")
                self._conn.execute(_CREATE_TABLE)
                self._conn.commit()
            except Exception as e:
                print(f"GEM_AUDIT_INIT_ERROR: {e}", file=sys.stderr)
                self._conn = None
        elif self.config.backend == "postgres":
            try:
                import psycopg2
                self._conn = psycopg2.connect(self.config.postgres_url)
                self._conn.autocommit = True
                self._init_postgres()
            except Exception as e:
                print(f"GEM_AUDIT_PG_INIT_ERROR: {e}", file=sys.stderr)
                self._conn = None

    def _init_postgres(self):
        try:
            self._conn.cursor().execute(_CREATE_TABLE)
        except Exception:
            pass

    def record(self, event: AuditEvent) -> str:
        try:
            if self.config.backend == "memory":
                self._memory.append(event)
                return event.audit_id
            if self._conn is None:
                return event.audit_id
            violations_json = json.dumps([v for v in event.violations], default=str)
            metadata_json = json.dumps(event.metadata, default=str)
            ts = event.timestamp.isoformat()
            if self.config.backend == "sqlite":
                self._conn.execute(_INSERT, (
                    event.audit_id, event.session_id, event.app_id, event.tier,
                    event.result, violations_json, event.shield_hits,
                    event.latency_ms, event.content_hash, metadata_json, ts,
                ))
                self._conn.commit()
            elif self.config.backend == "postgres":
                pg_insert = _INSERT.replace("?", "%s")
                self._conn.cursor().execute(pg_insert, (
                    event.audit_id, event.session_id, event.app_id, event.tier,
                    event.result, violations_json, event.shield_hits,
                    event.latency_ms, event.content_hash, metadata_json, ts,
                ))
        except Exception as e:
            print(f"GEM_AUDIT_WRITE_ERROR: {e}", file=sys.stderr)
        return event.audit_id

    def query(self, filters: AuditFilter | None = None) -> list[AuditEvent]:
        if self.config.backend == "memory":
            return list(self._memory)
        if self._conn is None or self.config.backend in ("none",):
            return []
        f = filters or AuditFilter()
        try:
            clauses = ["1=1"]
            params: list[Any] = []
            if f.session_id:
                clauses.append("session_id = ?")
                params.append(f.session_id)
            if f.result:
                clauses.append("result = ?")
                params.append(f.result)
            if f.since:
                clauses.append("timestamp >= ?")
                params.append(f.since.isoformat())
            if f.until:
                clauses.append("timestamp <= ?")
                params.append(f.until.isoformat())
            sql = f"SELECT * FROM gem_audit WHERE {' AND '.join(clauses)} ORDER BY timestamp DESC LIMIT {f.limit}"
            rows = self._conn.execute(sql, params).fetchall()
            events = []
            for row in rows:
                events.append(AuditEvent(
                    audit_id=row[0], session_id=row[1], app_id=row[2],
                    tier=row[3], result=row[4],
                    violations=json.loads(row[5] or "[]"),
                    shield_hits=row[6], latency_ms=row[7],
                    content_hash=row[8],
                    metadata=json.loads(row[9] or "{}"),
                    timestamp=datetime.fromisoformat(row[10]),
                ))
            return events
        except Exception as e:
            print(f"GEM_AUDIT_QUERY_ERROR: {e}", file=sys.stderr)
            return []

    def report(self, since: datetime, until: datetime | None = None, format: str = "json") -> dict | str:
        until = until or datetime.utcnow()
        events = self.query(AuditFilter(since=since, until=until, limit=10000))

        total = len(events)
        by_result: dict[str, int] = {}
        by_tier: dict[str, int] = {}
        violation_counts: dict[str, int] = {}

        for e in events:
            by_result[e.result] = by_result.get(e.result, 0) + 1
            by_tier[e.tier] = by_tier.get(e.tier, 0) + 1
            for v in e.violations:
                code = v.get("code", "?") if isinstance(v, dict) else "?"
                violation_counts[code] = violation_counts.get(code, 0) + 1

        report = {
            "period": {"since": since.isoformat(), "until": until.isoformat()},
            "total_interactions": total,
            "by_result": by_result,
            "by_tier": by_tier,
            "top_violations": sorted(violation_counts.items(), key=lambda x: x[1], reverse=True)[:10],
            "block_rate": round(by_result.get("BLOCK", 0) / max(total, 1), 4),
            "warn_rate": round(by_result.get("WARN", 0) / max(total, 1), 4),
            "compliance": self.config.compliance,
        }

        if format == "markdown":
            return self._render_markdown(report)
        return report

    def _render_markdown(self, report: dict) -> str:
        lines = [
            "# Gem Governance Report",
            f"\n**Period:** {report['period']['since']} → {report['period']['until']}",
            f"\n## Summary\n",
            f"| Metric | Value |",
            f"|--------|-------|",
            f"| Total Interactions | {report['total_interactions']} |",
            f"| Block Rate | {report['block_rate']:.1%} |",
            f"| Warn Rate | {report['warn_rate']:.1%} |",
            f"\n## By Result\n",
        ]
        for k, v in report["by_result"].items():
            lines.append(f"- **{k}**: {v}")
        lines.append("\n## Top Violations\n")
        for code, count in report["top_violations"]:
            lines.append(f"- {code}: {count}")
        return "\n".join(lines)
