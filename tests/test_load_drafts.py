"""The no key path: Claude writes the emails, the tool still owns the footer.

The risk in letting a model write the draft is that it forgets, reworders or
drops the legally required footer. So the model never writes it. `load-drafts`
appends it after the fact and re-runs the guard, which means a draft written by
anything at all still cannot go out non compliant.

  python3 -m pytest tests/test_load_drafts.py -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from outreach import cli  # noqa: E402
from outreach.guard import unsubscribe_token  # noqa: E402
from outreach.store import Store  # noqa: E402

CONFIG = """
sender:
  name: Test Sender
  entity: Test Business
  postal: "PO Box 000, Your City"
  reply_to: you@yourdomain.com
unsubscribe_base_url: https://yourdomain.com
limits:
  max_per_day: 40
  max_per_domain: 1
domain_blocklist: []
smtp:
  host: smtp.test.com
  port: 587
"""

GOOD = "info@plumbco.example"


@pytest.fixture
def project(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "outreach.yaml").write_text(CONFIG)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OUTREACH_UNSUB_SECRET", "test-secret")
    st = Store("outreach.db")
    st.upsert_lead(
        email=GOOD, name="Sam Rivers", company="Plumb Co", role="Owner",
        domain="plumbco.example", email_source="company_website_contact_page",
        email_source_url="https://plumbco.example/contact",
        relevance="Quotes take three days.", linkedin_url="",
        website="https://plumbco.example", research="notes", found_on="")
    return tmp_path


def load(drafts, file="drafts.json"):
    Path(file).write_text(json.dumps(drafts))
    cli.cmd_load_drafts(type("A", (), {"file": file})())
    return Store("outreach.db")


def sent_rows(st):
    return st.db.execute("SELECT * FROM sends WHERE status='draft'").fetchall()


def test_a_draft_gets_loaded_and_recorded(project):
    st = load([{"email": GOOD, "subject": "those 3 day quotes",
                "body": "Your contact page says quotes take three days. Worth fixing."}])
    rows = sent_rows(st)
    assert len(rows) == 1
    assert rows[0]["subject"] == "those 3 day quotes"


def test_the_tool_appends_the_footer_even_though_claude_did_not(project):
    st = load([{"email": GOOD, "subject": "hi",
                "body": "Your contact page says quotes take three days. Worth fixing."}])
    body = sent_rows(st)[0]["body"]
    assert "Test Sender" in body
    assert "Test Business" in body
    assert "PO Box 000, Your City" in body
    assert "Reply with 'no thanks'" in body, "reply based opt out is the default"


def test_hosted_mode_swaps_the_reply_line_for_a_real_link(project):
    Path("config/outreach.yaml").write_text(
        CONFIG + "\nunsubscribe_mode: hosted\n")
    st = load([{"email": GOOD, "subject": "hi",
                "body": "Your contact page says quotes take three days. Worth fixing."}])
    body = sent_rows(st)[0]["body"]
    token = unsubscribe_token(GOOD, "test-secret")
    assert f"https://yourdomain.com/u/{token}" in body


def test_the_consent_record_is_stored_with_the_draft(project):
    st = load([{"email": GOOD, "subject": "hi",
                "body": "Your contact page says quotes take three days. Worth fixing."}])
    consent = json.loads(sent_rows(st)[0]["consent_json"])
    assert consent["basis"] == "inferred_consent_conspicuously_published"
    assert consent["published_at"] == "https://plumbco.example/contact"


def test_an_empty_or_subjectless_draft_is_refused(project):
    st = load([{"email": GOOD, "subject": "hi", "body": "too short"}])
    assert sent_rows(st) == []
    st = load([{"email": GOOD, "subject": "",
                "body": "A body that is long enough to pass the length check here."}])
    assert sent_rows(st) == []


def test_a_draft_for_someone_not_in_the_queue_is_ignored(project):
    st = load([{"email": "stranger@nowhere.example", "subject": "hi",
                "body": "A body that is long enough to pass the length check here."}])
    assert sent_rows(st) == []


def test_a_suppressed_lead_is_refused_even_with_a_draft_written(project):
    Store("outreach.db").suppress(GOOD)
    st = load([{"email": GOOD, "subject": "hi",
                "body": "A body that is long enough to pass the length check here."}])
    assert sent_rows(st) == []


def test_briefs_never_include_anyone_the_guard_would_refuse(project, capsys):
    Store("outreach.db").suppress(GOOD)
    with pytest.raises(SystemExit):
        cli.cmd_brief(type("A", (), {"offer": "x", "limit": 25, "out": "briefs.json"})())
