# Quickstart, 15 minutes from zero to first drafts

You need: a computer, Claude Code, and an email address on your own domain.
You do NOT need: any paid API, a scraper subscription, or a LinkedIn premium account.

## 1. Get the code

```bash
git clone <repo-url> outreach && cd outreach
pip install -r requirements.txt
```

## 2. Fill in who you are

```bash
cp config/outreach.example.yaml config/outreach.yaml
```

Open it and set four things:

- `sender.name` your name
- `sender.entity` your business name
- `sender.postal` a REAL postal address. This is legally required in the footer. A PO box is fine.
- `unsubscribe_base_url` a domain you control

## 3. Set your keys

```bash
export OUTREACH_UNSUB_SECRET=$(openssl rand -hex 32)
export SMTP_USER=you@yourdomain.com
export SMTP_PASS=your-app-password
```

No Anthropic API key. You are already in Claude, so Claude writes the emails.
A key is only needed for headless scheduled runs, see the n8n section of the README.

Put those in your `~/.zshrc` so you do not retype them.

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

## 6. Start the unsubscribe endpoint. Do not skip this one.

Every email you send carries an unsubscribe link. Something has to answer it or
the opt out is fake, and a fake opt out is the thing that actually gets you fined.

```bash
python3 -m outreach.cli serve-unsub --port 8723
```

Leave it running, and point `unsubscribe_base_url` from your config at it so that
`https://yourdomain.com/u/<token>` reaches this process. Any reverse proxy does
this. Check it works by opening one of the links from `outreach review` in a
browser before you send anything.

It handles a person clicking the link, and it handles the silent one click opt out
that Gmail and Yahoo now require from bulk senders.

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
