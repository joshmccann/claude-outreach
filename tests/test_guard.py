"""The compliance guard, proven.

Ten leads go in. One is legitimate. Nine are the ways this goes wrong, and every
one of them has to be refused before anything reaches a mail server.

  python3 -m pytest tests/test_guard.py -q     run as tests
  python3 tests/test_guard.py                  run as a readable report
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from outreach.guard import GuardConfig, Lead, Rejected, check  # noqa: E402

CFG = GuardConfig(
    sender_name="Test Sender",
    sender_entity="Test Business",
    sender_postal="PO Box 000, Your City",
    reply_to="you@yourdomain.com",
    unsubscribe_secret="test-secret",
    max_per_day=40,
    max_per_domain=1,
    suppression={"gone@quitters.example"},
    domain_blocklist={"competitor.example"},
)


def lead(**over) -> Lead:
    base = dict(
        name="Sam Rivers",
        company="Plumb Co",
        role="Owner",
        email="sam@plumbco.example",
        email_source="company_website_contact_page",
        email_source_url="https://plumbco.example/contact",
        relevance_note="Their contact page says quotes take 3 days by hand.",
    )
    base.update(over)
    return Lead(**base)


# name, lead, sent_today, domains_today, expected reason fragment, short label
# expected None means the lead is legitimate and must pass.
CASES = [
    ("legit published address", lead(), 0, {}, None, ""),

    ("guessed address", lead(email_source="guessed_pattern"), 0, {},
     "was not published", "never published"),

    ("data broker address", lead(email_source="third_party_data_broker"), 0, {},
     "was not published", "bought, not published"),

    ("no evidence url", lead(email_source_url=""), 0, {},
     "no evidence URL", "no source page"),

    ("no relevance stated", lead(relevance_note="   "), 0, {},
     "no stated relevance", "not role relevant"),

    ("role address", lead(email="abuse@plumbco.example"), 0, {},
     "role address", "abuse@ is off limits"),

    ("previously opted out", lead(email="gone@quitters.example"), 0, {},
     "suppression list", "on suppression list"),

    ("blocklisted domain", lead(email="hi@competitor.example"), 0, {},
     "blocklisted", "blocklisted domain"),

    ("malformed address", lead(email="sam at plumbco"), 0, {},
     "not a valid address", "not an address"),

    ("daily cap hit", lead(), 40, {},
     "daily cap", "40 a day max"),

    ("2nd at same company", lead(), 0, {"plumbco.example": 1},
     "already contacted someone at", "one per company"),
]


@pytest.mark.parametrize("name,ld,sent,domains,expected,short", CASES,
                         ids=[c[0] for c in CASES])
def test_guard(name, ld, sent, domains, expected, short):
    if expected is None:
        check(ld, CFG, sent, domains)          # must not raise
        return
    with pytest.raises(Rejected) as e:
        check(ld, CFG, sent, domains)
    assert expected in str(e.value), f"{name}: rejected for the wrong reason: {e.value}"


def test_suppression_is_case_insensitive():
    with pytest.raises(Rejected, match="suppression list"):
        check(lead(email="GONE@Quitters.example"), CFG, 0, {})


def test_consent_record_names_the_evidence_page():
    from outreach.guard import consent_record
    r = consent_record(lead())
    assert r["published_at"] == "https://plumbco.example/contact"
    assert r["basis"] == "inferred_consent_conspicuously_published"
    assert r["relevance"]


def test_unsubscribe_token_is_stable_and_email_specific():
    from outreach.guard import unsubscribe_token
    a = unsubscribe_token("sam@plumbco.example", "s")
    assert a == unsubscribe_token("SAM@PlumbCo.example", "s")   # normalised
    assert a != unsubscribe_token("other@plumbco.example", "s")
    assert a != unsubscribe_token("sam@plumbco.example", "different-secret")


def _report() -> int:
    """Human readable version, this is what goes on screen."""
    blocked = 0
    for name, ld, sent, domains, expected, short in CASES:
        try:
            check(ld, CFG, sent, domains)
            if expected is None:
                print(f"PASS   {name}")
            else:
                print(f"LEAKED {name}  <- should have been blocked")
        except Rejected:
            blocked += 1
            print(f"BLOCK  {name:21} -> {short}")
    print(f"\n{blocked} of {len(CASES)} blocked. only published addresses send.")
    return 0


if __name__ == "__main__":
    raise SystemExit(_report())
