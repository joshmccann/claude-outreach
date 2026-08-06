"""The opt out loop, end to end.

This is the piece that makes the whole system legal to run, so it gets tested
properly: a real token opts the person out, a forged token does nothing, and once
someone has opted out the guard refuses to send to them ever again.

  python3 -m pytest tests/test_unsubscribe.py -q
"""
from __future__ import annotations

import sys
import tempfile
import urllib.error
import urllib.request
from http.server import HTTPServer
from pathlib import Path
from threading import Thread

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from outreach.guard import (GuardConfig, Lead, Rejected, check,  # noqa: E402
                            unsubscribe_url)
from outreach.store import Store  # noqa: E402
from outreach.unsubscribe import Handler, resolve, unsubscribe  # noqa: E402

SECRET = "test-secret"
WHO = "sam@plumbco.example"


@pytest.fixture
def store():
    st = Store(tempfile.mktemp(suffix=".db"))
    st.record(WHO, "subject", "body", "sent")      # we emailed them
    return st


@pytest.fixture
def cfg():
    return GuardConfig(sender_name="Test Sender", sender_entity="Test Business",
                       sender_postal="PO Box 000", reply_to="you@yourdomain.com",
                       unsubscribe_secret=SECRET)


def token_for(email, cfg, base="https://yourdomain.com"):
    return unsubscribe_url(email, cfg, base).rsplit("/", 1)[-1]


def test_a_real_token_resolves_to_the_person_it_was_made_for(store, cfg):
    assert resolve(token_for(WHO, cfg), SECRET, store) == WHO


def test_a_forged_token_resolves_to_nobody(store):
    assert resolve("a" * 32, SECRET, store) is None
    assert resolve("", SECRET, store) is None
    assert resolve("not-hex-at-all-not-hex-at-all-xy", SECRET, store) is None


def test_a_token_from_a_different_secret_does_not_work(store, cfg):
    other = GuardConfig(sender_name="x", sender_entity="x", sender_postal="x",
                        reply_to="x@x.com", unsubscribe_secret="a-different-secret")
    assert resolve(token_for(WHO, other), SECRET, store) is None


def test_a_token_for_someone_we_never_emailed_does_not_work(store, cfg):
    assert resolve(token_for("stranger@nowhere.example", cfg), SECRET, store) is None


def test_unsubscribing_writes_to_the_suppression_list(store, cfg):
    assert WHO not in store.suppression()
    assert unsubscribe(token_for(WHO, cfg), SECRET, store) == WHO
    assert WHO in store.suppression()


def test_the_guard_then_refuses_to_send_to_them(store, cfg):
    unsubscribe(token_for(WHO, cfg), SECRET, store)
    cfg.suppression = store.suppression()
    lead = Lead(name="Sam", company="Plumb Co", role="Owner", email=WHO,
                email_source="company_website_contact_page",
                email_source_url="https://plumbco.example/contact",
                relevance_note="quotes take 3 days")
    with pytest.raises(Rejected, match="suppression list"):
        check(lead, cfg, 0, {})


def test_over_http_a_click_and_a_one_click_post_both_work(store, cfg):
    Handler.secret = SECRET
    Handler.db_path = store.db.execute("PRAGMA database_list").fetchone()[2]
    srv = HTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = unsubscribe_url(WHO, cfg, f"http://127.0.0.1:{port}")

        # a person clicking the link in the footer
        assert urllib.request.urlopen(url).getcode() == 200
        assert WHO in Store(Handler.db_path).suppression()

        # RFC 8058 one click, what Gmail and Yahoo send with no user interaction
        req = urllib.request.Request(url, data=b"List-Unsubscribe=One-Click",
                                     method="POST")
        assert urllib.request.urlopen(req).getcode() == 200

        # a forged token must not return a success page
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/u/{'a' * 32}")
        assert e.value.code == 404
    finally:
        srv.shutdown()
