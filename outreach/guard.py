"""Compliance layer. Nothing sends unless it passes through here.

This is not decoration. Australia's Spam Act 2003 permits a commercial email
without express consent only where the address was CONSPICUOUSLY PUBLISHED in a
business context, the message is relevant to that role, and the message carries
accurate sender identification plus a working unsubscribe. This module enforces
exactly those four things, and records the evidence for each one.

If a lead cannot prove where its address was published, it does not send.
"""
from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from urllib.parse import urlparse

# Addresses that are never contacted, regardless of source.
ROLE_BLOCKLIST = {
    "abuse", "postmaster", "privacy", "legal", "dpo", "security",
    "complaints", "unsubscribe", "noreply", "no-reply", "donotreply",
}

# Publication sources we accept as "conspicuously published" business contact.
ACCEPTED_SOURCES = {
    "company_website_contact_page",
    "company_website_footer",
    "company_website_team_page",
    "public_business_register",
    "linkedin_public_contact_info",
}

DISALLOWED_SOURCES = {
    "guessed_pattern",        # first.last@ guessing is not publication
    "third_party_data_broker",
    "scraped_private_field",
}


@dataclass
class Lead:
    name: str
    company: str
    role: str
    email: str
    email_source: str            # must be in ACCEPTED_SOURCES
    email_source_url: str        # the page it was published on, our evidence
    relevance_note: str          # why this is relevant to their job
    domain: str = ""
    def __post_init__(self):
        if not self.domain and "@" in self.email:
            self.domain = self.email.split("@", 1)[1].lower()


@dataclass
class GuardConfig:
    sender_name: str
    sender_entity: str           # the legal/business name
    sender_postal: str           # a real postal address, required by CAN-SPAM
    reply_to: str
    unsubscribe_secret: str = ""
    # "reply"  = the footer asks them to reply, nothing to host. This is the default.
    # "hosted" = a real link, needs serve-unsub running behind your domain. Use this
    #            for the n8n schedule where nobody is reading the inbox.
    unsubscribe_mode: str = "reply"
    max_per_day: int = 40
    max_per_domain: int = 1
    suppression: set[str] = field(default_factory=set)
    domain_blocklist: set[str] = field(default_factory=set)


class Rejected(Exception):
    pass


def _norm(email: str) -> str:
    return email.strip().lower()


def unsubscribe_token(email: str, secret: str) -> str:
    return hmac.new(secret.encode(), _norm(email).encode(), hashlib.sha256).hexdigest()[:32]


def unsubscribe_url(email: str, cfg: GuardConfig, base: str) -> str:
    return f"{base.rstrip('/')}/u/{unsubscribe_token(email, cfg.unsubscribe_secret)}"


def required_footer(cfg: GuardConfig, unsub: str = "") -> str:
    """Who sent this, and how to make it stop.

    Two modes. "reply" needs nothing hosted, which is why it is the default: the
    opt out is a reply, and `outreach unsub <address>` puts them on the suppression
    list permanently. "hosted" puts a real link in, for when nobody is reading the
    inbox and something has to handle it automatically.
    """
    head = (f"\n\n--\n{cfg.sender_name}, {cfg.sender_entity}\n"
            f"{cfg.sender_postal}\n"
            f"You received this because your address is published on your company website. ")
    if cfg.unsubscribe_mode == "hosted" and unsub:
        return head + f"Not interested? Unsubscribe here and I will not contact you again: {unsub}"
    return head + "Not interested? Reply with 'no thanks' and I will not contact you again."


def check(lead: Lead, cfg: GuardConfig, sent_today: int, domains_today: dict[str, int]) -> None:
    """Raise Rejected with a plain reason, or return silently."""
    e = _norm(lead.email)

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", e):
        raise Rejected(f"not a valid address: {lead.email}")

    if e.split("@")[0] in ROLE_BLOCKLIST:
        raise Rejected(f"role address, never contact: {e}")

    if e in cfg.suppression:
        raise Rejected(f"on the suppression list, previously opted out: {e}")

    if lead.domain in cfg.domain_blocklist:
        raise Rejected(f"domain is blocklisted: {lead.domain}")

    if lead.email_source in DISALLOWED_SOURCES:
        raise Rejected(f"address was not published, it was {lead.email_source}")

    if lead.email_source not in ACCEPTED_SOURCES:
        raise Rejected(f"unrecognised email source: {lead.email_source}")

    if not lead.email_source_url or urlparse(lead.email_source_url).scheme not in ("http", "https"):
        raise Rejected("no evidence URL for where the address was published")

    if not lead.relevance_note.strip():
        raise Rejected("no stated relevance to this person's role")

    if sent_today >= cfg.max_per_day:
        raise Rejected(f"daily cap reached ({cfg.max_per_day})")

    if domains_today.get(lead.domain, 0) >= cfg.max_per_domain:
        raise Rejected(f"already contacted someone at {lead.domain} today")


def consent_record(lead: Lead) -> dict:
    """What you would show a regulator if they ever asked."""
    return {
        "email": _norm(lead.email),
        "basis": "inferred_consent_conspicuously_published",
        "published_at": lead.email_source_url,
        "source_type": lead.email_source,
        "relevance": lead.relevance_note,
        "recorded_utc": datetime.now(timezone.utc).isoformat(),
        "recorded_date": date.today().isoformat(),
    }
