"""The onboarding, which is the part a beginner actually touches.

If setup writes a broken config or leaks the password somewhere it should not be,
the user finds out at the worst possible moment. So: the config it writes has to
load, the password has to land in the gitignored file with tight permissions, and
a bad password has to produce an explanation rather than a stack trace.

  python3 -m pytest tests/test_setup.py -q
"""
from __future__ import annotations

import builtins
import getpass
import os
import stat
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from outreach import cli, setup  # noqa: E402

ANSWERS = ["Sam Rivers", "Rivers Automation", "PO Box 55, Brisbane QLD 4000",
           "1", "sam@riversautomation.example", ""]


@pytest.fixture
def wizard(tmp_path, monkeypatch):
    """Run setup in a temp dir with the network stubbed out."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config").mkdir()
    monkeypatch.setattr(setup, "test_smtp", lambda *a: None)   # pretend login works
    answers = iter(ANSWERS)
    monkeypatch.setattr(builtins, "input", lambda p="": next(answers))
    monkeypatch.setattr(getpass, "getpass", lambda p="": "app-password-here")
    setup.run()
    return tmp_path


def test_it_writes_a_config_that_actually_loads(wizard):
    c = yaml.safe_load((wizard / "config" / "outreach.yaml").read_text())
    assert c["sender"]["name"] == "Sam Rivers"
    assert c["sender"]["entity"] == "Rivers Automation"
    assert c["sender"]["postal"] == "PO Box 55, Brisbane QLD 4000"
    assert c["smtp"]["host"] == "smtp.gmail.com"
    assert c["smtp"]["port"] == 587


def test_replies_default_to_the_sending_address(wizard):
    c = yaml.safe_load((wizard / "config" / "outreach.yaml").read_text())
    assert c["sender"]["reply_to"] == "sam@riversautomation.example"


def test_it_never_emails_your_own_domain(wizard):
    c = yaml.safe_load((wizard / "config" / "outreach.yaml").read_text())
    assert "riversautomation.example" in c["domain_blocklist"]


def test_the_password_goes_in_env_and_never_in_the_config(wizard):
    config = (wizard / "config" / "outreach.yaml").read_text()
    assert "app-password-here" not in config, "password must never touch the config"
    env = (wizard / ".env").read_text()
    assert "SMTP_PASS=app-password-here" in env
    assert "SMTP_USER=sam@riversautomation.example" in env


def test_the_password_file_is_readable_only_by_you(wizard):
    mode = stat.S_IMODE(os.stat(wizard / ".env").st_mode)
    assert mode == 0o600, f"expected 0600, got {oct(mode)}"


def test_both_written_files_are_gitignored(wizard):
    ignored = Path(__file__).resolve().parent.parent / ".gitignore"
    rules = ignored.read_text()
    assert "config/outreach.yaml" in rules
    assert ".env" in rules


def test_setup_writes_reply_mode_so_nothing_needs_hosting(wizard):
    c = yaml.safe_load((wizard / "config" / "outreach.yaml").read_text())
    assert c["unsubscribe_mode"] == "reply"


def test_env_loading_does_not_override_a_real_environment_variable(wizard, monkeypatch):
    monkeypatch.setenv("SMTP_PASS", "set-in-the-shell")
    cli.load_env()
    assert os.environ["SMTP_PASS"] == "set-in-the-shell"


def test_env_loading_fills_in_what_the_shell_does_not_have(wizard, monkeypatch):
    monkeypatch.delenv("SMTP_PASS", raising=False)
    cli.load_env()
    assert os.environ["SMTP_PASS"] == "app-password-here"


def test_a_bad_password_is_explained_not_raised(monkeypatch):
    import smtplib

    class Boom:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self): pass
        def login(self, u, p): raise smtplib.SMTPAuthenticationError(535, b"nope")

    monkeypatch.setattr(smtplib, "SMTP", lambda *a, **k: Boom())
    problem = setup.test_smtp("smtp.gmail.com", 587, "a@b.example", "wrong")
    assert problem and "app password" in problem


def test_an_unreachable_server_is_explained_not_raised(monkeypatch):
    import smtplib

    def boom(*a, **k):
        raise OSError("nodename nor servname provided")

    monkeypatch.setattr(smtplib, "SMTP", boom)
    problem = setup.test_smtp("smtp.nope.example", 587, "a@b.example", "x")
    assert problem and "Could not reach" in problem
