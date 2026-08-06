"""Interactive setup. Asks the questions, writes the config, tests the connection.

Written for someone who has never seen a terminal before. Every question explains
why it is being asked, every answer is checked before it is written, and the mail
password is verified by actually logging in rather than being taken on faith.
"""
from __future__ import annotations

import getpass
import os
import re
import smtplib
import sys
from pathlib import Path

CONFIG = Path("config/outreach.yaml")
ENVFILE = Path(".env")

# host, port, and what to tell them about passwords
PROVIDERS = {
    "1": ("Gmail or Google Workspace", "smtp.gmail.com", 587, "gmail"),
    "2": ("Outlook, Hotmail or Microsoft 365", "smtp-mail.outlook.com", 587, "outlook"),
    "3": ("Zoho Mail", "smtp.zoho.com", 587, "plain"),
    "4": ("Fastmail", "smtp.fastmail.com", 465, "plain"),
    "5": ("Something else, I will type the details", None, None, "plain"),
}

APP_PASSWORD_HELP = {
    "gmail": """
  Gmail will NOT accept your normal password here. You need an "app password",
  which is a separate 16 character password just for this tool.

    1. Go to  https://myaccount.google.com/apppasswords
    2. If it says the option is not available, turn on 2 Step Verification first
       at  https://myaccount.google.com/signinoptions/two-step-verification
    3. Give it any name, like "outreach"
    4. Copy the 16 characters it shows you

  You can delete that password any time and this tool stops working, nothing else.""",
    "outlook": """
  Microsoft will usually NOT accept your normal password here. You need an
  "app password".

    1. Go to  https://account.microsoft.com/security
    2. Advanced security options, then App passwords
    3. Create one and copy it

  If your account is a work or school Microsoft 365 account, your IT admin may
  have SMTP turned off entirely. If the test below fails with an authentication
  error, that is why, and you will need to ask them.""",
    "plain": """
  Use the password for this mailbox. Some providers want an app specific password
  instead, so if the test below fails, check your provider's help for "SMTP".""",
}


def say(*lines):
    for l in lines:
        print(l)


def ask(question: str, *, default: str = "", secret: bool = False,
        validate=None, hint: str = "") -> str:
    """Ask until we get something usable. Never returns an empty required answer."""
    if hint:
        say("", hint)
    suffix = f" [{default}]" if default else ""
    while True:
        try:
            raw = (getpass.getpass(f"{question}{suffix}: ") if secret
                   else input(f"{question}{suffix}: ")).strip()
        except (EOFError, KeyboardInterrupt):
            sys.exit("\n\nSetup cancelled. Nothing was written.")
        value = raw or default
        if not value:
            say("  That one is required.")
            continue
        if validate:
            problem = validate(value)
            if problem:
                say(f"  {problem}")
                continue
        return value


def _email(v: str) -> str | None:
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", v):
        return "That does not look like an email address."
    return None


def _port(v: str) -> str | None:
    return None if v.isdigit() and 0 < int(v) < 65536 else "Ports are numbers, like 587."


def test_smtp(host: str, port: int, user: str, password: str) -> str | None:
    """Actually log in. Returns None on success, or a plain English problem."""
    try:
        if port == 465:
            server = smtplib.SMTP_SSL(host, port, timeout=20)
        else:
            server = smtplib.SMTP(host, port, timeout=20)
            server.starttls()
        with server:
            server.login(user, password)
        return None
    except smtplib.SMTPAuthenticationError:
        return ("The mail server rejected that username and password.\n"
                "  This is almost always the app password thing above. Your normal\n"
                "  password usually will not work.")
    except smtplib.SMTPConnectError:
        return f"Could not connect to {host} on port {port}. Check the address and port."
    except smtplib.SMTPException as e:
        return f"The mail server said: {e}"
    except OSError as e:
        return (f"Could not reach {host} on port {port} ({e}).\n"
                "  Check your internet, and whether a firewall is blocking the port.")


