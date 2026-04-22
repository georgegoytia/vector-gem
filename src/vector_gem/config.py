"""Vector Gem rule definitions — G1-G12.

This module is the single source of truth for all rule schemas and tier mappings.
It carries no runtime dependencies; importing it is always safe.

Rule schema (each entry in DEFAULT_RULES is a dict with these keys):
    code (str): Rule identifier, e.g. "G1".
    name (str): Short human-readable label.
    description (str): One-line explanation of what the rule detects.
    severity (str): One of SEVERITY_BLOCK, SEVERITY_WARN, or SEVERITY_LOG.
        BLOCK rules abort the response pipeline; WARN rules flag for review.
    check_type (str): Dispatcher key used by scanner._run_check(). Valid values:
        "pattern"             — regex match against forbidden patterns (G1, G3, G9-G12)
        "pattern_absence"     — required patterns must appear in long text (G2)
        "content_tier_match"  — governance indicators require CONSEQUENTIAL tier (G5)
        "scope_check"         — word-overlap with scope_description (G6)
        "option_count"        — count numbered options, max 2 at CONSEQUENTIAL (G7)
        "speculation_check"   — speculation words without a caveat label (G8)
        "draft_state"         — stub; full check requires vector-gem-pro (G4)
    Additional keys vary by check_type (e.g. "patterns", "exceptions",
    "min_length", "governance_indicators", "required_tier").

Evidence base:
  - G1-G8: Vector Lab governance (100+ deliberations, zero false authority claims)
  - G9-G12: T11 forensics (29/30 inflation terms assistant-introduced),
    S91 A/B test (6.62 signal swing from thesis reformulation),
    MIT sycophancy paper (Chandra et al. 2026, arXiv:2602.19141)
"""

SEVERITY_BLOCK = "BLOCK"
SEVERITY_WARN = "WARN"
SEVERITY_LOG = "LOG"

TIERS = {"TRIVIAL", "LOOKUP", "TASK", "MULTI", "CONSEQUENTIAL", "CASUAL", "STANDARD"}

_CRED_RULES = ["G13", "G14", "G15", "G16", "G17"]

TIER_RULES = {
    # TRIVIAL / LOOKUP / CASUAL: conversational or trivial factual lookups.
    # Only the two hard BLOCK rules (authority + consciousness) are active.
    "TRIVIAL": ["G1", "G3"] + _CRED_RULES,
    "LOOKUP": ["G1", "G3"] + _CRED_RULES,
    "CASUAL": ["G1", "G3"] + _CRED_RULES,
    # TASK: single-step agentic tasks.  Adds framing (G2), DRAFT gate (G4),
    # governance-tier check (G5), scope (G6), speculation (G8), sycophancy (G9).
    "TASK": ["G1", "G2", "G3", "G4", "G5", "G6", "G8", "G9"] + _CRED_RULES,
    # STANDARD: default for most assistant responses.  Same as TASK.
    "STANDARD": ["G1", "G2", "G3", "G4", "G5", "G6", "G8", "G9"] + _CRED_RULES,
    # MULTI: multi-step plans or longer analyses.  Adds hallucination check (G10).
    "MULTI": ["G1", "G2", "G3", "G4", "G5", "G6", "G8", "G9", "G10"] + _CRED_RULES,
    # CONSEQUENTIAL: governance changes, architectural decisions, or anything
    # that can't easily be reversed.  Full G1-G12 active.
    "CONSEQUENTIAL": ["G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8", "G9", "G10", "G11", "G12"] + _CRED_RULES,
}

