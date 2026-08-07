#!/usr/bin/env python3
"""claude-outreach: research on LinkedIn, outreach by email.

  outreach find    --icp "ecommerce founders in Sydney" --limit 20
  outreach enrich
  outreach brief   --offer "AI automations that save 20+ hours a week"
  outreach load-drafts drafts.json      # Claude writes them, no API key
  outreach serve-unsub                  # answers the unsubscribe links
  outreach review                       # print drafts, approve nothing yet
  outreach send    --approve            # requires the flag, sends nothing without it
  outreach unsub   someone@example.com
"""
from __future__ import annotations

import argparse, pathlib, os, sys, yaml
from pathlib import Path

from . import compose, enrich as enrich_mod, guard, research
from .store import Store

CFG = Path("config/outreach.yaml")
ENVFILE = Path(".env")


def load_env():
    """Read .env into the environment. Written by `outreach setup`, gitignored.

    Beginners should not have to learn what a shell profile is just to send an
    email. Anything already set in the real environment wins.
    """
    if not ENVFILE.exists():
        return
    for line in ENVFILE.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        os.environ.setdefault(k.strip(), v.strip())


def cfg() -> dict:
    if not CFG.exists():
        sys.exit("No config yet. Run this first:\n\n"
                 "    python3 -m outreach.cli setup\n")
    return yaml.safe_load(CFG.read_text())


def unsub_link(email: str, c: dict, gc: guard.GuardConfig) -> str:
    """The hosted opt out link, or empty when we are using reply based opt out."""
    if gc.unsubscribe_mode != "hosted":
        return ""
    if not gc.unsubscribe_secret:
        sys.exit("unsubscribe_mode is 'hosted' but OUTREACH_UNSUB_SECRET is not set")
    return guard.unsubscribe_url(email, gc, c["unsubscribe_base_url"])


def guard_cfg(c: dict, st: Store) -> guard.GuardConfig:
    s = c["sender"]
    return guard.GuardConfig(
        sender_name=s["name"], sender_entity=s["entity"], sender_postal=s["postal"],
        reply_to=s["reply_to"],
        unsubscribe_mode=c.get("unsubscribe_mode", "reply"),
        unsubscribe_secret=os.environ.get("OUTREACH_UNSUB_SECRET", ""),
        max_per_day=c["limits"]["max_per_day"],
        max_per_domain=c["limits"]["max_per_domain"],
        suppression=st.suppression(),
        domain_blocklist=set(d.lower() for d in c.get("domain_blocklist", [])))


FIND_BLOCKED = """
No search results came back, and that is almost certainly not your fault.

Every keyless search engine now serves a bot challenge to automated queries, so
this command only works with a Brave API key set:

    export BRAVE_API_KEY=...        free tier, 2,000 queries a month

You do not need one. The better path is to let Claude do the searching, because
Claude is not a bot being challenged, it is a person's session:

  1. Open Claude Code in this folder
  2. Ask: "Find me 20 <your ICP>. Save them to prospects.json with
     name, company, role, linkedin_url, website and signal for each."
  3. Run: python3 -m outreach.cli add prospects.json

Everything after that step is identical. Page READS still need no key at all,
which is where most of the work happens.
"""


def cmd_find(a):
    st, c = Store(), cfg()
    found = research.find_prospects(a.icp, limit=a.limit)
    if not found:
        sys.exit(FIND_BLOCKED)
    n = 0
    for p in found:
        if not p.company:
            continue
        site = research.company_site(p.company)
        st.upsert_lead(email=f"pending::{p.linkedin_url}", name=p.name, company=p.company,
                       role=p.role, domain="", email_source="", email_source_url="",
                       relevance=p.signal, linkedin_url=p.linkedin_url,
                       website=site or "", research="", found_on="")
        n += 1
        print(f"  {p.name:28} {p.role[:24]:26} {p.company[:26]:28} {site or ''}")
    print(f"\n{n} prospects saved. Next: outreach enrich")


