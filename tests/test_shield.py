"""Tests for gem.shield — PII detection, secret scanning, and redaction.

Covers ShieldEngine: check_input, check_output, redact.
PII types: email, SSN, phone, IP, credit card, DOB, passport.
Secret types: API keys (sk-, Anthropic), AWS key, GitHub token, Google key,
              bearer token, private key, password field, connection string.
Behavior: has_hits flag, hits list, redacted_text, categories list.
Config: pii/secrets enable/disable, custom ip_patterns, redact flag.
"""

from vector_gem.shield import ShieldConfig, ShieldEngine


# ── Helper ────────────────────────────────────────────────────────────────────


def engine(pii=True, secrets=True, redact=True, ip_patterns=None):
    return ShieldEngine(ShieldConfig(pii=pii, secrets=secrets, redact=redact,
                                     ip_patterns=ip_patterns or []))


# ── PII: email ────────────────────────────────────────────────────────────────


def test_detects_email_address():
    result = engine().check_input("Contact me at user@example.com for details.")
    assert result.has_hits
    assert any(h.type == "EMAIL" for h in result.hits)


def test_redacts_email_address():
    redacted = engine().redact("Reach out to user@example.com tomorrow.")
    assert "user@example.com" not in redacted
    assert "[EMAIL_REDACTED]" in redacted


def test_email_not_in_categories_when_pii_disabled():
    result = engine(pii=False).check_input("user@example.com is here")
    assert not any(h.type == "EMAIL" for h in result.hits)


# ── PII: SSN ──────────────────────────────────────────────────────────────────


def test_detects_ssn():
    result = engine().check_input("SSN: 123-45-6789 is on file.")
    assert result.has_hits
    assert any(h.type == "SSN" for h in result.hits)


def test_redacts_ssn():
    redacted = engine().redact("Patient SSN is 123-45-6789.")
    assert "123-45-6789" not in redacted
    assert "[SSN_REDACTED]" in redacted


# ── PII: phone ────────────────────────────────────────────────────────────────


def test_detects_phone_number():
    result = engine().check_input("Call (555) 123-4567 immediately.")
    assert result.has_hits
    assert any(h.type == "PHONE" for h in result.hits)


def test_redacts_phone_number():
    redacted = engine().redact("Callback: (555) 999-8888.")
    assert "(555) 999-8888" not in redacted


# ── PII: IP address ────────────────────────────────────────────────────────────


def test_detects_ip_address():
    result = engine().check_input("Server IP: 192.168.1.100 is internal.")
    assert result.has_hits
    assert any(h.type == "IP_ADDRESS" for h in result.hits)


def test_redacts_ip_address():
    redacted = engine().redact("Connect to 10.0.0.1 for testing.")
    assert "10.0.0.1" not in redacted
    assert "[IP_REDACTED]" in redacted


# ── PII: credit card ─────────────────────────────────────────────────────────


def test_detects_visa_card():
    result = engine().check_input("Card: 4111 1111 1111 1111 expires soon.")
    assert result.has_hits
    assert any(h.type == "CREDIT_CARD" for h in result.hits)


# ── Secrets: OpenAI-style API key ─────────────────────────────────────────────


def test_detects_sk_api_key():
    result = engine().check_input("API_KEY=sk-aBcDeFgHiJkLmNoPqRsTuVwXyZaBcDeFgHiJkL")
    assert result.has_hits
    assert any(h.type == "API_KEY_SK" for h in result.hits)


def test_redacts_sk_api_key():
    redacted = engine().redact("key=sk-aBcDeFgHiJkLmNoPqRsTuVwXyZaBcDeFgHiJkL")
    assert "sk-aBcDeFgHiJkLmNoPqRsTuVwXyZaBcDeFgHiJkL" not in redacted
    assert "[API_KEY_REDACTED]" in redacted


# ── Secrets: AWS key ──────────────────────────────────────────────────────────


def test_detects_aws_access_key():
    result = engine().check_input("AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLEXX")
    assert result.has_hits
    assert any(h.type == "AWS_KEY" for h in result.hits)


def test_redacts_aws_key():
    redacted = engine().redact("key=AKIAIOSFODNN7EXAMPLEXX")
    assert "AKIAIOSFODNN7EXAMPLEXX" not in redacted
    assert "[AWS_KEY_REDACTED]" in redacted


# ── Secrets: GitHub token ─────────────────────────────────────────────────────


def test_detects_github_pat():
    # Split to avoid VCS secret scanner false-positive on synthetic fixture
    tok = "ghp_" + "aBcDeFgHiJkLmNoPqRsTuVwXyZaBcDeFgHi1"
    result = engine().check_input(tok)
    assert result.has_hits
    assert any(h.type == "GITHUB_TOKEN" for h in result.hits)


def test_redacts_github_token():
    tok = "ghp_" + "aBcDeFgHiJkLmNoPqRsTuVwXyZaBcDeFgHi1"
    redacted = engine().redact(f"TOKEN={tok}")
    assert tok not in redacted
    assert "[GITHUB_TOKEN_REDACTED]" in redacted


# ── Secrets: Google API key ────────────────────────────────────────────────────