def run():
    say("",
        "=" * 68,
        "  claude-outreach setup",
        "=" * 68,
        "",
        "  Six questions, then it tests your email login so you find out now",
        "  rather than when you try to send something.",
        "")

    if CONFIG.exists():
        again = input(f"{CONFIG} already exists. Overwrite it? [y/N]: ").strip().lower()
        if again != "y":
            sys.exit("Left it alone. Nothing changed.")

    # ── who they are ────────────────────────────────────────────────────────
    name = ask("Your name", hint="This goes at the bottom of every email you send.")
    entity = ask("Your business name", default=name,
                 hint="The name you trade under. If you do not have one, your own name is fine.")
    postal = ask("Postal address", hint=(
        "This goes in the footer of every email. It is what makes a business email\n"
        "  legitimate rather than anonymous, and most countries expect it.\n"
        "  A PO box is fine. Do not use your home address if that bothers you,\n"
        "  get a PO box or use your registered business address."))

    # ── their mailbox ───────────────────────────────────────────────────────
    say("", "-" * 68, "  Now your email.", "-" * 68,
        "", "  Who provides the mailbox you want to send from?", "")
    for k, (label, _, _, _) in PROVIDERS.items():
        say(f"    {k}. {label}")
    choice = ask("Pick a number", default="1",
                 validate=lambda v: None if v in PROVIDERS else "Pick 1 to 5.")
    label, host, port, pwkind = PROVIDERS[choice]
    if host is None:
        host = ask("SMTP server address",
                   hint="Search your provider's help for 'SMTP settings'.")
        port = int(ask("SMTP port", default="587", validate=_port))
    say("", f"  Using {host} on port {port}.")

    user = ask("Your email address", validate=_email,
               hint="The address emails will come FROM.")
    reply_to = ask("Where should replies go", default=user, validate=_email)

    say(APP_PASSWORD_HELP[pwkind])
    while True:
        password = ask("Paste the password", secret=True)
        say("", "  Testing the login...")
        problem = test_smtp(host, int(port), user, password)
        if not problem:
            say("  Logged in. Your email works.", "")
            break
        say("", f"  {problem}", "")
        if input("  Try a different password? [Y/n]: ").strip().lower() == "n":
            say("", "  Saving anyway. Run `python3 -m outreach.cli doctor` once you",
                "  have sorted the password out.", "")
            break

    # ── write it ────────────────────────────────────────────────────────────
    CONFIG.parent.mkdir(exist_ok=True)
    CONFIG.write_text(f"""# Written by `outreach setup`. Safe to edit by hand.
# This file is gitignored, your details never leave your machine.
sender:
  name: {name}
  entity: {entity}
  postal: "{postal}"
  reply_to: {reply_to}

# "reply" means the footer asks people to reply to opt out. Nothing to host.
unsubscribe_mode: reply

limits:
  max_per_day: 40         # a human sending pace, not a blast
  max_per_domain: 1       # never two people at the same company on the same day

domain_blocklist:         # never email these
  - {user.split('@')[1]}
  - gmail.com
  - hotmail.com
  - outlook.com

smtp:
  host: {host}
  port: {port}
""")

    existing = ENVFILE.read_text() if ENVFILE.exists() else ""
    keep = [l for l in existing.splitlines()
            if l.strip() and not l.startswith(("SMTP_USER=", "SMTP_PASS="))]
    ENVFILE.write_text("\n".join(keep + [f"SMTP_USER={user}", f"SMTP_PASS={password}"]) + "\n")
    os.chmod(ENVFILE, 0o600)

    say("=" * 68,
        f"  Done. Settings in {CONFIG}, password in {ENVFILE}",
        "",
        "  Both are gitignored, so they never end up on GitHub. The password file",
        "  is readable only by you.",
        "=" * 68,
        "",
        "  Next: tell Claude what kind of business you want to reach.",
        "",
        '    "Find me 20 plumbers in Brisbane who still quote by hand."',
        "")
