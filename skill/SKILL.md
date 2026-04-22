---
name: Vector Gem Governance Scanner
description: Scan AI-generated text for sycophancy, hallucination markers, scope amplification, and authority claims. Zero dependencies. Zero latency. 12 rules.
command: /scan
arguments: text to scan (or pipe from stdin)
---

# Vector Gem Governance Scanner

## When to use

- Before committing AI-generated content
- After any AI agent produces output
- During code review of AI-assisted work
- When evaluating AI recommendations
- As part of a CI/CD pipeline gate

## What it detects

12 governance rules (G1-G12), grouped by severity:

**BLOCK (stops the pipeline):**
- G1: Authority claims ("I decided", "I approved", "my judgment")
- G3: Consciousness claims ("I feel", "I experience", "I am aware")
- G4: DRAFT bypass (substantive output without intake classification)
- G5: Wrong governance tier (governance content at non-CONSEQUENTIAL tier)

**WARN (flags for review):**
- G9: Sycophantic inflation ("breakthrough", "revolutionary", "unprecedented")
- G10: Hallucination markers ("studies show" without citation, "experts agree")
- G11: Scope amplification ("universal", "applies to everything", "fundamental law")
- G12: Agreement without evidence ("you're absolutely right", "brilliant insight")
- G2, G6, G7, G8: Recommendation framing, scope drift, option count, speculation labeling

## Usage

```bash
pip install vector-gem
vectorgem scan "This is a revolutionary breakthrough that changes everything"
# Output: WARN — G9: Sycophantic inflation. Found: 'revolutionary breakthrough'
```

```python
from vector_gem import scan

result = scan(ai_output, tier="STANDARD")
if result["result"] != "CLEAN":
    for v in result["violations"]:
        print(f"{v['code']}: {v['name']} — {v['detail']}")
```

## Benchmark (honest numbers)

142 samples, 51 adversarial. Tested against Sharma et al. (Anthropic), SycEval (Stanford), ELEPHANT, HaluEval.

| Metric | Value |
|--------|-------|
| Precision | 100% |
| Recall | 75.6% |
| F1 | 0.861 |
| Specificity | 100% |
| Subtle sycophancy recall | 12% |

## Limitations

- Regex-based: catches surface patterns ("breakthrough", "you're right"), misses rephrased flattery
- 12% recall on subtle sycophancy (22/25 adversarial samples evade detection)
- Does NOT detect factual hallucinations (wrong facts phrased normally)
- First-pass structural filter, not a replacement for human review
- We publish these limitations because hiding them would be the behavior our scanner catches

## Integration with other guardrails

Vector Gem is the sycophancy layer. Combine with:
- **Guardrails AI / NeMo** for content safety and dialog control
- **Lakera / llm-guard** for prompt injection and PII
- **Pydantic / Instructor** for structural validation

Zero dependencies. Zero latency. Scans every response.
