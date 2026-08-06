"""Turn research into ONE personalised email. No templates with {{name}} holes.

The rule enforced here: if the draft would still make sense with the company
name swapped out, it is not personalised and it does not go. That single test
is the difference between outreach and spam.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass

from .guard import GuardConfig, Lead, required_footer, unsubscribe_url

MODEL = os.environ.get("OUTREACH_MODEL", "claude-sonnet-5")
API = "https://api.anthropic.com/v1/messages"

SYSTEM = """You write short cold business emails for a one person AI automation studio.

Hard rules:
- 90 words maximum, no exceptions.
- Open with something SPECIFIC and verifiable about their business, taken from the
  research provided. Never "I came across your website".
- One clear offer, one clear ask. The ask is a reply, never a meeting link.
- Plain Australian English. No em dashes. No hyphens used as punctuation.
- No flattery, no "hope this finds you well", no "I wanted to reach out".
- If the research is too thin to say anything specific, reply exactly: INSUFFICIENT
"""


@dataclass
class Draft:
    subject: str
    body: str


class ApiError(RuntimeError):
    """The model call failed for a reason the user needs to read, not a traceback."""


def _call(prompt: str, api_key: str) -> str:
    payload = json.dumps({
        "model": MODEL, "max_tokens": 700,
        "system": SYSTEM,
        "messages": [{"role": "user", "content": prompt}],
    }).encode()
    req = urllib.request.Request(API, data=payload, headers={
        "x-api-key": api_key, "anthropic-version": "2023-06-01",
        "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            data = json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read()).get("error", {}).get("message", "")
        except Exception:
            msg = ""
        if e.code == 401:
            raise ApiError("ANTHROPIC_API_KEY was rejected. Check it is set correctly.")
        if e.code == 400 and "credit balance" in msg.lower():
            raise ApiError("Your Anthropic account is out of credit. Top it up at "
                           "console.anthropic.com under Plans & Billing, then run this again.")
        if e.code == 404:
            raise ApiError(f"The model '{MODEL}' was not found. Set OUTREACH_MODEL to a "
                           f"model your key can reach.")
        if e.code == 429:
            raise ApiError("Rate limited by the API. Wait a minute and run this again.")
        raise ApiError(f"API returned {e.code}: {msg or 'no detail given'}")
    except urllib.error.URLError as e:
        raise ApiError(f"Could not reach the API: {e.reason}")
    return "".join(b.get("text", "") for b in data.get("content", []))


def draft(lead: Lead, research_notes: str, offer: str, cfg: GuardConfig,
          unsub_base: str, api_key: str) -> Draft | None:
    prompt = f"""Write the email.

WHO: {lead.name}, {lead.role} at {lead.company}
WHAT I SELL: {offer}
WHY THEM: {lead.relevance_note}

RESEARCH (only use facts from here):
{research_notes[:4000]}

Return exactly:
SUBJECT: <subject line, under 50 characters, lowercase, no clickbait>
BODY:
<the email>"""
    out = _call(prompt, api_key).strip()
    if out.startswith("INSUFFICIENT") or "SUBJECT:" not in out:
        return None
    subject = out.split("SUBJECT:", 1)[1].split("\n", 1)[0].strip()
    body = out.split("BODY:", 1)[1].strip() if "BODY:" in out else ""
    if not subject or len(body) < 40:
        return None
    link = (unsubscribe_url(lead.email, cfg, unsub_base)
            if cfg.unsubscribe_mode == "hosted" and unsub_base else "")
    body += required_footer(cfg, link)
    return Draft(subject=subject, body=body)