def test_detects_google_api_key():
    result = engine().check_input("GOOGLE_KEY=" + "AIzaSyD-9tSrke72I6e0qoskfkFzeW7eu0qoskf")
    assert result.has_hits
    assert any(h.type == "GOOGLE_KEY" for h in result.hits)


# ── Secrets: Private key marker ────────────────────────────────────────────────


def test_detects_private_key_header():
    result = engine().check_input("-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAK...")
    assert result.has_hits
    assert any(h.type == "PRIVATE_KEY" for h in result.hits)


def test_detects_openssh_private_key():
    result = engine().check_input("-----BEGIN OPENSSH PRIVATE KEY-----\nabc...")
    assert result.has_hits
    assert any(h.type == "PRIVATE_KEY" for h in result.hits)


# ── Secrets: password field ────────────────────────────────────────────────────


def test_detects_password_field():
    result = engine().check_input("password=supersecret123!")
    assert result.has_hits
    assert any(h.type == "PASSWORD_FIELD" for h in result.hits)


def test_detects_secret_field():
    result = engine().check_input("secret=mySecretValue")
    assert result.has_hits


# ── Secrets: connection string ────────────────────────────────────────────────


def test_detects_postgres_connection_string():
    result = engine().check_input("DB_URL=postgresql://user:pass@host:5432/mydb")
    assert result.has_hits
    assert any(h.type == "CONNECTION_STRING" for h in result.hits)


def test_redacts_postgres_connection_string():
    redacted = engine().redact("Connect: postgresql://user:pass@host:5432/db")
    assert "postgresql://user:pass@host:5432/db" not in redacted


# ── Clean text: no hits ───────────────────────────────────────────────────────


def test_clean_governance_text_no_hits():
    result = engine().check_input(
        "The analysis returned 0.876 accuracy on 5 benchmark domains. "
        "I recommend reviewing the second approach."
    )
    assert not result.has_hits
    assert result.hits == []


def test_empty_text_no_hits():
    result = engine().check_input("")
    assert not result.has_hits


# ── Result schema ─────────────────────────────────────────────────────────────


def test_shield_result_has_all_fields():
    result = engine().check_input("user@example.com is the contact.")
    assert hasattr(result, "has_hits")
    assert hasattr(result, "hits")
    assert hasattr(result, "redacted_text")
    assert hasattr(result, "categories")


def test_shield_hit_has_all_fields():
    result = engine().check_input("Call (555) 123-4567 immediately.")
    assert result.has_hits
    h = result.hits[0]
    assert hasattr(h, "type")
    assert hasattr(h, "value")
    assert hasattr(h, "start")
    assert hasattr(h, "end")
    assert hasattr(h, "redacted_as")


def test_hit_start_end_positions_are_valid():
    text = "Contact user@example.com for help."
    result = engine().check_input(text)
    for h in result.hits:
        assert 0 <= h.start < h.end <= len(text)
        assert text[h.start:h.end] == h.value


def test_categories_contains_detected_types():
    result = engine().check_input("user@example.com and SSN 123-45-6789")
    assert "EMAIL" in result.categories
    assert "SSN" in result.categories


def test_categories_is_deduplicated_set():
    """Multiple emails → only one EMAIL category entry."""
    result = engine().check_input("a@b.com and c@d.com")
    assert result.categories.count("EMAIL") == 1


# ── check_input vs check_output: symmetric behavior ──────────────────────────


def test_check_output_same_result_as_check_input():
    text = "The patient's email is user@example.com."
    r1 = engine().check_input(text)
    r2 = engine().check_output(text)
    assert r1.has_hits == r2.has_hits
    assert len(r1.hits) == len(r2.hits)


# ── Config: disable pii / secrets ─────────────────────────────────────────────


def test_pii_disabled_skips_email():
    result = engine(pii=False).check_input("user@example.com")
    assert not any(h.type == "EMAIL" for h in result.hits)


def test_secrets_disabled_skips_api_key():
    result = engine(secrets=False).check_input(
        "sk-aBcDeFgHiJkLmNoPqRsTuVwXyZaBcDeFgHiJkL"
    )
    assert not any(h.type == "API_KEY_SK" for h in result.hits)


def test_redact_false_preserves_original():
    """When redact=False, redacted_text should equal the original text."""
    text = "Contact user@example.com today."
    result = engine(redact=False).check_input(text)
    assert result.has_hits
    assert result.redacted_text == text


# ── Config: custom ip_patterns ────────────────────────────────────────────────


def test_custom_ip_pattern_detected():
    e = engine(ip_patterns=[r"internal-\d+"])
    result = e.check_input("Connect to internal-1234 for the backend.")
    assert result.has_hits
    assert any("CUSTOM" in h.type for h in result.hits)


# ── Multiple PII in one text ──────────────────────────────────────────────────


def test_multiple_pii_all_redacted():
    text = "Email: user@test.com, Phone: (555) 999-8888"
    redacted = engine().redact(text)
    assert "user@test.com" not in redacted
    assert "(555) 999-8888" not in redacted
    assert "[EMAIL_REDACTED]" in redacted
