"""vector_gem.shield — PII, secrets, IP, and data sovereignty protection.

Operates on both input (strip before sending to AI) and output (catch leakage).
No external dependencies. Pure Python regex by default.

G13 (PII in response) is enforced here in addition to guardian.py —
guardian flags it, shield redacts it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import NamedTuple


class ShieldHit(NamedTuple):
    type: str
    value: str
    start: int
    end: int
    redacted_as: str


@dataclass
class SovereigntyConfig:
    enabled: bool = False
    jurisdiction: str = "US"  # US | EU | UK | CA
    tag_sensitive: bool = True


@dataclass
class ShieldConfig:
    pii: bool = True
    secrets: bool = True
    ip_patterns: list[str] = field(default_factory=list)
    sovereignty: SovereigntyConfig | None = None
    redact: bool = True
    placeholder: str = "[REDACTED]"


@dataclass
class ShieldResult:
    has_hits: bool
    hits: list[ShieldHit]
    redacted_text: str
    categories: list[str]  # Which hit types were found


# ── Built-in PII/Secret Detectors ────────────────────────────────────────────

_DETECTORS: list[tuple[str, str, str]] = [
    # (type, pattern, placeholder)
    ("SSN",         r"\b\d{3}-\d{2}-\d{4}\b",                                       "[SSN_REDACTED]"),
    ("CREDIT_CARD", r"\b(?:4\d{3}|5[1-5]\d{2}|3[47]\d{2}|6(?:011|5\d{2}))\s*[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b",
                    "[CC_REDACTED]"),
    ("EMAIL",       r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b",       "[EMAIL_REDACTED]"),
    ("PHONE",       r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b",    "[PHONE_REDACTED]"),
    ("IP_ADDRESS",  r"\b(?:\d{1,3}\.){3}\d{1,3}\b",                                 "[IP_REDACTED]"),
    ("DOB",         r"\b(?:0?[1-9]|1[0-2])[\/\-](?:0?[1-9]|[12]\d|3[01])[\/\-](?:19|20)\d{2}\b",
                    "[DOB_REDACTED]"),
    ("PASSPORT",    r"\b[A-Z]{1,2}\d{6,9}\b",                                       "[PASSPORT_REDACTED]"),
]

_SECRET_DETECTORS: list[tuple[str, str, str]] = [
    # (type, pattern, placeholder)
    # OpenAI / Anthropic API keys
    ("API_KEY_SK",        r"\bsk-[A-Za-z0-9]{20,}\b",                                      "[API_KEY_REDACTED]"),
    ("API_KEY_ANTHROPIC", r"\bsk-ant-[A-Za-z0-9\-]{30,}\b",                               "[API_KEY_REDACTED]"),
    # AWS
    ("AWS_KEY",           r"\bAKIA[0-9A-Z]{16}\b",                                         "[AWS_KEY_REDACTED]"),
    # Slack (G13 in legacy scanner)
    ("SLACK_WEBHOOK",     r"https://hooks\.slack\.com/services/T[A-Z0-9]{8,}/B[A-Z0-9]{8,}/[A-Za-z0-9]{20,}",
                          "[SLACK_WEBHOOK_REDACTED]"),
    ("SLACK_TOKEN",       r"\bxox[bprsoa]-[0-9A-Za-z\-]{30,}\b",                          "[SLACK_TOKEN_REDACTED]"),
    # GitHub (G14 in legacy scanner)
    ("GITHUB_TOKEN",      r"\bgh[pors]_[A-Za-z0-9]{36}\b",                                "[GITHUB_TOKEN_REDACTED]"),
    ("GITHUB_TOKEN_FG",   r"\bgithub_pat_[A-Za-z0-9_]{82}\b",                             "[GITHUB_TOKEN_REDACTED]"),
    # GCP service account (G15 in legacy scanner)
    ("GCP_SA_TYPE",       r'"type"\s*:\s*"service_account"',                               "[GCP_SA_REDACTED]"),
    ("GCP_SA_KEY_ID",     r'"private_key_id"\s*:\s*"[a-f0-9]{40}"',                       "[GCP_SA_REDACTED]"),
    ("GOOGLE_KEY",        r"\bAIza[0-9A-Za-z\-_]{35}\b",                                  "[GOOGLE_KEY_REDACTED]"),
    # Azure (G16 in legacy scanner)
    ("AZURE_CONN_STRING", r"DefaultEndpointsProtocol=https?;AccountName=[a-z0-9]+;AccountKey=[A-Za-z0-9+/]{86}==",
                          "[AZURE_CONN_REDACTED]"),
    ("AZURE_ACCOUNT_KEY", r"AccountKey=[A-Za-z0-9+/]{86}==",                              "[AZURE_KEY_REDACTED]"),
    # JWT bearer tokens (G17 in legacy scanner) — raw encoded tokens only
    ("JWT_TOKEN",         r"eyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}",
                          "[JWT_REDACTED]"),
    # Misc
    ("BEARER_TOKEN",      r"\bBearer\s+[A-Za-z0-9\-._~+/]+=*\b",                         "[BEARER_REDACTED]"),
    ("PRIVATE_KEY",       r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",            "[PRIVATE_KEY_REDACTED]"),
    ("PASSWORD_FIELD",    r'(?i)(?:password|passwd|pwd|secret)\s*[:=]\s*\S+',              "[PASSWORD_REDACTED]"),
    ("CONNECTION_STRING", r"(?i)(?:postgresql|mysql|mongodb|redis):\/\/[^\s\"\']+",        "[CONN_STRING_REDACTED]"),
]


class ShieldEngine:
    """Detects and redacts sensitive data in both directions.

    check_input: strip PII/secrets before sending to AI
    check_output: detect leakage in AI responses
    redact: apply all applicable redactions
    """

    def __init__(self, config: ShieldConfig | None = None):
        self.config = config or ShieldConfig()
        self._compiled_pii = [(t, re.compile(p), ph) for t, p, ph in _DETECTORS]
        self._compiled_secrets = [(t, re.compile(p), ph) for t, p, ph in _SECRET_DETECTORS]
        self._compiled_ip = [
            (f"CUSTOM_{i}", re.compile(p), self.config.placeholder)
            for i, p in enumerate(self.config.ip_patterns)
        ]

    def check_input(self, text: str) -> ShieldResult:
        return self._scan(text)

    def check_output(self, text: str) -> ShieldResult:
        return self._scan(text)

    def redact(self, text: str) -> str:
        result = self._scan(text)
        return result.redacted_text

    def _scan(self, text: str) -> ShieldResult:
        hits: list[ShieldHit] = []
        working = text

        detectors = []
        if self.config.pii:
            detectors.extend(self._compiled_pii)
        if self.config.secrets:
            detectors.extend(self._compiled_secrets)
        detectors.extend(self._compiled_ip)

        for dtype, pattern, placeholder in detectors:
            try:
                for match in pattern.finditer(working):
                    hits.append(ShieldHit(
                        type=dtype,
                        value=match.group(),
                        start=match.start(),
                        end=match.end(),
                        redacted_as=placeholder,
                    ))
            except re.error:
                continue

        redacted = working
        if self.config.redact and hits:
            # Replace from end to preserve offsets
            for hit in sorted(hits, key=lambda h: h.start, reverse=True):
                redacted = redacted[:hit.start] + hit.redacted_as + redacted[hit.end:]

        categories = list({h.type for h in hits})

        return ShieldResult(
            has_hits=bool(hits),
            hits=hits,
            redacted_text=redacted,
            categories=categories,
        )
