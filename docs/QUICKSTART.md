# Quickstart, 10 minutes from zero to first drafts

You need: a computer, Claude Code, and an email address you can send from.
You do NOT need: an API key, a server, a domain, or any paid subscription.

## 1. Get the code

```bash
git clone <repo-url> claude-outreach && cd claude-outreach
pip install -r requirements.txt
```

## 2. Run setup

```bash
python3 -m outreach.cli setup
```

Six questions. It explains each one as it goes.

The only fiddly bit is the password. **Gmail and Outlook will not accept your
normal password here.** You need an app password, which is a separate one just
for this tool. Setup prints the exact link for your provider and waits while you
go and get it. If you paste the wrong one it tells you straight away instead of
silently failing later.

## 3. Check it

```bash
python3 -m outreach.cli doctor
```

Every line should say ok. If one says FAIL, it tells you what to do about it.

## 4. Let Claude find the people

Open Claude Code in the folder and say:

> Find me 20 ecommerce founders in Sydney doing over a million a year who still
> handle customer support by hand. Save them to prospects.json and add them.

Claude searches, writes the file, runs `outreach add`.

## 5. Find their addresses, write the emails

```bash
python3 -m outreach.cli enrich
python3 -m outreach.cli brief --offer "AI automations that buy back 20+ hours a week"
```

That writes `briefs.json`. Ask Claude:

> Read briefs.json. Write one email per brief following the rules in the file.
> Save them to drafts.json.

Then load them back. The footer and the unsubscribe link get added here, not by
Claude, so they cannot be forgotten:

```bash
python3 -m outreach.cli load-drafts drafts.json
python3 -m outreach.cli review
```

## 6. When someone asks to be left alone

The footer asks them to reply. When one does:

```bash
python3 -m outreach.cli unsub them@company.com
```

That is permanent. The guard refuses them at draft and again at send, forever.

## 7. Read every single one, then send

```bash
python3 -m outreach.cli send --approve
```

If you skip the reading, you have built a spam cannon and you will burn your
domain. The whole system is designed around you reading them.

## Check the guard is doing its job

```bash
python3 -m pytest tests/test_guard.py -q      # 14 tests
python3 tests/test_guard.py                   # readable version
```

Eleven leads go in, ten are refused. If that ever stops being true, stop sending.

## What good looks like

Out of 20 prospects, expect roughly 12 to 15 with a published address, and a handful
skipped because nothing legitimate was findable. That is correct behaviour, not a bug.
A 60 to 75 percent hit rate on published addresses is normal.
