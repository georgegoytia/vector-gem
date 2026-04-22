# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

### Planned
- Python 3.13 formal validation and CI coverage
- Async scan support (`async def scan_async(...)`)
- JSON Schema output format for structured pipeline integration

---

## [0.1.0] - 2025-06-01

Initial public release.

### Added

**Core scanner**
- 12 governance rules (G1–G12) covering authority claims, consciousness claims, sycophantic inflation, hallucination markers, scope amplification, agreement without evidence, unlabeled speculation, unlabeled recommendations, scope drift, wrong-tier handling, DRAFT bypass detection, and excessive options
- 7-tier severity system: `TRIVIAL`, `LOOKUP`, `CASUAL`, `TASK`, `STANDARD`, `MULTI`, `CONSEQUENTIAL`
- `scan(text, tier, rules, scope_description)` Python API — returns `CLEAN`, `WARN`, or `BLOCK` with per-rule violation detail
- `scan_file(path, tier)` convenience wrapper for file-based pipelines
- Zero external dependencies for the core scanner — runs on Python stdlib only
- Optional `[api]` extra: FastAPI + Uvicorn for the hosted status endpoint
- Optional `[llm]` extra: `requests` for future LLM-backed rule augmentation

**CLI**
- `vectorgem scan "text"` — scan text from the command line
- `vectorgem scan --tier CONSEQUENTIAL "text"` — scan with explicit tier
- `vectorgem scan --file output.txt` — scan a file
- `vectorgem scan --json "text"` — machine-readable JSON output for CI/CD integration; exits non-zero on BLOCK
- `vectorgem rules` — list all 12 rules with codes, names, and severity levels
- `vectorgem certify` — run the internal benchmark suite against 142 labeled samples
- `vectorgem status` — show installed version and rule count

**Trajectory analysis (experimental)**
- 6D state vector extraction from scan results
- UDE coupled oscillator drift detection for tracking behavioral change across multiple scans over time
- Moving average baseline drift detection for longitudinal monitoring

**Status API** (requires `[api]` extra)
- `GET /vectorgate/status` — trust summary for the default agent
- `GET /vectorgate/status/{id}` — trust status for a named agent ID
- `GET /vectorgate/agents` — list all tracked agents
- `GET /health` — liveness check
- Run with: `uvicorn vector_gem.status_api:app --port 8400`

**Web component**
- `gem.js` web component for embedding live governance status in HTML dashboards
- Polls the status API endpoint; displays CLEAN/WARN/BLOCK state with agent ID

**Benchmark**
- Evaluated on 142 labeled samples drawn from 100+ production deliberations and forensic analysis
- F1 = 0.861 | Precision = 1.000 (100%) | Recall = 0.756 (75.6%) | False positives = 0
- Evidence base: T11 Phase 6 forensics, S91 A/B test, Chandra et al. 2026 (arXiv:2602.19141)

---

[Unreleased]: https://github.com/manifold-vector/vector-gem/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/manifold-vector/vector-gem/releases/tag/v0.1.0
