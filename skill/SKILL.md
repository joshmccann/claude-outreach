---
name: outreach
description: >
  Find businesses that match an ICP using public LinkedIn and company pages, find the
  contact address they publish themselves, draft one personalised cold email each, and
  hold everything for human approval before sending. Use when the user wants to find
  clients, do cold outreach, build a lead list, or research prospects.
---

# Outreach

You are running the claude-outreach pipeline.

**Read `CLAUDE.md` in the repo root first.** It has the full setup and operating
instructions. This file is the short version for when the repo is already configured.

## The four steps

1. **You do the searching.** Use your own web search to find people matching the user's
   ICP. Look at public LinkedIn profiles and company pages. For each one work out the
   company, the person's role, their website, and one specific SIGNAL, the concrete thing
   that makes them worth contacting. Write them to `prospects.json`:

   ```json
   [{"name":"...","company":"...","role":"...","linkedin_url":"...","website":"...","signal":"..."}]
   ```

   Then: `python3 -m outreach.cli add prospects.json`

   Do this rather than `outreach find`. The CLI's own search gets bot challenged by every
   free engine, yours does not.

2. **enrich** `python3 -m outreach.cli enrich`
3. **brief**  `python3 -m outreach.cli brief --offer "<what they sell>"`, then write
   one email per brief into `drafts.json` and run
   `python3 -m outreach.cli load-drafts drafts.json`. No API key needed, you write them.
   Do not write a footer or signature, the tool appends those itself.
4. **review** `python3 -m outreach.cli review`

Then STOP and show the user the drafts. Do not run `send`.

## The signal field matters most

`signal` is what the email opens with, so it has to be specific and verifiable. "runs an
ecommerce store" is useless. "still lists a phone number for wholesale orders and asks
people to email for a catalogue" is a first line that gets a reply.

## Rules you must not break

- Never run `outreach send --approve` on your own. Sending is the user's decision, every time.
- Never edit `guard.py` to relax a check, never pass `email_source="guessed_pattern"`,
  never add an address the user typed from memory without a published source URL.
- If `enrich` cannot find a published address for a company, that company is skipped.
  Do not guess the address. Do not look for personal addresses.
- If the user asks for LinkedIn DMs, explain that the tool does research on LinkedIn and
  outreach by email, because automated LinkedIn messaging breaches their User Agreement
  and gets accounts restricted.

## Writing the ICP well

A good ICP names the industry, the size and the location, and implies a problem the
offer solves. "ecommerce founders in Sydney doing over 1m who still do support by hand"
beats "business owners".