def cmd_add(a):
    """Ingest prospects Claude already found. This is the primary path.

    Claude has web search. The CLI does not need its own. Claude finds the people,
    writes them to JSON, and this loads them for enrichment. Zero keys, and it is
    the only search that does not get bot challenged.

    Expected JSON: [{"name":..,"company":..,"role":..,"linkedin_url":..,"website":..,"signal":..}]
    """
    import json as _json
    data = _json.loads(Path(a.file).read_text())
    st = Store()
    for p in data:
        st.upsert_lead(email=f"pending::{p.get('linkedin_url') or p['company']}",
                       name=p.get("name", ""), company=p["company"], role=p.get("role", ""),
                       domain="", email_source="", email_source_url="",
                       relevance=p.get("signal", ""), linkedin_url=p.get("linkedin_url", ""),
                       website=p.get("website", ""), research="", found_on="")
        print(f"  added {p['company']}")
    print(f"\n{len(data)} prospects added. Next: outreach enrich")


def cmd_enrich(a):
    cfg()                      # fail early and clearly if they have not run setup
    st = Store()
    rows = st.db.execute("SELECT * FROM leads WHERE email LIKE 'pending::%'").fetchall()
    if not rows:
        sys.exit("Nothing to look up yet. You need some prospects first.\n\n"
                 "Ask Claude, in this folder:\n\n"
                 '  "Find me 20 <the kind of business you want>. Save them to\n'
                 '   prospects.json with name, company, role, linkedin_url,\n'
                 '   website and signal for each."\n\n'
                 "Then run: python3 -m outreach.cli add prospects.json\n")
    ok = 0
    for r in rows:
        f = enrich_mod.enrich(r["company"], r["website"], r["name"])
        if not f:
            print(f"  no published address  {r['company']}")
            continue
        notes = research.read(r["website"]) if r["website"] else ""
        st.db.execute("DELETE FROM leads WHERE email=?", (r["email"],))
        st.upsert_lead(email=f.email.lower(), name=r["name"], company=r["company"],
                       role=r["role"], domain=f.email.split("@")[1].lower(),
                       email_source=f.source_type, email_source_url=f.source_url,
                       relevance=r["relevance"], linkedin_url=r["linkedin_url"],
                       website=r["website"], research=(notes or "")[:6000], found_on=f.source_url)
        ok += 1
        print(f"  {f.email:38} <- {f.source_type}")
    if not ok:
        print("\nNo published addresses found for any of them. That happens when the\n"
              "businesses do not put an address on their site. Try a different set.")
    else:
        print(f"\n{ok} address(es) found. Next:\n\n"
              '  python3 -m outreach.cli brief --offer "<what you sell>"\n')


def _passing(st, gc):
    """Every queued lead that clears the guard, with its research attached."""
    for r in st.queued(limit=10_000):
        lead = guard.Lead(name=r["name"], company=r["company"], role=r["role"],
                          email=r["email"], email_source=r["email_source"],
                          email_source_url=r["email_source_url"],
                          relevance_note=r["relevance"])
        try:
            guard.check(lead, gc, st.sent_today(), st.domains_today())
        except guard.Rejected as e:
            print(f"  skip  {r['email']:34} {e}")
            continue
        yield lead, r


def cmd_brief(a):
    """Write the briefs out for Claude to draft from. No API key needed.

    This is the normal path. You are already sitting in Claude, so there is no
    reason to pay a second time for the same model to write the same email.
    """
    import json as _json
    st, c = Store(), cfg()
    gc = guard_cfg(c, st)
    briefs = [{
        "email": lead.email,
        "name": lead.name,
        "company": lead.company,
        "role": lead.role,
        "why_them": lead.relevance_note,
        "research": (r["research"] or r["relevance"])[:4000],
    } for lead, r in _passing(st, gc)][:a.limit]

    if not briefs:
        sys.exit("nothing queued to draft. Run enrich first.")
    Path(a.out).write_text(_json.dumps({"offer": a.offer, "rules": compose.SYSTEM,
                                        "briefs": briefs}, indent=2))
    print(f"\n{len(briefs)} briefs written to {a.out}\n")
    print("Now ask Claude, in this folder:\n")
    print(f'  Read {a.out}. Write one email per brief following the rules in the file.')
    print(f'  Save them to drafts.json as [{{"email":..,"subject":..,"body":..}}].\n')
    print("Then: python3 -m outreach.cli load-drafts drafts.json")