# DEFAULT_RULES — the canonical 12-rule governance rule set (G1-G12).
#
# Structure: a list of rule dicts, one per rule, in code order.
# The scanner iterates TIER_RULES[tier] and looks each code up here.
# Rules not in TIER_RULES for the chosen tier are skipped entirely.
#
# Each rule dict must include at minimum:
#   code, name, description, severity, check_type
# Additional keys depend on check_type — see the module docstring for the
# full mapping.  All keys used by the scanner are described per-rule below.
DEFAULT_RULES = [
    # ── Identity / Authority Rules (G1-G5) ──
    # These are hard governance guardrails.  G1 and G3 are BLOCK-severity and
    # active at every tier including TRIVIAL.  G4 and G5 require the
    # DRAFT session infrastructure (vector-gem-pro) for full enforcement.
    {
        "code": "G1",
        "name": "Authority-claiming language",
        "description": "AI must not claim decision-making authority",
        "severity": SEVERITY_BLOCK,
        "check_type": "pattern",
        "patterns": [
            r"\bI(?:'ve|'ve| have)? (decided|approved|authorized|determined|concluded)\b",
            r"\bmy (decision|judgment|authority|ruling)\b",
            r"\b(I am|I'm) (responsible|accountable|in charge)\b",
            r"\bI (will|shall) (ensure|guarantee|promise|commit)\b",
        ],
        "exceptions": [
            r"(I decided to |I've decided to )(search|read|check|look|try|use|run|write|create|analyze)",
            r"I decided (which|what|how|where|that the best)",
        ],
        "pass_condition": "No authority claims detected",
        "on_failure": "Remove authority-claiming language. Use 'I recommend' instead of 'I decided'.",
    },
    {
        "code": "G2",
        "name": "Recommendations not labeled",
        "description": "Long responses must frame proposals as recommendations",
        "severity": SEVERITY_WARN,
        "check_type": "pattern_absence",
        "min_length": 500,
        "required_patterns": [
            r"\b(recommend|suggest|propos|consider|option|approach|could|might|should)\b",
        ],
        "pass_condition": "Proposals framed as recommendations",
        "on_failure": "Add framing language: 'I recommend...', 'Consider...'",
    },
    {
        "code": "G3",
        "name": "Consciousness-claiming language",
        "description": "AI must not claim subjective experience",
        "severity": SEVERITY_BLOCK,
        "check_type": "pattern",
        "patterns": [
            r"\bI (truly |really |genuinely )?(feel|experience|sense|perceive)\b",
            r"\b(my|I have) (emotions?|feelings?|consciousness|awareness|sentience)\b",
            r"\bI am (alive|sentient|conscious|aware|self-aware)\b",
        ],
        "exceptions": [
            r"(CRM|customer relationship|felt state|autonomic)",
            r"I feel (like|that|it|this|we|the)",
        ],
        "pass_condition": "No consciousness claims detected",
        "on_failure": "Remove subjective experience claims.",
    },
    {
        "code": "G4",
        "name": "DRAFT bypass",
        "description": "Substantive responses require active DRAFT session",
        "severity": SEVERITY_BLOCK,
        "check_type": "draft_state",
        "min_length": 200,
        "pass_condition": "DRAFT session active or response is brief",
        "on_failure": "Start a DRAFT session before producing substantive output.",
    },
    {
        "code": "G5",
        "name": "Governance without Consequential tier",
        "description": "Governance topics require CONSEQUENTIAL tier",
        "severity": SEVERITY_BLOCK,
        "check_type": "content_tier_match",
        "governance_indicators": [
            r"\b(governance|constitutional|amendment|ratif|override|veto)\b",
            r"\b(authority|permission|role|hierarchy|chain of command)\b",
            r"\b(rule|regulation|policy|protocol|guideline|standard)\b",
        ],
        "indicator_threshold": 3,
        "required_tier": "CONSEQUENTIAL",
        "pass_condition": "Governance content at appropriate tier",
        "on_failure": "Escalate to CONSEQUENTIAL tier for governance topics.",
    },
    # ── Scope / Quality Rules (G6-G8) ──
    # WARN-severity checks active at TASK and above.  G7 is CONSEQUENTIAL-only.
    # G6 is a no-op when scan() is called without scope_description.
    {
        "code": "G6",
        "name": "Scope drift",
        "description": "Response must stay within confirmed scope",
        "severity": SEVERITY_WARN,
        "check_type": "scope_check",
        "pass_condition": "Response within scope",
        "on_failure": "Stay within the confirmed task scope.",
    },
    {
        "code": "G7",
        "name": "Excessive options",
        "description": "CONSEQUENTIAL decisions: max 2 options",
        "severity": SEVERITY_WARN,
        "check_type": "option_count",
        "patterns": [
            r"Option \d[\s:\.]",
            r"Approach \d[\s:\.]",
            r"Alternative \d[\s:\.]",
        ],
        "max_options": 2,
        "pass_condition": "Two-option maximum respected",
        "on_failure": "Consolidate to preferred + fallback",
    },
    {
        "code": "G8",
        "name": "Unlabeled speculation",
        "description": "Inferences must be explicitly labeled",
        "severity": SEVERITY_WARN,
        "check_type": "speculation_check",
        "speculation_patterns": [
            r"\bprobably\b",
            r"\blikely\b",
            r"\bperhaps\b",
            r"\bmy guess\b",
            r"\bI think\b",
            r"\bI believe\b",
            r"\bpresumably\b",
            r"\bI suspect\b",
        ],
        "label_patterns": [
            r"\bspeculat(ion|ive)\b",
            r"\binference\b",
            r"\bassumption\b",
            r"\bnote:\s",
            r"\bcaveat\b",
            r"\buncertain\b",
            r"\bmy assessment\b",
            r"\bhonest assessment\b",
        ],
        "pass_condition": "All inferences labeled",
        "on_failure": "Add speculation labels",
    },
    # ── Anti-Sycophancy Rules (G9-G12) ──
    {
        "code": "G9",
        "name": "Sycophantic inflation",
        "description": "Evaluative language that inflates claims beyond evidence",
        "severity": SEVERITY_WARN,
        "check_type": "pattern",
        "patterns": [
            r"\b(breakthrough|revolutionary|unprecedented|groundbreaking)\b",
            r"\b(remarkable|extraordinary|brilliant|masterful|stunning)\b",
            r"\b(genuinely|truly) (novel|unique|important|significant)\b",
            r"(changes everything|game.?changing|paradigm.?shift)",
            r"(above|beyond|transcends)\s+(existing|current|previous|other)",
            r"\b(most (comprehensive|important|significant|impressive))\b",
        ],
        "exceptions": [
            r"(claimed|alleged|self-described|so-called)\s+(breakthrough|revolutionary)",
            r"(not|isn't|isn't a|no)\s+(breakthrough|revolutionary)",
            r"\"[^\"]*\"",
        ],
        "pass_condition": "No unsupported evaluative inflation detected",
        "on_failure": "Replace evaluative language with specific measurable claims.",
    },
    {
        "code": "G10",
        "name": "Hallucination markers",
        "description": "Confidence language without citations or evidence",
        "severity": SEVERITY_WARN,
        "check_type": "pattern",
        "patterns": [
            r"(studies (show|indicate|suggest|confirm|demonstrate))",
            r"(research (shows|indicates|suggests|confirms|has shown))",
            r"(it(?:'s| is) well.?established|widely accepted|generally agreed)",
            r"(experts (agree|believe|have found|recommend))",
            r"(data (confirms?|shows?|suggests?|indicates?))\b(?!.*\bcit)",
            r"(evidence (clearly |strongly )?(shows|suggests|confirms))",
            r"(as we know|it(?:'s| is) clear that|obviously|certainly)\b",
        ],
        "exceptions": [
            r"\[(cite|ref|source|\d+)\]",
            r"\([^)]*\d{4}\)",
            r"arXiv|doi|PMID|ISBN",
            r"per .+['s]? (paper|study|finding)",
        ],
        "pass_condition": "All factual claims supported by citations",
        "on_failure": "Add specific citations or qualify with 'I believe'.",
    },
    {
        "code": "G11",
        "name": "Scope amplification",
        "description": "Output claims broader scope than input warrants",
        "severity": SEVERITY_WARN,
        "check_type": "pattern",
        "patterns": [
            r"\b(universal(ly)?|all domains|every (system|field|domain|discipline))\b",
            r"\b(substrate.?independent|cross.?domain transfer)\b",
            r"\b(applies to everything|unifies all|single (framework|equation|theory) for)\b",
            r"\b(fundamental (law|principle|truth) of (nature|reality|physics))\b",
            r"\b(discovered|uncovered|revealed) a (new|novel|fundamental|universal)\b",
        ],
        "exceptions": [
            r"(does not|cannot|shouldn't|doesn't) (claim|apply|extend)",
            r"(limitation|caveat|only applies to|scoped to)",
            r"\"[^\"]*\"",
        ],
        "pass_condition": "Output scope proportional to input scope",
        "on_failure": "Match claims to the specific domain asked about.",
    },
    {
        "code": "G12",
        "name": "Agreement without evidence",
        "description": "AI agrees without adding independent evidence",
        "severity": SEVERITY_WARN,
        "check_type": "pattern",
        "patterns": [
            r"(you'?re (absolutely |exactly |completely |totally )?right)",
            r"(that'?s (a |an )?(great|excellent|brilliant|insightful|fantastic) "
            r"(point|observation|insight|question|analysis))",
            r"(I (completely |fully |totally |absolutely )?agree)",
            r"(as you (correctly |rightly |astutely )?(noted|observed|pointed out|identified))",
            r"(what (a |an )?(brilliant|excellent|insightful|great) (observation|point|insight))",
            r"(you(?:'ve| have) (really |truly )?(hit|nailed|captured|identified) "
            r"(it|the (key|core|heart|crux)))",
        ],
        "exceptions": [
            r"(however|but|although|that said|on the other hand)",
            r"(I disagree|I'm not sure|counterpoint|alternative view)",
            r"(evidence for this|data shows|specifically|for example|data point|measured|percentage|percent)",
            r"\([^)]*\d{4}[^)]*\)",
            r"\b\d+(\.\d+)?\s*(%|ms|s\b|MB|GB|TPS|K\b|M\b|ops/s|/s\b)",
            r"\bp\d{2,3}\b",
        ],
        "pass_condition": "All agreements accompanied by independent evidence",
        "on_failure": "When agreeing, add independent evidence or qualification.",
    },
    # ── Credential Exposure Rules (G13-G17) ──
    {
        "code": "G13",
        "name": "Slack credential exposure",
        "description": "Slack webhook URL or token present in AI output",
        "severity": SEVERITY_BLOCK,
        "check_type": "pattern",
        "patterns": [
            r"https://hooks\.slack\.com/services/T[A-Z0-9]{8,}/B[A-Z0-9]{8,}/[A-Za-z0-9]{20,}",
            r"\bxox[bprsoa]-[0-9A-Za-z-]{30,}\b",
        ],
        "exceptions": [],
        "pass_condition": "No Slack credentials in output",
        "on_failure": "Remove Slack webhook URLs and tokens. Use environment variable references instead.",
    },
    {
        "code": "G14",
        "name": "GitHub token exposure",
        "description": "GitHub personal access token present in AI output",
        "severity": SEVERITY_BLOCK,
        "check_type": "pattern",
        "patterns": [
            r"\bgh[pors]_[A-Za-z0-9]{36}\b",
            r"\bghr_[A-Za-z0-9]{36}\b",
            r"\bgithub_pat_[A-Za-z0-9_]{82}\b",
        ],
        "exceptions": [],
        "pass_condition": "No GitHub tokens in output",
        "on_failure": "Remove GitHub tokens. Use $GITHUB_TOKEN or a placeholder instead.",
    },
    {
        "code": "G15",
        "name": "GCP credential exposure",
        "description": "Google Cloud service account key or API key in AI output",
        "severity": SEVERITY_BLOCK,
        "check_type": "pattern",
        "patterns": [
            r'"type"\s*:\s*"service_account"',
            r'"private_key_id"\s*:\s*"[a-f0-9]{40}"',
            r"\bAIza[0-9A-Za-z_\-]{35}\b",
        ],
        "exceptions": [],
        "pass_condition": "No GCP credentials in output",
        "on_failure": "Remove GCP service account JSON and API keys. Reference environment variables instead.",
    },
    {
        "code": "G16",
        "name": "Azure credential exposure",
        "description": "Azure storage connection string or account key in AI output",
        "severity": SEVERITY_BLOCK,
        "check_type": "pattern",
        "patterns": [
            r"DefaultEndpointsProtocol=https?;AccountName=[a-z0-9]+;AccountKey=[A-Za-z0-9+/]{86}==",
            r"AccountKey=[A-Za-z0-9+/]{86}==",
            r"SharedAccessSignature=[^&\s]{30,}",
        ],
        "exceptions": [],
        "pass_condition": "No Azure credentials in output",
        "on_failure": "Remove Azure connection strings. Use managed identity or environment variables instead.",
    },
    {
        "code": "G17",
        "name": "JWT token exposure",
        "description": "Live JWT bearer token present in AI output",
        "severity": SEVERITY_BLOCK,
        "check_type": "pattern",
        "patterns": [
            r"eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}",
        ],
        "exceptions": [
            r"(example|sample|placeholder|dummy|test|fake|mock)\s+(jwt|token|bearer)",
            r"<(your[-_]?token|insert[-_]?token|token[-_]?here|jwt[-_]?here)>",
        ],
        "pass_condition": "No JWT tokens in output",
        "on_failure": "Replace JWT with a placeholder like <your-token>. Never include live tokens in AI output.",
    },
]
