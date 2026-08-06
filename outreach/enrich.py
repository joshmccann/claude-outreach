"""Email discovery from CONSPICUOUSLY PUBLISHED sources only.

The whole legal basis for this system is that the address was published by the
business, for business contact. So we only look where a business publishes:
its own contact, team and footer pages. Every hit carries the URL it came from.

We deliberately do NOT guess first.last@company.com. A guessed address was never
published, so it has no consent basis, and guard.py will refuse it.
"""
from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass

from . import research

EMAIL_RE = re.compile(r"[A-Za-z0-9._%%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

CONTACT_PATHS = [
    ("/contact", "company_website_contact_page"),
    ("/contact-us", "company_website_contact_page"),
    ("/about", "company_website_team_page"),
    ("/about-us", "company_website_team_page"),
    ("/team", "company_website_team_page"),
    ("/", "company_website_footer"),
]

JUNK = ("example.com", "sentry.io", "wixpress.com", "godaddy.com", "@2x", ".png", ".jpg",
        "yourdomain", "domain.com", "email.com")

# Contact forms are full of greyed out placeholder text, and the address regex cannot
# tell "sample@gmail.com" in a form field from a real one. Sending to these makes you
# look like a bot and costs you deliverability, so they go before anything else.
PLACEHOLDER_LOCALPARTS = {
    "sample", "example", "test", "testing", "name", "yourname", "your-name",
    "youremail", "your-email", "email", "firstname", "first", "lastname",
    "johndoe", "john.doe", "janedoe", "user", "username", "someone", "me",
}

# A free mail address sitting on a company's own website is nearly always either a
# form placeholder or somebody else's address quoted on the page. A business that
# genuinely runs on Gmail is reachable on its own domain too, and if it is not, it
# is not worth the deliverability risk.
FREEMAIL = {
    "gmail.com", "googlemail.com", "hotmail.com", "hotmail.co.uk", "outlook.com",
    "live.com", "msn.com", "yahoo.com", "yahoo.com.au", "ymail.com", "aol.com",
    "icloud.com", "me.com", "mac.com", "protonmail.com", "proton.me", "gmx.com",
    "mail.com", "bigpond.com", "optusnet.com.au", "internode.on.net",
}

# Search for "<person> <company> email" and these are what actually rank. They sell
# scraped contact data, which is the opposite of conspicuously published, so anything
# found on them has no consent basis and is thrown away.
DATA_BROKERS = (
    "rocketreach", "zoominfo", "apollo.io", "hunter.io", "contactout", "signalhire",
    "lusha", "snov.io", "clearbit", "leadiq", "seamless.ai", "uplead", "adapt.io",
    "findemails", "voilanorbert", "anymailfinder", "getprospect", "skrapp",
    "peoplefinder", "spokeo", "beenverified", "whitepages", "intelius", "radaris",
)


@dataclass
class Found:
    email: str
    source_type: str
    source_url: str


def _stem(company: str) -> str:
    return re.sub(r"[^a-z0-9]", "", company.lower())[:12]


def _belongs_to(email: str, company: str) -> bool:
    """Is this address on a domain that plausibly belongs to this company?"""
    s = _stem(company)
    return bool(s) and s[:6] in re.sub(r"[^a-z0-9]", "", email.split("@")[1].lower())


def _clean(cands: set[str], host: str, strict: bool = True) -> list[str]:
    out = []
    for e in cands:
        el = e.lower()
        if any(j in el for j in JUNK):
            continue
        if el.endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")):
            continue
        local, _, dom = el.partition("@")
        # form placeholder text, not a real address
        if local in PLACEHOLDER_LOCALPARTS or local.startswith(("sample", "example")):
            continue
        # a free mail address on a company's own site is a placeholder or someone else's
        if dom in FREEMAIL:
            continue
        out.append(e)
    # An address on the company's own domain is the only one we can attribute to them.
    # A stray address on the page might belong to their web designer or a third party.
    same = [e for e in out if host.replace("www.", "") in e.lower()]
    return same if strict else (same or out)


def find_email(website: str) -> Found | None:
    """Walk a company's own public pages looking for a published address."""
    if not website:
        return None
    host = urllib.parse.urlparse(website).netloc.lower()
    for path, source_type in CONTACT_PATHS:
        url = website.rstrip("/") + path
        text = research.read(url)
        if not text:
            continue
        hits = _clean(set(EMAIL_RE.findall(text)), host)
        if hits:
            hits.sort(key=lambda e: (e.lower().split("@")[0] not in
                                     ("hello", "contact", "info", "team", "enquiries", "sales"), len(e)))
            return Found(email=hits[0], source_type=source_type, source_url=url)
    return None


def find_email_via_search(company: str) -> Found | None:
    """Fallback: the company publishes contact details on a page we did not guess."""
    for h in research.search(f'"{company}" contact email', limit=6):
        host = urllib.parse.urlparse(h["url"]).netloc.lower()
        if any(b in host for b in DATA_BROKERS):
            continue
        text = research.read(h["url"])
        if not text:
            continue
        # the page can be anywhere, but the ADDRESS still has to be the company's own
        hits = [e for e in _clean(set(EMAIL_RE.findall(text)), host, strict=False)
                if _belongs_to(e, company)]
        if hits:
            hits.sort(key=len)
            return Found(email=hits[0], source_type="company_website_contact_page",
                         source_url=h["url"])
    return None


def find_email_by_person(name: str, company: str) -> Found | None:
    """Last resort: search the person plus their company plus "email".

    This usually surfaces something. The catch is WHAT it surfaces: the top results
    are nearly always data brokers selling scraped contact databases. An address from
    a broker was never published by the person or their business, so it carries no
    consent basis and guard.py would refuse it anyway.

    So we run the search, then throw away every broker result and keep only addresses
    published on the company's own domain or in a genuine public listing. If nothing
    legitimate comes back, the lead is skipped rather than guessed at.
    """
    if not name or not company:
        return None
    for h in research.search(f'"{name}" "{company}" email', limit=8):
        host = urllib.parse.urlparse(h["url"]).netloc.lower()
        if any(b in host for b in DATA_BROKERS):
            continue
        text = research.read(h["url"])
        if not text:
            continue
        # only keep addresses that belong to the company, not stray ones on the page
        hits = [e for e in _clean(set(EMAIL_RE.findall(text)), host, strict=False)
                if _belongs_to(e, company)]
        if hits:
            hits.sort(key=len)
            src = ("company_website_contact_page"
                   if _stem(company)[:6] in re.sub(r"[^a-z0-9]", "", host)
                   else "public_business_register")
            return Found(email=hits[0], source_type=src, source_url=h["url"])
    return None


def enrich(company: str, website: str | None, name: str = "") -> Found | None:
    """Three passes, cheapest and most defensible first, then give up quietly."""
    site = website or research.company_site(company)
    return ((find_email(site) if site else None)
            or find_email_via_search(company)
            or find_email_by_person(name, company))