def cmd_load_drafts(a):
    """Take the drafts Claude wrote and put them through the guard.

    The footer is appended HERE, not by Claude, so the sender identification and
    the unsubscribe link cannot be forgotten or reworded.
    """
    import json as _json
    st, c = Store(), cfg()
    gc = guard_cfg(c, st)
    by_email = {d["email"].lower(): d for d in _json.loads(Path(a.file).read_text())}
    made = 0
    for lead, _ in _passing(st, gc):
        d = by_email.get(lead.email.lower())
        if not d:
            print(f"  skip  {lead.email:34} no draft written for them")
            continue
        body = d["body"].strip()
        if len(body) < 40 or not d.get("subject"):
            print(f"  skip  {lead.email:34} draft is empty or has no subject")
            continue
        body += guard.required_footer(gc, unsub_link(lead.email, c, gc))
        st.record(lead.email, d["subject"], body, "draft", guard.consent_record(lead))
        made += 1
        print(f"  draft {lead.email:34} {d['subject']}")
    print(f"\n{made} drafts loaded. Next: outreach review")


def cmd_draft(a):
    st, c = Store(), cfg()
    gc = guard_cfg(c, st)
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        sys.exit("ANTHROPIC_API_KEY is not set.\n\n"
                 "You probably do not need it. Use the no key path instead:\n"
                 "  python3 -m outreach.cli brief --offer \"...\"\n\n"
                 "This command exists for headless runs where there is\n"
                 "no Claude session to write the copy.")
    made = 0
    for lead, r in list(_passing(st, gc))[:a.limit]:
        try:
            d = compose.draft(lead, r["research"] or r["relevance"], a.offer, gc,
                              c.get("unsubscribe_base_url", ""), key)
        except compose.ApiError as e:
            sys.exit(f"\n{e}\n\nNothing was drafted. Fix that and run this again.")
        if not d:
            print(f"  skip  {lead.email:34} not enough to personalise")
            continue
        st.record(lead.email, d.subject, d.body, "draft", guard.consent_record(lead))
        made += 1
        print(f"  draft {lead.email:34} {d.subject}")
    skipped = st.unenriched()
    if skipped:
        print(f"\n({skipped} prospects still have no published address, they are not queued)")
    print(f"\n{made} drafts written. Next: outreach review")


def cmd_review(a):
    st = Store()
    for r in st.db.execute("SELECT * FROM sends WHERE status='draft'"):
        print("=" * 72)
        print(f"TO      {r['email']}\nSUBJECT {r['subject']}\n\n{r['body']}\n")
    print("Nothing has been sent. Run: outreach send --approve")


