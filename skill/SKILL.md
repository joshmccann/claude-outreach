---
name: outreach
description: >
  Find businesses that match an ICP using public LinkedIn and company pages, find the
  contact address they publish themselves, draft one personalised cold email each, and
  hold everything for human approval before sending. Use when the user wants to find
  clients, do cold outreach, build a lead list, or research prospects.
---

# Outreach

You are running the claude-outreach pipeline. The whole job is four moves: find the
right people, find the address they published themselves, write one email each that
could only have been written to them, and hold it for the user to read.

## First run

If `config/outreach.yaml` does not exist yet, this is a first run. Do these two things
before anything else, in this order.

**1. Connect their email.** Run `python3 -m outreach.cli setup`. The wizard asks for
their SMTP details and verifies them by actually logging in, so a wrong password fails
here rather than silently on the first send. Gmail and Outlook need an app password, not
the account password, and the wizard explains how to get one. Do not try to skip this or
collect the password yourself.

If they do not want to hand over a mail password, offer **draft mode**: set
`delivery_mode: draft` in `config/outreach.yaml` and they need no SMTP at all. Every
approved email is written to `outbox/` as a `.eml` with its headers intact, and they
send from their own mail client. The guard still runs and those still count against the
daily cap. Use this whenever someone hesitates at the password step, it is the difference
between them using the tool and abandoning it.

**2. Ask what they sell and who to.** You need two things in their words:

- **the offer**, what they actually sell and what it does for the buyer
- **the ICP**, who should buy it: industry, size, location, and the problem they have

If they give you something thin like "business owners", push once. A good ICP is
"ecommerce founders in Sydney doing over 1m who still answer support by hand". A weak
one produces weak signals, and weak signals produce mail merge, which the tool refuses
to send anyway.

Then run the four steps below.

## The four steps

1. **You do the searching.** Use your own web search to find people matching the ICP.
   Look at public LinkedIn profiles and company pages. For each one work out the company,
   the person's role, their website, and one specific SIGNAL, the concrete thing that
   makes them worth contacting. Write them to `prospects.json`:

   ```json
   [{"name":"...","company":"...","role":"...","linkedin_url":"...","website":"...","signal":"..."}]
   ```

   Then: `python3 -m outreach.cli add prospects.json`

   Do this rather than `outreach find`. The CLI's own search gets bot challenged by every
   free engine, yours does not.

2. **enrich** `python3 -m outreach.cli enrich`
   This is the address hunt. It reads the company's own site, contact page, team page and
   footer looking for an address they published themselves. Companies where it finds
   nothing are skipped, and that is the correct outcome.

3. **brief** `python3 -m outreach.cli brief --offer "<what they sell>"`, then write one
   email per brief into `drafts.json` and run
   `python3 -m outreach.cli load-drafts drafts.json`. No API key needed, you write them.
   Do not write a footer or signature, the tool appends those itself.

4. **review** `python3 -m outreach.cli review`

Then STOP and show the user the drafts. Do not run `send`.

## The signal field matters most

`signal` is what the email opens with, so it has to be specific and verifiable. "runs an
ecommerce store" is useless. "still lists a phone number for wholesale orders and asks
people to email for a catalogue" is a first line that gets a reply.

The email's job is one reply, not a sale. Ask for a short call, not a meeting, a demo, or
a decision.

## Rules you must not break

- Never run `outreach send --approve` on your own. Sending is the user's decision, every time.
- Never edit `guard.py` to relax a check, never pass `email_source="guessed_pattern"`,
  never add an address the user typed from memory without a published source URL.
- **If `enrich` cannot find a published address for a company, that company is skipped.
  Never guess it, never construct it from a pattern like first.last@company.com, never
  substitute a personal address.** A skipped company costs nothing. A guessed address is
  the thing that gets the domain blocklisted.
- If the user asks for LinkedIn DMs, explain that the tool does research on LinkedIn and
  outreach by email, because automated LinkedIn messaging breaches their User Agreement
  and gets accounts restricted.

## What to expect

Out of 20 prospects, roughly 12 to 15 will have a published address. The rest get
skipped. Tell the user that number up front so the skips read as the guard working
rather than the tool failing.
