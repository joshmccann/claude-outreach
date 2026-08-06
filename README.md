# claude-outreach

Find the right businesses on LinkedIn. Reach them by email. One CLI, no paid API keys.

Claude reads public LinkedIn profiles and company pages to find people who actually
match your ICP, finds the contact address the business already publishes on its own
site, writes one genuinely personalised email per person, and shows you every draft
before anything sends.

Built for people running an automation agency, a marketing service, or anything else
where the client is a business rather than a consumer.

**Setting this up with Claude?** Point it at `CLAUDE.md` in this folder. That file is
the complete setup and operating guide for an agent, including the things it must ask
you for and the things it must never do on its own.

## Why email and not LinkedIn DMs

LinkedIn's User Agreement prohibits automated messaging, and their detection is good.
Automating DMs is the fastest way to lose the account you built the pipeline on. So
LinkedIn is used the way it is meant to be used, for research, and the outreach happens
on a channel where business to business contact is normal and legal.

## The line this tool will not cross

Australia's Spam Act 2003 allows a commercial email without express consent only when
the address was **conspicuously published** for business contact, the message is
**relevant to that person's role**, the sender is **identified**, and there is a working
**opt out**. Every one of those four is enforced in code, not in documentation. Most
countries have an equivalent, so the same four travel.

Which means:

- Addresses are only taken from pages the business publishes: contact, team, about, footer
- Guessing `first.last@company.com` is rejected, a guessed address was never published
- Every lead stores the URL its address came from, that is your evidence
- Every email carries your name, your business, a postal address and a way to opt out
- Opt outs are permanent and checked again at send time
- 40 sends a day, one person per company per day

If a lead cannot prove where its address was published, `guard.py` refuses to send it.
That is deliberate and it is not configurable.

## Install

```bash
git clone <this repo> && cd claude-outreach
pip install -r requirements.txt
cp config/outreach.example.yaml config/outreach.yaml   # then fill it in
export SMTP_USER=you@yourdomain.com SMTP_PASS=your-app-password
```

That is everything. **No API key, no server, no domain setup.** Two env vars for
your mail provider and you are running.

## Use

Ask Claude to find the people, because Claude has web search and is not a bot getting
challenged:

> Find me 20 ecommerce founders in Sydney doing over a million a year who still handle
> customer support by hand. Save them to prospects.json with name, company, role,
> linkedin_url, website and signal for each.

Then:

```bash
python3 -m outreach.cli add    prospects.json
python3 -m outreach.cli enrich                       # find their published addresses
python3 -m outreach.cli brief  --offer "AI automations that buy back 20+ hours a week"
```

`brief` writes `briefs.json` and tells you what to ask Claude next. Claude writes
the emails to `drafts.json`, then:

```bash
python3 -m outreach.cli load-drafts drafts.json
python3 -m outreach.cli review                       # read every single one
python3 -m outreach.cli send   --approve
```

**No API key needed for any of that.** You are already sitting in Claude, so there
is no reason to pay a second time for the same model to write the same email. The
model never writes the footer either. `load-drafts` appends the sender
identification and the unsubscribe link itself and re-runs the guard, so a draft
written by anything at all still cannot go out non compliant.

`send` without `--approve` exits and does nothing. That is on purpose.

## Opting people out

By default the footer says "reply with 'no thanks'". When someone does:

```bash
python3 -m outreach.cli unsub them@company.com
```

They are on the suppression list permanently and the guard refuses them at both
draft and send from then on. Nothing to host.

If you would rather have a real unsubscribe link, set `unsubscribe_mode: hosted`
in the config and run `serve-unsub` behind a domain you control. Worth it only if
you are running the n8n schedule where nobody is reading the inbox.

## Check the guard still works

```bash
python3 -m pytest tests/ -q      # 46 tests
python3 tests/test_guard.py      # readable: 11 leads in, 10 refused
```

The suite covers the compliance guard, the address extractor, the draft footer, the
no key draft path and the opt out loop. If `test_guard.py` ever stops refusing 10 of
11, stop sending and find out why.

## What to expect on a real run

Out of 20 prospects, roughly 12 to 15 will have an address published somewhere you
are allowed to take it from. The rest get skipped. That is correct behaviour, not a
bug. A live run against five Sydney trade and ecommerce businesses found three, and
correctly refused a `sample@gmail.com` that was sitting in a contact form placeholder.

## Running it on a schedule with n8n

`n8n/outreach-workflow.json` imports straight into n8n. It runs find, enrich and draft
every weekday at 9am, then **emails you every draft and waits**. Nothing sends until you
reply APPROVE. It also exposes the unsubscribe webhook so opt outs suppress instantly.

The human approval step is the whole point. Take it out and you have built a spam cannon.

**This is the only path that needs `ANTHROPIC_API_KEY`.** At 9am with nobody at the
keyboard there is no Claude session to write the copy, so `draft` calls the API
directly instead. Sitting at your desk, use `brief` and `load-drafts` and skip the
key entirely.

## How the read layer works

Each capability is a list of backends tried in order, so changing how you read the web
means reordering a list, not rewriting callers.

```
read:   direct fetch  ->  r.jina.ai
search: Claude's own web search   (primary, no key)
        Brave API                 (headless/n8n, free tier, needs BRAVE_API_KEY)
        DuckDuckGo html           (last resort, usually bot challenged)
```

**Reading pages needs no key and works reliably.** That is where most of the value is,
and it is how every email in this system gets found.

**Search is the honest caveat.** Every keyless search engine now serves a bot challenge
to automated queries. I tested DuckDuckGo, Mojeek, Startpage and SearXNG, and all four
blocked it. So search happens one of two ways:

- **Normal use:** Claude does the searching, because Claude already has web search. It
  writes the prospects to JSON and you run `outreach add prospects.json`. No key, nothing
  to block.
- **Headless use (n8n at 9am with nobody watching):** set `BRAVE_API_KEY`. Brave's free
  tier is 2,000 queries a month, which is far more than 40 sends a day needs.

Requests are throttled to one every 1.5 seconds either way.

## What it does not do

No LinkedIn login. No connection requests. No LinkedIn DMs. No posting anywhere.
No private fields. No data broker lists. No address guessing.