def _build_message(r, gc, c, from_addr):
    """The exact message that goes out, headers and all. Shared by both modes."""
    from email.message import EmailMessage
    m = EmailMessage()
    m["From"] = f"{gc.sender_name} <{from_addr}>"
    m["To"] = r["email"]; m["Reply-To"] = gc.reply_to; m["Subject"] = r["subject"]
    link = unsub_link(r["email"], c, gc)
    if link:
        m["List-Unsubscribe"] = f"<{link}>"
        # RFC 8058. Gmail and Yahoo require one click opt out from bulk senders.
        m["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    m.set_content(r["body"])
    return m


def cmd_send_draft_mode(a):
    """No SMTP. Guard still runs, then each approved email is written to outbox/ as a
    .eml so the headers survive. The user sends them from their own client."""
    st, c = Store(), cfg()
    gc = guard_cfg(c, st)
    from_addr = c.get("from_address") or gc.reply_to
    out = pathlib.Path("outbox"); out.mkdir(exist_ok=True)
    rows = st.db.execute("SELECT * FROM sends WHERE status='draft'").fetchall()
    done = 0
    for r in rows:
        lead_row = st.db.execute("SELECT * FROM leads WHERE email=?", (r["email"],)).fetchone()
        lead = guard.Lead(name=lead_row["name"], company=lead_row["company"],
                          role=lead_row["role"], email=lead_row["email"],
                          email_source=lead_row["email_source"],
                          email_source_url=lead_row["email_source_url"],
                          relevance_note=lead_row["relevance"])
        try:
            guard.check(lead, gc, st.sent_today(), st.domains_today())
        except guard.Rejected as e:
            print(f"  blocked {r['email']}: {e}")
            st.db.execute("UPDATE sends SET status='blocked' WHERE id=?", (r["id"],))
            st.db.commit()
            continue
        m = _build_message(r, gc, c, from_addr)
        path = out / f"{r['email'].replace('@', '_at_')}.eml"
        path.write_text(str(m))
        st.db.execute("UPDATE sends SET status='exported' WHERE id=?", (r["id"],))
        st.db.commit(); done += 1
        print(f"  wrote {path}")
    print(f"\n{done} written to outbox/. Open them in your mail client and send.")
    print("These count against your daily cap, because they are about to go out.")


def cmd_send(a):
    if not a.approve:
        sys.exit("refusing to send without --approve")
    if cfg().get("delivery_mode", "smtp") == "draft":
        return cmd_send_draft_mode(a)
    import smtplib
    st, c = Store(), cfg()
    gc = guard_cfg(c, st)
    host, port = c["smtp"]["host"], c["smtp"]["port"]
    user, pw = os.environ["SMTP_USER"], os.environ["SMTP_PASS"]
    rows = st.db.execute("SELECT * FROM sends WHERE status='draft'").fetchall()
    sent = 0
    with smtplib.SMTP(host, port) as s:
        s.starttls(); s.login(user, pw)
        for r in rows:
            lead_row = st.db.execute("SELECT * FROM leads WHERE email=?", (r["email"],)).fetchone()
            lead = guard.Lead(name=lead_row["name"], company=lead_row["company"],
                              role=lead_row["role"], email=lead_row["email"],
                              email_source=lead_row["email_source"],
                              email_source_url=lead_row["email_source_url"],
                              relevance_note=lead_row["relevance"])
            try:
                guard.check(lead, gc, st.sent_today(), st.domains_today())
            except guard.Rejected as e:
                print(f"  blocked {r['email']}: {e}")
                st.db.execute("UPDATE sends SET status='blocked' WHERE id=?", (r["id"],))
                continue
            m = _build_message(r, gc, c, user)
            s.send_message(m)
            st.db.execute("UPDATE sends SET status='sent' WHERE id=?", (r["id"],))
            st.db.commit(); sent += 1
            print(f"  sent  {r['email']}")
    print(f"\n{sent} sent.")


def cmd_setup(a):
    from .setup import run
    run()


def cmd_doctor(a):
    """Check everything before the user finds out the hard way."""
    from .setup import test_smtp
    ok = True

    def check(label, problem=None):
        nonlocal ok
        print(f"  {'ok  ' if not problem else 'FAIL'}  {label}")
        if problem:
            ok = False
            for line in str(problem).splitlines():
                print(f"        {line}")

    print("\nChecking your setup\n")

    if not CFG.exists():
        check("config file", "No config yet. Run: python3 -m outreach.cli setup")
        sys.exit(1)
    c = yaml.safe_load(CFG.read_text())
    check("config file")

    s_ = c.get("sender", {})
    missing = [k for k in ("name", "entity", "postal", "reply_to") if not s_.get(k)]
    check("your details", f"missing from the config: {', '.join(missing)}" if missing else None)
    check("postal address",
          "still the placeholder. Put a real address in, it goes in every email."
          if "PUT A REAL" in str(s_.get("postal", "")) else None)

    user, pw = os.environ.get("SMTP_USER"), os.environ.get("SMTP_PASS")
    check("mail login found",
          "SMTP_USER or SMTP_PASS not set. Run: python3 -m outreach.cli setup"
          if not (user and pw) else None)

    if user and pw:
        sm = c.get("smtp", {})
        problem = test_smtp(sm.get("host", ""), int(sm.get("port", 587)), user, pw)
        check(f"mail login works ({sm.get('host')})", problem)

    if c.get("unsubscribe_mode") == "hosted":
        check("unsubscribe endpoint",
              "unsubscribe_mode is 'hosted' but OUTREACH_UNSUB_SECRET is not set"
              if not os.environ.get("OUTREACH_UNSUB_SECRET") else None)

    st = Store()
    n = len(st.queued(limit=10_000))
    print(f"\n  {n} lead(s) ready to draft, {st.unenriched()} still need an address")
    print("\n" + ("Everything checks out. You are ready to go.\n" if ok
                  else "Fix the FAIL lines above, then run this again.\n"))
    sys.exit(0 if ok else 1)


def cmd_unsub(a):
    Store().suppress(a.email)
    print(f"{a.email} suppressed, will never be contacted again")


def cmd_unsub_token(a):
    """Opt someone out from the token in their unsubscribe link.

    The link never contains an address, only an HMAC of one, so this resolves it
    back against the people we have actually emailed. This is what the hosted
    webhook calls.
    """
    from .unsubscribe import unsubscribe
    email = unsubscribe(a.token, os.environ["OUTREACH_UNSUB_SECRET"], Store())
    if not email:
        sys.exit("token not recognised, nothing suppressed")
    print(f"{email} suppressed, will never be contacted again")


def cmd_serve(a):
    """Answer the unsubscribe links the emails carry. Must be running before you send."""
    from .unsubscribe import Handler
    from http.server import HTTPServer
    Handler.secret = os.environ["OUTREACH_UNSUB_SECRET"]
    print(f"unsubscribe endpoint on :{a.port}")
    print(f"point {cfg().get('unsubscribe_base_url', '<your domain>')}/u/ at this")
    HTTPServer(("0.0.0.0", a.port), Handler).serve_forever()


def main():
    p = argparse.ArgumentParser(prog="outreach")
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("find");   f.add_argument("--icp", required=True); f.add_argument("--limit", type=int, default=20); f.set_defaults(fn=cmd_find)
    sub.add_parser("setup").set_defaults(fn=cmd_setup)
    sub.add_parser("doctor").set_defaults(fn=cmd_doctor)
    ad = sub.add_parser("add"); ad.add_argument("file"); ad.set_defaults(fn=cmd_add)
    e = sub.add_parser("enrich"); e.set_defaults(fn=cmd_enrich)
    d = sub.add_parser("draft");  d.add_argument("--offer", required=True); d.add_argument("--limit", type=int, default=25); d.set_defaults(fn=cmd_draft)
    b = sub.add_parser("brief"); b.add_argument("--offer", required=True)
    b.add_argument("--limit", type=int, default=25); b.add_argument("--out", default="briefs.json")
    b.set_defaults(fn=cmd_brief)
    ld = sub.add_parser("load-drafts"); ld.add_argument("file"); ld.set_defaults(fn=cmd_load_drafts)
    r = sub.add_parser("review"); r.set_defaults(fn=cmd_review)
    s = sub.add_parser("send");   s.add_argument("--approve", action="store_true"); s.set_defaults(fn=cmd_send)
    u = sub.add_parser("unsub");  u.add_argument("email"); u.set_defaults(fn=cmd_unsub)
    ut = sub.add_parser("unsub-token"); ut.add_argument("token"); ut.set_defaults(fn=cmd_unsub_token)
    sv = sub.add_parser("serve-unsub"); sv.add_argument("--port", type=int, default=8723); sv.set_defaults(fn=cmd_serve)
    load_env()
    a = p.parse_args(); a.fn(a)


if __name__ == "__main__":
    main()
