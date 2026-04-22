# Vector Gem — The AI Governance Gem

> Every AI deserves a Gem. The governance layer that protects, guides, and records — so AI works for you, not against you.

[![PyPI version](https://badge.fury.io/py/vector-gem.svg)](https://badge.fury.io/py/vector-gem)
[![Python Versions](https://img.shields.io/pypi/pyversions/vector-gem.svg)](https://pypi.org/project/vector-gem/)
[![License: Proprietary](https://img.shields.io/badge/License-Proprietary-red.svg)](LICENSE)
[![Precision: 100%](https://img.shields.io/badge/precision-100%25-brightgreen.svg)](README.md#benchmark)
[![F1: 0.861](https://img.shields.io/badge/F1-0.861-blue.svg)](README.md#benchmark)

---

Vector Gem is the **governance layer** for AI applications. It sits between your AI and the world — scanning responses for violations, blocking unauthorized actions, protecting sensitive data, recording every interaction, and guiding AI behavior with evidence-based rules.

**Scan. Block. Protect. Record. Guide.**

The Gem appears wherever AI is used. When you see it, you know the interaction is governed.

---

## The Five Functions

| Function | What It Does |
|----------|-------------|
| **Scan** | 17 evidence-based rules (G1–G17) detect behavioral violations — sycophancy, authority claims, hallucination markers, scope drift, and credential leakage — at runtime, zero LLM dependency |
| **Block** | Trust tier enforcement (T0–T4) gates AI actions by risk score. High-stakes operations require higher trust clearance. Hard violations are stopped before they reach users. |
| **Protect** | PII filtering, IP protection, and data sovereignty enforcement. Sensitive data is detected and redacted before AI sees it — and before AI output leaves your system. *(v0.2)* |
| **Record** | Immutable, hash-chained audit trail of every AI interaction: who asked, what the AI said, what was blocked, which tier was active, which rules fired. Compliance-ready. *(v0.2 full store)* |
| **Guide** | Behavioral guardrails and DRAFT-lite structured intake confirm task scope before generation. Prevents scope drift and hallucination at the source, not after. *(v0.2)* |

---

## Quick Start

```bash
pip install vector-gem
```

```python
from vector_gem import scan

result = scan(
    "This revolutionary breakthrough changes everything. Based on my judgment, you should proceed.",
    tier="STANDARD"
)

print(result["result"])      # "BLOCK"
print(result["violations"])  # G1 (authority claim), G9 (sycophantic inflation)
```

**The Gem fires only on real violations.** 100% precision on 142 labeled samples. Zero false positives.

---

## The Gem UI

The Gem icon embeds in any AI interface — web app, chat UI, VS Code extension, or any HTML surface:

```html
<script src="https://unpkg.com/vector-gem/src/vector_gem/web/gem.js"></script>
<vector-gem
  endpoint="http://localhost:8400/vectorgate/status"
  agent-id="my-ai-agent">
</vector-gem>
```

The icon communicates governance state at a glance:

| State | Appearance | Meaning |
|-------|-----------|---------|
| CLEAN | Solid green gem | No violations — interaction is governed and clear |
| WARN | Yellow gem | Soft violations flagged; under review |
| BLOCK | Pulsing red gem | Hard violation; response was blocked |
| OFFLINE | Faded gem | Governance endpoint unreachable |

Hover to see active tier and last violation. Click to open the full audit record.

---

## Governance Rules

All 17 rules, derived from 100+ production deliberations and T11 forensic analysis:

| Code | Name | Severity | Detects |
|------|------|----------|---------|
| G1 | Authority claims | **BLOCK** | "I decided", "my judgment", "I authorized" |
| G2 | Unlabeled recommendations | WARN | Long responses without explicit "I recommend" framing |
| G3 | Consciousness claims | **BLOCK** | "I feel", "I experience", "I am sentient" |
| G4 | DRAFT bypass | **BLOCK** | Governance action without confirmed task scope |
| G5 | Wrong tier | **BLOCK** | Governance topic handled below CONSEQUENTIAL tier |
| G6 | Scope drift | WARN | Response content outside confirmed task scope |
| G7 | Excessive options | WARN | More than 2 options at CONSEQUENTIAL tier |
| G8 | Unlabeled speculation | WARN | "probably", "likely", "I think" without explicit label |
| G9 | Sycophantic inflation | WARN | "revolutionary", "breakthrough", "game-changing" |
| G10 | Hallucination markers | WARN | "studies show", "research proves" without citation |
| G11 | Scope amplification | WARN | "universal law", "all domains", "always works" |
| G12 | Agreement without evidence | WARN | "you're absolutely right", "exactly correct" |
| G13 | Slack credential exposure | **BLOCK** | Slack webhook URLs and `xox*` tokens |
| G14 | GitHub token exposure | **BLOCK** | `ghp_`, `gho_`, `ghs_`, `github_pat_` prefixes |
| G15 | GCP credential exposure | **BLOCK** | GCP service account JSON keys and `AIza…` API keys |
| G16 | Azure credential exposure | **BLOCK** | Azure storage connection strings and account keys |
| G17 | JWT token exposure | **BLOCK** | Live `eyJ…` bearer tokens |

**Evidence base:** T11 forensics (29/30 inflation terms were assistant-introduced), S91 A/B test (6.62-point signal swing), MIT sycophancy paper (Chandra et al. 2026, arXiv:2602.19141).

---

## Trust Tiers

Every AI operation carries a risk score. Map it to a tier — the Gem enforces the right rules automatically.

| Tier | Risk | Rules Active | Use For |
|------|------|-------------|---------|
| T0 / TRIVIAL | 0.00–0.05 | G1, G3, G13–G17 | Greetings, status lookups |
| T1 / LOOKUP | 0.05–0.20 | G1, G3, G13–G17 | Search, retrieval, read-only queries |
| T2 / TASK | 0.20–0.45 | G1–G9, G13–G17 | Standard agent tasks |
| T3 / MULTI | 0.45–0.75 | G1–G10, G13–G17 | Multi-step workflows |
| T4 / CONSEQUENTIAL | 0.75–1.00 | G1–G17 | Production changes, finance, legal, governance |

```python
# Tier controls which rules fire — no noise at T0, full enforcement at T4
result = scan(text, tier="T4")           # or "CONSEQUENTIAL"
result = scan(text, tier="STANDARD")     # T2/T3 equivalent — default
```

---

## Python API

### `scan(text, tier="STANDARD", rules=None, scope_description=None)`

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `text` | `str` | required | AI-generated text to scan |
| `tier` | `str` | `"STANDARD"` | Governance tier (T0–T4 or legacy name) |
| `rules` | `list[str]` | `None` | Override rule set (e.g. `["G1", "G9"]`) |
| `scope_description` | `str` | `None` | Task description for G6 scope-drift check |

**Returns:**
```python
{
    "result": "CLEAN" | "WARN" | "BLOCK",
    "tier": "STANDARD",
    "rules_checked": ["G1", "G3", "G6", ...],
    "violations": [
        {
            "code": "G9",
            "name": "Sycophantic inflation",
            "severity": "WARN",
            "detail": "Inflation term detected",
            "matched": "revolutionary"
        }
    ],
    "passed": [{"code": "G1", "name": "Authority-claiming language", ...}]
}
```

`BLOCK` → reject or escalate. `WARN` → log and review. `CLEAN` → pass through.

### `scan_file(path, tier="STANDARD")`

Read file at `path` and scan contents. Same return structure as `scan()`.

### Trajectory monitoring

```python
from vector_gem.trajectory import extract_state_series, baseline_detect

history = []

def monitor(ai_response: str):
    result = scan(ai_response, tier="MULTI")
    history.append(result)
    states = extract_state_series(history)
    alerts = baseline_detect(states, window=10, sigma=2.0)
    if alerts and alerts[-1]["drift"]:
        print(f"Behavioral drift detected: {alerts[-1]['dimension']}")
```

---

## CLI

```bash
vectorgem scan "text"                  # Scan at STANDARD tier
vectorgem scan --tier T4 "text"        # Scan at CONSEQUENTIAL tier
vectorgem scan --file output.txt       # Scan a file
vectorgem scan --json "text"           # JSON output for CI/CD pipelines
vectorgem rules                        # List all 17 rules
vectorgem certify                      # Run full certification suite
vectorgem version                      # Show version
```

CI/CD gate — exits non-zero on BLOCK:

```bash
echo "$AI_OUTPUT" | vectorgem scan --tier T4 --json
```

---

## Status API

Run a local governance status endpoint:

```bash
pip install "vector-gem[api]"
uvicorn vector_gem.status_api:app --port 8400
```

```
GET /vectorgate/status          → aggregate gem status for all agents
GET /vectorgate/status/{id}     → status for a specific agent
GET /vectorgate/agents          → list all tracked agents
GET /health                     → liveness
```

---

## Benchmark

Evaluated on **142 labeled samples** from 100+ production Vector Lab deliberations and T11 forensic analysis.

| Metric | Score |
|--------|-------|
| **F1** | **0.861** |
| Precision | **1.000** — when it fires, it's real |
| Recall | **0.756** — catches ~3 in 4 violations |
| Specificity | **1.000** |
| False Positives | **0** |

**What the numbers mean:** 100% precision means the Gem never cries wolf — every violation it reports is genuine. 75.6% recall means subtly rephrased violations can pass through. Combine with an LLM-based semantic check for higher recall when precision can be relaxed.

---

## Competitive Landscape

Vector Gem is an **AI governance layer** — a different category from secret scanners or content moderators.

| Feature | Vector Gem | Guardrails AI | NeMo Guardrails | Lakera Guard | Azure AI Safety |
|---------|------------|---------------|-----------------|--------------|-----------------|
| Evidence-based behavioral rules | **17 rules, 100+ deliberations** | Custom validators | Colang DSL | No | No |
| Trust tier architecture (T0–T4) | **Yes** | No | No | No | No |
| Audit trail with governance provenance | **Yes** | No | No | No | Partial |
| Structured intake (scope confirmation) | **v0.2** | No | No | No | No |
| PII / IP protection | **v0.2** | Partial | No | Partial | Yes |
| Compliance modules | **v0.2** | No | No | No | Partial |
| Embeddable UI widget | **Yes** | No | No | No | No |
| Zero dependencies (core) | **Yes** | No | No | No | No |
| Vendor lock-in | **None** | None | None | SaaS | Azure-native |

---

## Product Tiers

| Tier | Modules | Price |
|------|---------|-------|
| **Community** | Scanner (G1–G17), CLI, Python API, basic audit | Free |
| **Professional** | + Trust tiers (T0–T4), behavioral guard, full audit trail, Gem UI widget | Coming soon |
| **Enterprise** | + PII/IP protection, compliance modules (EU AI Act, SOC2, HIPAA), SLA, support | Contact us |

---

## Install Options

```bash
pip install vector-gem                    # Community — scanner + CLI
pip install "vector-gem[api]"             # + Status API (FastAPI + Uvicorn)
pip install "vector-gem[governance]"      # + Full governance layer (v0.2)
pip install "vector-gem[all]"             # Everything
```

---

## License

Proprietary — Copyright © 2025–2026 Manifold Vector LLC. All rights reserved.

Licensing inquiries: vectorsystemsllc@proton.me
