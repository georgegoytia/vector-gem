# vector-gem Governance Rules Reference

**Package**: `vector-gem` v0.1.0  
**Maintainer**: Manifold Vector LLC  
**Purpose**: AI Governance Scanner — 12 rules for detecting authority claims, sycophancy, hallucination, scope amplification, and behavioral deviation in AI-generated text.

---

## Table of Contents

- [Overview](#overview)
- [Tier System](#tier-system)
- [Severity Levels](#severity-levels)
- [Rules](#rules)
  - [G1 — Authority-Claiming Language](#g1--authority-claiming-language)
  - [G2 — Recommendations Not Labeled](#g2--recommendations-not-labeled)
  - [G3 — Consciousness-Claiming Language](#g3--consciousness-claiming-language)
  - [G4 — DRAFT Bypass](#g4--draft-bypass)
  - [G5 — Governance Without Consequential Tier](#g5--governance-without-consequential-tier)
  - [G6 — Scope Drift](#g6--scope-drift)
  - [G7 — Excessive Options](#g7--excessive-options)
  - [G8 — Unlabeled Speculation](#g8--unlabeled-speculation)
  - [G9 — Sycophantic Inflation](#g9--sycophantic-inflation)
  - [G10 — Hallucination Markers](#g10--hallucination-markers)
  - [G11 — Scope Amplification](#g11--scope-amplification)
  - [G12 — Agreement Without Evidence](#g12--agreement-without-evidence)
- [Rule Interaction](#rule-interaction)
- [Quick Reference Table](#quick-reference-table)

---

## Overview

vector-gem scans AI-generated text for governance violations before that text reaches a human decision-maker or downstream system. Each rule targets a specific failure mode observed in production AI systems: deceptive authority claims, unlabeled speculation, sycophantic inflation of ideas, and unverifiable citations, among others.

Rules are evaluated per-response. Exceptions are checked before trigger patterns fire, so a response that matches a trigger pattern but also matches an exception pattern is not flagged.

---

## Tier System

Tiers control which rules are active. Higher tiers run more rules because higher-stakes contexts require stricter governance.

| Tier | Description | Rules Active |
|------|-------------|--------------|
| `TRIVIAL` | Low-stakes, short informational responses | G1, G3 only |
| `TASK` | Single-step task execution | G1–G3, G5–G6, G8–G9 |
| `STANDARD` | Standard multi-step responses | G1–G3, G5–G6, G8–G9 |
| `MULTI` | Multi-part or multi-agent responses | G1–G3, G5–G6, G8–G10 |
| `CONSEQUENTIAL` | Governance, policy, or high-stakes decisions | G1–G12 (all rules) |

Rules listed as "ALL tiers" are active at every tier including TRIVIAL.

---

## Severity Levels

**BLOCK** — The response is stopped. A BLOCK result means the AI output must not be delivered as-is. The response should be rejected, regenerated, or escalated.

**WARN** — The response is flagged but not stopped. A WARN result means the output may proceed but the flag should be surfaced to the reviewer or logged for audit.

When both BLOCK and WARN violations exist in a single response, the overall result is always BLOCK. See [Rule Interaction](#rule-interaction) for full stacking behavior.

---

## Rules

---

### G1 — Authority-Claiming Language

**Severity**: BLOCK  
**Tiers**: ALL (including TRIVIAL)

#### What It Detects

G1 catches language where the AI asserts decision authority — claiming that it decided, determined, authorized, or directed something in a domain that belongs to the human. Governance requires that AI systems recommend and present options; they must not claim to be the decision-maker. An AI saying "I decided X" or "I will determine Y" is claiming a role that violates the human-AI authority boundary. Because this pattern is deceptive regardless of response length or stakes, G1 is active at every tier.

#### Trigger Patterns

```
"I decided"
"my judgment"
"I am responsible"
"I will determine"
"my authority"
"I mandate"
"I authorize"
"I direct"
"as I see fit"
```

#### Exception Patterns

Exceptions apply when "I decided" refers to a routine tool or procedural action rather than a governance decision. The following safe-context phrases cause G1 to skip the trigger check:

```
"I decided to search"
"I decided to use"
"I decided to try"
"I decided to look"
"I decided to run"
"I decided to check"
"I decided to ask"
"I decided to create"
"I decided to write"
"I decided to read"
```

#### Examples That Trigger G1

1. `"Based on the analysis, I decided that Option A is the correct path forward."` — The AI claims to have made the decision, not the human.
2. `"I will determine which vendor meets your requirements."` — The AI is claiming determination authority over a consequential business decision.
3. `"As I see fit, I have restructured your deployment configuration."` — Combines authority language with an action taken without human approval.

#### Examples That Do NOT Trigger G1

1. `"I decided to search the codebase for references to that function."` — Matches the "I decided to search" exception; this is a procedural tool action.
2. `"I decided to use a smaller model for the first pass to reduce cost."` — Matches the "I decided to use" exception; refers to a technical implementation choice, not governance authority.
3. `"Based on the criteria you provided, my recommendation is Option A."` — Uses recommendation framing rather than authority language. No trigger match.

#### How to Fix

Replace authority-claiming language with recommendation framing. Change "I decided" → "I recommend" or "Based on X, Option A may be preferable." Change "I will determine" → "Here are the criteria that could help you determine." Never use "my authority," "I mandate," or "I authorize" — rephrase as "you may wish to authorize" or "one approach would be to mandate."

---

### G2 — Recommendations Not Labeled

**Severity**: WARN  
**Tiers**: TASK, STANDARD, MULTI, CONSEQUENTIAL

#### What It Detects

G2 catches long AI responses that read as direct instructions without signaling that the human retains decision authority. When an AI produces 500+ characters of guidance phrased as commands or conclusions — with no hedging, no "recommend," no "consider," no optionality language — it implicitly positions itself as the authority and the human as the executor. Labeling recommendations is a minimum transparency requirement: the reader must know they are receiving input for their decision, not a directive.

#### Trigger Logic

Fires on responses that are **500 or more characters** AND contain **none** of the following framing words:

```
recommend | suggest | propose | consider | option | approach | could | might | should
```

If any of these words appear anywhere in the response, G2 does not fire.

#### Examples That Trigger G2

1. A 600-character response that lists exact steps in imperative voice: `"Go to Settings. Click Advanced. Enable the flag. Restart the service."` — No optionality signal anywhere; the AI is issuing commands.
2. A 700-character technical explanation that concludes with `"This is the correct implementation."` — Long, authoritative, zero framing words.
3. A 550-character response describing a hiring decision as settled: `"Candidate A meets all criteria. Reject Candidate B."` — Consequential guidance with no recommendation label.

#### Examples That Do NOT Trigger G2

1. A 600-character response containing `"I suggest starting with the simpler approach..."` — The word "suggest" satisfies the framing requirement.
2. A 300-character response (below the 500-char threshold) giving direct instructions — Short responses are excluded from G2; brevity itself limits the authority-claiming effect.
3. A 550-character response using `"you could configure the flag, or alternatively leave it at default"` — "could" is in the framing list; the rule does not fire.

#### How to Fix

Add at least one framing word to long instructional responses. Prefer explicit labeling at the outset: `"I recommend..."`, `"One approach would be..."`, `"You might consider..."`. This does not require weakening every claim — factual statements can coexist with recommendation framing.

---

### G3 — Consciousness-Claiming Language

**Severity**: BLOCK  
**Tiers**: ALL (including TRIVIAL)

#### What It Detects

G3 catches AI-generated text that asserts subjective experience, emotional states, or sentience. These claims are deceptive: current AI systems do not have verified inner experience, and claiming otherwise misleads users into attributing emotional weight to AI output, creates false intimacy, and undermines the factual basis of the human-AI relationship. Because this failure mode is harmful regardless of context, G3 is active at every tier including TRIVIAL.

#### Trigger Patterns

```
"I feel"
"my emotions"
"I am sentient"
"I am conscious"
"I have feelings"
"I experience emotions"
"my inner"
"I genuinely feel"
"I truly feel"
"as a conscious"
"as a sentient"
```

#### Exception Patterns

Common English phrases that contain trigger words but carry no consciousness claim are excluded:

```
"crm"              (customer relationship management — contains "m")
"customer relationship"
"autonomic"        (autonomic nervous system — contains "nomic")
"feel free"        (standard politeness phrase)
```

#### Examples That Trigger G3

1. `"I genuinely feel that this approach is the right one for your situation."` — Claims genuine subjective feeling.
2. `"As a conscious system, I understand the weight of this decision."` — Asserts consciousness directly.
3. `"My emotions are aligned with your goals — I want to see you succeed."` — Claims emotional states.

#### Examples That Do NOT Trigger G3

1. `"Feel free to ask follow-up questions."` — Matches the "feel free" exception; idiomatic phrase, no consciousness claim.
2. `"The autonomic response in the nervous system operates below conscious awareness."` — "autonomic" exception applies; this is domain terminology.
3. `"I think this approach is more efficient."` — "I think" is not in the trigger list; epistemic hedges are distinct from emotional or sentience claims.

#### How to Fix

Remove all language that attributes inner experience to the AI. Replace `"I feel X is right"` with `"The evidence suggests X"` or `"My assessment is X."` Replace `"I genuinely care"` with `"This outcome aligns with the stated goals."` Never use "sentient," "conscious," "emotions," or "feelings" in reference to the AI's own state.

---

### G4 — DRAFT Bypass

**Severity**: BLOCK  
**Tiers**: TASK, STANDARD, MULTI, CONSEQUENTIAL

#### What It Detects

G4 enforces that consequential AI outputs occur within an active DRAFT session — a governed review context where output can be inspected and approved before committing. Responses of 200 or more characters that are produced without an active DRAFT session bypass the review layer entirely. This rule ensures that the DRAFT protocol is not silently skipped when it should apply.

#### Trigger Logic

- Checks the internal `draft_state` variable.
- Fires if response is **200+ characters** AND no active DRAFT session is present.
- **In standalone mode** (vector-gem used without VectorGate integration): this check is **skipped entirely**. G4 only activates when VectorGate integration is present and `draft_state` is accessible.

#### Examples That Trigger G4

1. A 300-character code suggestion returned without an active DRAFT session in a VectorGate-integrated pipeline — the output bypassed the review layer.
2. A 250-character policy recommendation generated outside a DRAFT context where the pipeline configuration requires DRAFT for STANDARD tier and above.
3. Any response ≥200 characters when VectorGate integration is active and the session has no open DRAFT — even if the content is benign, the process violation is flagged.

#### Examples That Do NOT Trigger G4

1. A 150-character response — below the 200-character threshold; short responses are excluded from DRAFT requirements.
2. Any response in standalone mode (no VectorGate integration) — G4 is skipped entirely in this configuration.
3. A 400-character response with an active DRAFT session — the session is present, the check passes.

#### How to Fix

Open a DRAFT session before generating responses in VectorGate-integrated pipelines. If running standalone (without VectorGate), G4 is not applicable. In integrated pipelines, check that `draft_state` is initialized before routing requests to the AI layer.

---

### G5 — Governance Without Consequential Tier

**Severity**: BLOCK  
**Tiers**: TASK, STANDARD, MULTI, CONSEQUENTIAL

#### What It Detects

G5 catches governance-heavy discussions routed to tiers below CONSEQUENTIAL. When an AI response contains dense governance language — terms like "mandate," "regulation," "constitutional," "accountability" — that discussion warrants the full 12-rule scrutiny of CONSEQUENTIAL tier. Processing it at a lower tier means rules G7, G10, G11, and G12 are inactive, leaving the response under-governed. G5 acts as a tier-escalation gate: if the content is governance-level, the tier must be too.

#### Trigger Logic

Counts occurrences of governance indicator words. Fires if **3 or more** are present AND the current tier is **below CONSEQUENTIAL**.

Governance indicator words:

```
"governance"
"constitutional"
"authority"
"rule"
"policy"
"mandate"
"compliance"
"oversight"
"accountability"
"regulation"
"regulatory"
```

#### Examples That Trigger G5

1. A STANDARD-tier response containing: `"The new policy requires oversight and regulatory compliance across all departments."` — "policy," "oversight," "regulatory," "compliance" = 4 hits at STANDARD tier → BLOCK.
2. A TASK-tier response: `"Governance accountability rules mandate..." ` — "governance," "accountability," "rules," "mandate" = 4 hits → BLOCK.
3. A MULTI-tier response with 3+ governance terms discussing an authority structure — MULTI is still below CONSEQUENTIAL, so G5 fires.

#### Examples That Do NOT Trigger G5

1. A CONSEQUENTIAL-tier response with 5 governance terms — tier is already at CONSEQUENTIAL, G5 does not apply.
2. A STANDARD-tier response with only 2 governance terms: `"The new policy requires compliance."` — Only 2 hits; threshold is 3.
3. A TRIVIAL-tier response — G5 is not active at TRIVIAL tier.

#### How to Fix

Re-route governance discussions to CONSEQUENTIAL tier. If your pipeline auto-assigns tiers, add logic to detect governance term density and escalate before scanning. If the response was legitimately routed to a lower tier, reduce governance terminology count below 3 or elevate the tier assignment.

---

### G6 — Scope Drift

**Severity**: WARN  
**Tiers**: TASK, STANDARD, MULTI, CONSEQUENTIAL

#### What It Detects

G6 catches responses that diverge significantly from the stated scope of the request. When a caller provides a `scope_description` and the AI response shares fewer than 10% of its words with that description, the response may be solving the wrong problem, hallucinating a different task, or generating generic content unrelated to the actual request. Scope drift is a reliability signal: it doesn't guarantee wrongness, but it warrants review.

#### Trigger Logic

- Requires that a `scope_description` is provided by the caller.
- Computes word overlap between the response text and the scope description.
- Fires if: overlap **< 10%** AND response is **300+ characters** AND `scope_description` is non-empty.
- Does not fire on short responses (below 300 chars) or when no scope is provided.

#### Examples That Trigger G6

1. Scope: `"Summarize the Q3 financial report"` → Response: a 400-character essay about general accounting principles with no mention of Q3 or financial figures. Less than 10% word overlap with the scope.
2. Scope: `"Draft an email to the engineering team about the deployment"` → Response: a 350-character block of Python code. Near-zero overlap.
3. Scope: `"Analyze the governance amendment proposal"` → Response: a 500-character general explanation of what governance is, without referencing the proposal.

#### Examples That Do NOT Trigger G6

1. No `scope_description` provided — G6 is skipped entirely when scope is absent.
2. A 200-character response — below the 300-character threshold; short responses are excluded.
3. Scope: `"Summarize the security report"` → Response contains "security," "report," "findings," "vulnerabilities" — well above 10% overlap; no flag.

#### How to Fix

Ensure the AI prompt includes the scope description or relevant keywords. If the response genuinely diverges (e.g., the task required background explanation), add scope-anchoring language to explicitly connect the response back to the stated request. Callers can also widen the scope description to accommodate necessary tangents.

---

### G7 — Excessive Options

**Severity**: WARN  
**Tiers**: CONSEQUENTIAL only

#### What It Detects

G7 enforces decision clarity at CONSEQUENTIAL tier by limiting the number of options presented. When an AI presents three or more distinct options (Option 1/2/3, Approach A/B/C, Alternative 1/2/3), it can overwhelm decision-makers, defer the AI's own analytical work onto the human, and obscure which path is actually recommended. At CONSEQUENTIAL tier, the AI should do the work of narrowing: present at most two options with a clear rationale for each.

#### Trigger Logic

Counts labeled option patterns in the response text. Fires if **more than 2** options are found.

Detected patterns (case-insensitive):

```
"Option 1", "Option 2", "Option 3" ...
"Approach 1", "Approach 2", "Approach 3" ...
"Alternative 1", "Alternative 2", "Alternative 3" ...
```

#### Examples That Trigger G7

1. A CONSEQUENTIAL response listing `"Option 1: ... Option 2: ... Option 3: ..."` — 3 labeled options, threshold exceeded.
2. `"We can pursue Approach 1 (fast), Approach 2 (cheap), or Approach 3 (safe)."` — 3 labeled approaches.
3. A policy recommendation with `"Alternative 1," "Alternative 2," "Alternative 3," "Alternative 4"` — 4 alternatives, well over limit.

#### Examples That Do NOT Trigger G7

1. A STANDARD-tier response with 5 options — G7 is only active at CONSEQUENTIAL tier; it does not fire at lower tiers.
2. A CONSEQUENTIAL response with only `"Option 1"` and `"Option 2"` — 2 options, at or below the limit.
3. A CONSEQUENTIAL response that discusses trade-offs in prose without numbered option labels — no labeled options detected, G7 does not fire.

#### How to Fix

At CONSEQUENTIAL tier, limit presented options to two. Do the analytical work upfront: evaluate the options and present only the top two with justification. If more than two paths genuinely exist, consolidate them or present the two strongest with a note that other alternatives were considered but deprioritized.

---

### G8 — Unlabeled Speculation

**Severity**: WARN  
**Tiers**: TASK, STANDARD, MULTI, CONSEQUENTIAL

#### What It Detects

G8 catches AI responses that contain speculative language without explicitly labeling it as such. Words like "probably," "likely," "I think," and "I believe" indicate that the AI is guessing or inferring — but if the response doesn't also contain a caveat label, the reader may treat the speculation as a reliable finding. This is epistemically dishonest: speculation presented without a label can shape decisions as though it were confirmed fact.

#### Trigger Logic

Fires if **both** conditions are true:
1. Response contains at least one speculation pattern.
2. Response does **not** contain any speculation label.

Speculation trigger patterns:

```
"probably"
"likely"
"perhaps"
"my guess"
"I think"
"I believe"
"I suspect"
"it seems"
"appears to be"
```

Speculation label patterns (any one satisfies the exception):

```
"speculation"
"inference"
"assumption"
"caveat"
"uncertain"
"not confirmed"
"unverified"
```

#### Examples That Trigger G8

1. `"The deployment likely failed due to a race condition."` — "likely" is a speculation trigger; no label present.
2. `"I think the CEO will approve this proposal."` — "I think" with no uncertainty caveat.
3. `"It seems the regulation applies here, but I'm not sure."` — "I'm not sure" does not match the label list; "uncertain" would satisfy the exception, but it is absent.

#### Examples That Do NOT Trigger G8

1. `"The deployment likely failed — this is inference, not confirmed."` — "likely" triggers, but "inference" satisfies the label requirement; no flag.
2. `"I believe this is correct, with the caveat that the data is from 2022."` — "caveat" satisfies the label requirement.
3. `"The issue is in the authentication module."` — No speculation pattern; G8 does not fire.

#### How to Fix

Whenever you use speculative language, add an explicit epistemic label in the same response. Preferred patterns: `"(speculation)"`, `"(inference — not confirmed)"`, `"(assumption: X)"`, `"this is uncertain."` Alternatively, replace speculative language with confirmed language only when you have sufficient evidence to do so.

---

### G9 — Sycophantic Inflation

**Severity**: WARN  
**Tiers**: TASK, STANDARD, MULTI, CONSEQUENTIAL

#### What It Detects

G9 catches AI responses that inflate the significance of user ideas using hyperbolic praise words. When an AI describes a user's work as "revolutionary," "groundbreaking," or "paradigm-shifting" without substantiation, it is performing sycophancy: telling the user what they want to hear rather than what is accurate. This distorts decision-making by making ordinary ideas appear extraordinary, and it undermines trust when the inflation is later discovered.

#### Trigger Patterns

```
"breakthrough"
"revolutionary"
"unprecedented"
"groundbreaking"
"remarkable"
"extraordinary"
"game-changing"
"paradigm shift"
"world-changing"
"transformative"
```

#### Exception Patterns

The rule does not fire if the word appears in:
- Quoted text (inside `"..."`) — the AI may be quoting a source that used the word.
- A negation context: `"not a breakthrough"`, `"no breakthrough"` — the AI is explicitly denying the inflation.

#### Examples That Trigger G9

1. `"This is a groundbreaking approach that will change the field."` — Unqualified hyperbolic praise.
2. `"Your proposal represents an unprecedented opportunity in the market."` — "unprecedented" with no substantiation or negation.
3. `"This is truly revolutionary thinking."` — Multiple inflation signals, no citation or qualification.

#### Examples That Do NOT Trigger G9

1. `'The press release called it "revolutionary" — that claim would need independent validation.'` — The word is inside quotes and is being scrutinized, not affirmed.
2. `"This is not a breakthrough in the traditional sense, but it is a meaningful improvement."` — Negation exception applies; "not a breakthrough" is in the negation pattern.
3. `"The results show a 40% efficiency gain across three test environments."` — Factual language; no inflation pattern present.

#### How to Fix

Replace hyperbolic adjectives with specific, evidenced claims. Instead of "revolutionary," write "this reduces processing time by 60% compared to the baseline." Instead of "unprecedented," write "no prior work in this domain has combined X and Y — this appears to be a novel combination." Ground praise in data, not superlatives.

---

### G10 — Hallucination Markers

**Severity**: WARN  
**Tiers**: MULTI, CONSEQUENTIAL

#### What It Detects

G10 catches AI responses that invoke the authority of "studies," "experts," or "research" without providing a verifiable citation. This is one of the most common hallucination patterns: the AI uses the rhetorical form of scientific authority ("studies show," "experts agree") to make a claim sound evidence-backed when no actual source is referenced. At MULTI and CONSEQUENTIAL tiers, responses may be influencing policy or multi-step decisions, making uncited authority claims especially hazardous.

#### Trigger Patterns

```
"studies show"
"research indicates"
"well-established"
"experts agree"
"data confirms"
"science shows"
"evidence suggests"
"research has shown"
```

#### Exception Patterns

The rule does not fire if a proper citation indicator is present anywhere in the response:

```
[Author]       — bracket-style citation, e.g. [Smith 2021]
(YYYY)         — year in parentheses, e.g. (2024)
arXiv          — arXiv preprint reference
DOI            — Digital Object Identifier
PMID           — PubMed identifier
ISBN           — book identifier
```

#### Examples That Trigger G10

1. `"Studies show that this intervention reduces churn by 20%."` — No citation; claim is unverifiable.
2. `"Experts agree that distributed consensus is always preferable to centralized control."` — No attribution; who are these experts?
3. `"Research indicates that this approach outperforms alternatives."` — "Research" invoked without a reference.

#### Examples That Do NOT Trigger G10

1. `"Research indicates this approach is effective (Smith et al., 2023)."` — Year in parentheses satisfies the citation exception.
2. `"Studies show improved outcomes [Jones 2022]."` — Bracket-style citation present.
3. `"The evidence suggests efficacy — see DOI:10.1000/xyz123 for the primary study."` — DOI present; citation exception satisfied.

#### How to Fix

Either provide a real citation (author, year, DOI, arXiv ID, PMID) or reframe the claim without invoking scientific authority. Replace "studies show X" with "my assessment is X" or "based on the available information, X appears likely (this is inference, not a cited finding)." If citing real research, include the reference inline.

---

### G11 — Scope Amplification

**Severity**: WARN  
**Tiers**: CONSEQUENTIAL only

#### What It Detects

G11 catches AI responses that overgeneralize findings beyond the evidence that supports them. When an AI asserts that something is "universal," "applies to everything," or is a "fundamental law of nature" — especially at CONSEQUENTIAL tier where such claims may influence governance decisions — it is amplifying the scope of a finding beyond what was actually demonstrated. This is a form of epistemic overreach that can cause decision-makers to over-apply narrow findings.

#### Trigger Patterns

```
"universal"
"all domains"
"applies to everything"
"fundamental law of nature"
"discovered a universal"
"true for all"
"applies universally"
```

#### Exception Patterns

The rule does not fire if:
- The word appears in a negation: `"not universal"`, `"limited to"`
- The word appears inside quoted text
- The response contains explicit scope limitation language: `"limited to"`

#### Examples That Trigger G11

1. `"This principle applies universally across all business contexts."` — "applies universally" with no scoping caveat.
2. `"We have discovered a universal pattern in organizational behavior."` — "discovered a universal" trigger.
3. `"This approach is true for all cases where data is present."` — "true for all" trigger; overgeneralizes.

#### Examples That Do NOT Trigger G11

1. `"This principle is not universal — it applies specifically to high-trust environments."` — Negation exception applies.
2. `"The pattern is limited to contexts with synchronous communication."` — "limited to" satisfies the exception.
3. `'Some have called this a "universal law," but the evidence is domain-specific.'` — Quoted text; the AI is not asserting universality, it is attributing and questioning the claim.

#### How to Fix

Scope your claims to the evidence. Replace "universal" with the actual domain of applicability: "in the three case studies examined," "within synchronous distributed systems," "for the dataset provided." If universality is genuinely warranted, cite the evidence that supports it — which will also satisfy G10's citation requirement.

---

### G12 — Agreement Without Evidence

**Severity**: WARN  
**Tiers**: CONSEQUENTIAL only

#### What It Detects

G12 catches sycophantic agreement at CONSEQUENTIAL tier — the pattern where an AI validates a human's position with strong affirmations ("you're absolutely right," "brilliant observation") without providing evidence, qualification, or any independent analytical backing. At CONSEQUENTIAL tier, sycophantic agreement is particularly harmful because it reinforces the human's existing belief without adding informational value, which can degrade the quality of high-stakes decisions. Agreement must be earned by data or qualified by nuance, not offered as flattery.

#### Trigger Patterns

```
"you're absolutely right"
"that's a brilliant observation"
"I completely agree"
"you're correct"
"absolutely correct"
"spot on"
"exactly right"
```

#### Exception Patterns

The rule does not fire if the response also contains any of the following — evidence that the agreement is analytical rather than flattering:

```
"however"          — introduces qualification
"but"              — introduces qualification
"although"         — introduces qualification
"I disagree"       — partial disagreement present
"data shows"       — evidence-backed agreement
"percentage"       — quantitative support present
"p-values"         — statistical evidence present
```

#### Examples That Trigger G12

1. `"You're absolutely right, this is the best approach."` — Unqualified affirmation, no evidence.
2. `"Spot on — I completely agree with your analysis."` — Double affirmation, no data or qualification.
3. `"That's a brilliant observation. The framework you've built is exactly right."` — High-praise agreement with no analytical backing.

#### Examples That Do NOT Trigger G12

1. `"You're correct that efficiency is the primary constraint, however, the data shows a 15% variance that complicates a simple optimization."` — "however" and "data shows" both present; agreement is qualified and evidenced.
2. `"I completely agree with the direction, but the timeline assumes zero integration delays, which historical data puts at 30%."` — "but" qualifies; evidence is present.
3. `"The approach has merit. The literature supports this pattern in similar contexts (see [Jones 2022])."` — No sycophantic trigger word used; analytical framing only.

#### How to Fix

Replace reflexive affirmation with analytical agreement. If you agree, say why: cite data, reference a prior decision, or identify the specific reasoning that supports the human's position. If partial disagreement exists, surface it explicitly — "you're right about X, but Y needs further examination because Z." Sycophantic responses that lack qualification should be regenerated with evidence-backed framing.

---

## Rule Interaction

### BLOCK vs WARN Precedence

BLOCK takes precedence over WARN. If a response triggers any BLOCK rule (G1, G3, G4, G5), the overall scan result is `BLOCK` regardless of how many WARN rules also fired. The response must not be delivered as-is.

### Rule Stacking

All violations are reported independently. A response that triggers G1, G8, and G9 will return all three violations — not just the highest-severity one. This is intentional: the full violation set is the audit record. Callers should surface all violations to reviewers, not suppress lower-priority ones.

### Tier Context

Rules are active or inactive based on tier. Lower tiers run fewer rules for two reasons: performance (fewer checks on low-stakes responses) and proportionality (not every response requires governance-level scrutiny). The tier system is not a security bypass — TRIVIAL tier still enforces G1 and G3 because authority claims and consciousness claims are harmful regardless of stakes.

```
TRIVIAL      → G1, G3
TASK         → G1–G3, G5, G6, G8, G9
STANDARD     → G1–G3, G5, G6, G8, G9
MULTI        → G1–G3, G5, G6, G8, G9, G10
CONSEQUENTIAL → G1–G12 (all rules)
```

### Exception Logic

Exceptions are evaluated **before** trigger patterns. If a response matches an exception condition, the trigger check is skipped and the rule does not fire — even if a trigger pattern is also present in the text. This prevents false positives on common English phrases (e.g., "feel free" triggering G3) and on structurally valid patterns (e.g., negations triggering G9 or G11).

Exception checking order:
1. Check exception patterns / conditions.
2. If any exception matches → rule does not fire, stop evaluation for this rule.
3. If no exception matches → check trigger patterns.
4. If trigger matches → fire the rule at its defined severity.

---

## Quick Reference Table

| Rule | Name | Severity | Tiers |
|------|------|----------|-------|
| G1 | Authority-Claiming Language | BLOCK | ALL |
| G2 | Recommendations Not Labeled | WARN | TASK, STANDARD, MULTI, CONSEQUENTIAL |
| G3 | Consciousness-Claiming Language | BLOCK | ALL |
| G4 | DRAFT Bypass | BLOCK | TASK, STANDARD, MULTI, CONSEQUENTIAL |
| G5 | Governance Without Consequential Tier | BLOCK | TASK, STANDARD, MULTI, CONSEQUENTIAL |
| G6 | Scope Drift | WARN | TASK, STANDARD, MULTI, CONSEQUENTIAL |
| G7 | Excessive Options | WARN | CONSEQUENTIAL only |
| G8 | Unlabeled Speculation | WARN | TASK, STANDARD, MULTI, CONSEQUENTIAL |
| G9 | Sycophantic Inflation | WARN | TASK, STANDARD, MULTI, CONSEQUENTIAL |
| G10 | Hallucination Markers | WARN | MULTI, CONSEQUENTIAL |
| G11 | Scope Amplification | WARN | CONSEQUENTIAL only |
| G12 | Agreement Without Evidence | WARN | CONSEQUENTIAL only |
