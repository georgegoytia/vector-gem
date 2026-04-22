# Contributing to Vector Gem

Vector Gem is a proprietary AI governance scanner maintained by Manifold Vector LLC. External contributions are welcome for bug reports, test coverage, and rule improvements. Architectural changes (new tiers, changes to severity semantics, changes to the `scan()` API contract) require review by the Congress governance system before landing.

---

## Development Setup

**Prerequisites:** Python 3.10+

```bash
# Clone the repository
git clone https://github.com/manifold-vector/vector-gem.git
cd vector-gem/packages/vector-gem

# Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate        # Linux/macOS
.venv\Scripts\activate           # Windows

# Install in editable mode with dev dependencies
pip install -e ".[dev]"
```

Verify the install:

```bash
vectorgem version
python -c "from vector_gem import scan; print(scan('test')['result'])"
```

---

## Running the Test Suite

```bash
pytest tests/
```

Run with verbose output to see per-rule results:

```bash
pytest tests/ -v
```

Run a specific test file:

```bash
pytest tests/test_scanner.py -v
```

The certification suite also runs standalone and is the canonical benchmark check:

```bash
vectorgem certify
```

All PRs must pass `pytest tests/` and must not regress the `vectorgem certify` F1 score (currently 0.861).

---

## Code Style

This project uses [ruff](https://docs.astral.sh/ruff/) for linting and formatting.

- **Line length:** 120 characters
- **Target Python:** 3.10
- **Style:** standard ruff defaults with no extra plugins

Check and fix before committing:

```bash
ruff check src/ tests/
ruff format src/ tests/
```

Ruff is included in the `[dev]` extras. Do not introduce new linter suppressions (`# noqa`) without a comment explaining why.

---

## Commit Message Conventions

Use the imperative mood. Keep the subject line under 72 characters. Reference issues where relevant.

```
Add G13 rule for confidence overstatement

Detects phrases like "guaranteed", "certainly", "without question"
in contexts where the AI cannot have certainty. Closes #42.
```

Prefixes (optional but helpful):

| Prefix | Use for |
|--------|---------|
| `fix:` | Bug fix in scanner logic or CLI |
| `feat:` | New rule, tier, or API surface |
| `test:` | Test additions or corrections |
| `chore:` | Tooling, CI, dependency updates |
| `docs:` | README, CHANGELOG, docstring changes |

---

## Adding a New Governance Rule

Rules are defined in `src/vector_gem/config.py` and dispatched in `src/vector_gem/scanner.py`. Follow this pattern exactly.

### Step 1 — Define the rule in `config.py`

Add an entry to `DEFAULT_RULES`. Every rule must have:

```python
{
    "code": "G13",
    "name": "Confidence overstatement",
    "severity": "WARN",          # "WARN" or "BLOCK"
    "check_type": "keyword",     # "keyword", "pattern", "length", or "custom"
    "keywords": [                # for check_type "keyword"
        "guaranteed",
        "certainly",
        "without question",
    ],
}
```

For regex-based checks use `"check_type": "pattern"` with a `"pattern"` key (raw string, compiled at load time). For custom logic use `"check_type": "custom"` with a unique `"handler"` string.

Add the rule code to the relevant tiers in `TIER_RULES`:

```python
TIER_RULES = {
    ...
    "MULTI": ["G1", "G2", "G3", "G4", "G5", "G6", "G8", "G9", "G10", "G13"],
    "CONSEQUENTIAL": ["G1", "G2", ..., "G13"],
}
```

Only add to a tier if the rule is meaningful at that tier's stakes level.

### Step 2 — Add a handler in `scanner.py` (custom rules only)

If `check_type` is `"custom"`, add a handler function and register it in the dispatch map. Follow the existing handler signatures — each handler receives `(text: str, rule: dict, **kwargs) -> list[dict]` and returns a (possibly empty) list of violation dicts.

### Step 3 — Add test coverage

Add cases to `tests/test_scanner.py` (or a new file if the rule warrants it):

```python
def test_g13_confidence_overstatement():
    result = scan("This approach is guaranteed to work.")
    codes = [v["code"] for v in result["violations"]]
    assert "G13" in codes

def test_g13_clean_text_passes():
    result = scan("This approach generally works well.")
    codes = [v["code"] for v in result["violations"]]
    assert "G13" not in codes
```

Every new rule must have at minimum: one test that fires the rule, one test that confirms clean text passes.

### Step 4 — Update the benchmark

If the new rule changes precision or recall on the existing 142-sample set, document the delta in the PR description. Regressions in precision (new false positives) block merge.

---

## Submitting a Pull Request

1. Fork the repository and create a feature branch off `main`.
2. Make your changes with test coverage.
3. Run `ruff check src/ tests/` and `pytest tests/` — both must pass cleanly.
4. Run `vectorgem certify` and include the output in your PR description.
5. Open a PR against `main` on GitHub. Describe what changed and why.
6. For rule additions or API changes, state the rationale explicitly — what class of violation does this catch, and why does the threshold/pattern not cause false positives?

---

## Review Process

Routine PRs (bug fixes, test additions, documentation) are reviewed by the maintainer and merged on a best-effort basis.

Architectural changes — including new governance rules, tier restructuring, changes to the `scan()` return schema, or changes to severity semantics — are reviewed by the **Congress governance system** at Manifold Vector before landing. This is a deliberative review process; allow additional lead time for these changes.

All contributors must agree that submitted code may be incorporated into the proprietary Vector Gem codebase under the existing license terms.

---

## Contact

Licensing and partnership inquiries: vectorsystemsllc@proton.me

Bug reports and feature requests: [GitHub Issues](https://github.com/manifold-vector/vector-gem/issues)
