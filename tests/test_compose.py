"""The draft assembly, with the model call stubbed out.

We are not testing whether the model writes a good email, that is a judgement call
you make when you read them. We are testing the things that must be true of EVERY
draft regardless of what the model returns: the legally required footer, a working
unsubscribe link, and a refusal to invent a draft out of nothing.

  python3 -m pytest tests/test_compose.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from outreach import compose  # noqa: E402
from outreach.guard import GuardConfig, Lead, unsubscribe_token  # noqa: E402

CFG = GuardConfig(
    sender_name="Test Sender",
    sender_entity="Test Business",
    sender_postal="PO Box 000, Your City",
    reply_to="you@yourdomain.com",
    unsubscribe_secret="test-secret",
)

LEAD = Lead(
    name="Sam Rivers", company="Plumb Co", role="Owner",
    email="info@plumbco.example",
    email_source="company_website_contact_page",
    email_source_url="https://plumbco.example/contact",
    relevance_note="Their contact page says quotes take 3 days.",
)

GOOD = """SUBJECT: those 3 day quotes
BODY:
Your contact page says quotes take three days to come back. That is the bit worth
fixing first, because it is where the jobs leak. I build the thing that reads the
enquiry and sends a priced quote back the same hour. Worth a reply?"""


def stub(text):
    return lambda prompt, key: text


def make(monkeypatch, text):
    monkeypatch.setattr(compose, "_call", stub(text))
    return compose.draft(LEAD, "research notes here", "AI automations", CFG,
                         "https://yourdomain.com", "fake-key")


def test_a_good_response_becomes_a_draft(monkeypatch):
    d = make(monkeypatch, GOOD)
    assert d.subject == "those 3 day quotes"
    assert "three days" in d.body


def test_every_draft_carries_the_required_sender_identification(monkeypatch):
    d = make(monkeypatch, GOOD)
    assert "Test Sender" in d.body
    assert "Test Business" in d.body
    assert "PO Box 000, Your City" in d.body, "postal address is legally required"


def test_by_default_the_opt_out_is_a_reply_with_nothing_to_host(monkeypatch):
    d = make(monkeypatch, GOOD)
    assert "Reply with 'no thanks'" in d.body
    assert "http" not in d.body.split("\n--\n", 1)[1], "reply mode must not put a link in"


def test_hosted_mode_puts_a_real_link_in(monkeypatch):
    CFG.unsubscribe_mode = "hosted"
    try:
        d = make(monkeypatch, GOOD)
        token = unsubscribe_token(LEAD.email, CFG.unsubscribe_secret)
        assert f"https://yourdomain.com/u/{token}" in d.body
    finally:
        CFG.unsubscribe_mode = "reply"


def test_the_unsubscribe_link_never_exposes_the_address(monkeypatch):
    d = make(monkeypatch, GOOD)
    footer = d.body.split("\n--\n", 1)[1]
    assert LEAD.email not in footer.replace("Unsubscribe", "")


def test_insufficient_research_produces_no_draft(monkeypatch):
    assert make(monkeypatch, "INSUFFICIENT") is None


def test_a_malformed_response_produces_no_draft(monkeypatch):
    assert make(monkeypatch, "here is your email!") is None
    assert make(monkeypatch, "SUBJECT: hi\nBODY:\ntoo short") is None


def test_api_failures_surface_as_a_readable_error(monkeypatch):
    import urllib.error, io

    def boom(url, timeout=0):
        raise urllib.error.HTTPError(
            "u", 400, "Bad Request", {},
            io.BytesIO(b'{"error":{"message":"Your credit balance is too low"}}'))

    monkeypatch.setattr(compose.urllib.request, "urlopen", boom)
    with pytest.raises(compose.ApiError, match="out of credit"):
        compose._call("prompt", "key")


def test_a_bad_key_says_so(monkeypatch):
    import urllib.error, io

    def boom(url, timeout=0):
        raise urllib.error.HTTPError("u", 401, "Unauthorized", {}, io.BytesIO(b"{}"))

    monkeypatch.setattr(compose.urllib.request, "urlopen", boom)
    with pytest.raises(compose.ApiError, match="ANTHROPIC_API_KEY"):
        compose._call("prompt", "key")
