# claude-outreach

You are setting up or running this repo for the user. Read this file first, then do
what the user asked. This file is everything you need, do not go looking for context
elsewhere.

## What this is

Find businesses matching an ideal client profile. Take only the contact address those
businesses already publish on their own website. Write one genuinely personalised email
each. Show the user every draft. Send nothing without explicit approval.

You do the searching and the writing. The CLI does the compliance, the storage and the
sending. That split is deliberate: the CLI has no search that survives a bot challenge
and no need for an API key, because you are already here.

## Setting it up

Assume the user has never used a terminal. Do not paste config snippets at them
and do not ask them to edit YAML. There is a wizard, tell them to run it:

    pip install -r requirements.txt
    python3 -m outreach.cli setup

It asks six questions, explains each one, and then actually logs in to their mail
server so they find out about a wrong password now rather than at send time. It
writes `config/outreach.yaml` and `.env`, both gitignored.

**The one thing that trips everyone up is the email password.** Gmail and Outlook
reject a normal account password over SMTP. They need an app password. The wizard
prints the exact link and steps for their provider, so point them at what it says
rather than improvising instructions.

Then confirm:

    python3 -m outreach.cli doctor

That re-checks the config, the mail login and the postal address, and prints ok
or FAIL per line. If anything says FAIL, fix that before doing anything else.

**No Anthropic API key is needed.** You write the emails.

If the user would rather not run the wizard, `config/outreach.example.yaml` is the
template. In that case **ASK THEM** for their name, business name, a real postal
address (it goes in every email, a PO box is fine, never invent one), their reply
address and their SMTP host and port. Leave `unsubscribe_mode: reply` alone unless
they ask, it means the footer asks people to reply to opt out so there is nothing
to host.

## Running it

**Step 1, you find the people.** Use your web search. Public LinkedIn profiles and
company pages. For each prospect work out the company, the role, the website, and one
specific SIGNAL, meaning the concrete verifiable thing that makes them worth
contacting. Write `prospects.json`:

```json
[{"name":"...","company":"...","role":"...","linkedin_url":"...","website":"...","signal":"..."}]
```

Then `python3 -m outreach.cli add prospects.json`

Do this rather than `outreach find`. The CLI's own search gets bot challenged by every
free engine. Yours does not.

**Step 2, find their addresses.** `python3 -m outreach.cli enrich`

This reads their contact, about, team and footer pages. Expect 60 to 75 percent to
have a usable address. The rest are skipped, which is correct, not a bug.

**Step 3, get the briefs.** `python3 -m outreach.cli brief --offer "<what they sell>"`

Writes `briefs.json`.

**Step 4, write the emails.** Read `briefs.json`. The rules you must follow are in the
`rules` field of that file. Write one email per brief to `drafts.json`:

```json
[{"email":"...","subject":"...","body":"..."}]
```

Do NOT write a footer, a signature, or an unsubscribe line. The tool appends those
itself so they cannot be forgotten or reworded.

**Step 5, load them.** `python3 -m outreach.cli load-drafts drafts.json`

**Step 6, show the user.** `python3 -m outreach.cli review`

Then STOP. Print the drafts and let the user read them.

## Rules you must not break

- **Never run `send --approve` on your own.** Sending is the user's decision every
  single time, no matter how clearly they asked you to handle the outreach. "Do the
  outreach" means draft it and show them.
- **Never edit `guard.py` to relax a check.** Never pass `email_source="guessed_pattern"`.
  Never add an address the user recalled from memory with no published source URL.
- **If `enrich` finds no published address, that company is skipped.** Do not guess
  `first.last@company.com`. Do not go looking for someone's personal address.
- **Never take an address from a data broker.** RocketReach, ZoomInfo, Apollo, Hunter
  and the rest sell scraped data. An address from them was never published by the
  business, so it carries no consent basis. `enrich` already filters them, do not work
  around it.
- **If the user asks for LinkedIn DMs**, explain that this does research on LinkedIn
  and outreach by email, because automated LinkedIn messaging breaches their User
  Agreement and gets accounts restricted.

## Why the guard exists

Australia's Spam Act 2003 permits a commercial email without express consent only where
the address was **conspicuously published** for business contact, the message is
**relevant to that person's role**, the sender is **identified**, and there is a
**working unsubscribe**. All four are enforced in `guard.py` rather than in
documentation, and every lead stores the URL its address came from as evidence.

Other countries differ. CAN-SPAM in the US is more permissive, GDPR in the EU is
stricter and generally needs a legitimate interest assessment. The guard is built to
the strictest of the three, so it travels.

## Writing a good signal

The signal becomes the first line of the email, so it has to be specific and
verifiable. "runs an ecommerce store" is useless. "still lists a phone number for
wholesale orders and asks people to email for a catalogue" is a first line that gets
a reply.

Same test for the email body: if the draft would still make sense with the company
name swapped out, it is not personalised and it should not go.

## Where things are

    outreach/guard.py         the compliance gate, nothing sends without passing it
    outreach/enrich.py        address discovery, published sources only
    outreach/compose.py       the drafting prompt and rules, and the API path for n8n
    outreach/unsubscribe.py   the opt-out endpoint
    outreach/store.py         SQLite: leads, sends, suppression
    outreach/cli.py           every command
    n8n/                      the headless scheduled version, needs an API key
    outreach/setup.py         the setup wizard and the SMTP login test
    tests/                    57 tests, run them after any change
