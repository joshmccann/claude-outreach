"""What the address extractor is allowed to believe.

A contact page is a mess: form placeholders, the web designer's address, a stock
photo filename that happens to look like an email. Every one of these caught here
is a bad send that never happens.

  python3 -m pytest tests/test_enrich.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from outreach.enrich import _belongs_to, _clean  # noqa: E402

HOST = "plumbco.example"


def clean(*addresses, host=HOST, strict=True):
    return _clean(set(addresses), host, strict=strict)


def test_keeps_a_real_address_on_the_companys_own_domain():
    assert clean("info@plumbco.example") == ["info@plumbco.example"]


def test_drops_contact_form_placeholders():
    # this exact case came off a live plumbing site and would have been emailed
    assert clean("sample@gmail.com", "info@plumbco.example") == \
        ["info@plumbco.example"]
    for junk in ("sample@plumbco.example", "example@plumbco.example",
                 "yourname@plumbco.example", "test@plumbco.example",
                 "firstname@plumbco.example", "johndoe@plumbco.example"):
        assert clean(junk) == [], junk


def test_drops_free_mail_addresses_found_on_a_company_site():
    for junk in ("plumbco@gmail.com", "sam@bigpond.com", "sam@outlook.com",
                 "sam@icloud.com", "sam@optusnet.com.au"):
        assert clean(junk) == [], junk


def test_drops_the_web_designers_address():
    assert clean("hello@somedesignstudio.example") == []


def test_drops_image_filenames_that_look_like_addresses():
    assert clean("logo@2x.png", "icon@2x.jpg") == []


def test_non_strict_still_refuses_placeholders_and_freemail():
    # non strict is used when reading a third party page, it relaxes the DOMAIN rule
    # only. Placeholders and free mail stay banned.
    assert clean("sample@gmail.com", host="somedirectory.example", strict=False) == []
    out = clean("info@plumbco.example", host="somedirectory.example", strict=False)
    assert out == ["info@plumbco.example"]


def test_belongs_to_matches_the_company_not_a_lookalike():
    assert _belongs_to("info@plumbco.example", "Plumb Co")
    assert _belongs_to("info@plumbco.com", "Plumb Co Pty Ltd")
    assert not _belongs_to("info@totallyunrelated.example", "Plumb Co")
    assert not _belongs_to("info@rocketreach.co", "Plumb Co")


def test_belongs_to_is_false_for_an_empty_company():
    assert not _belongs_to("info@anything.com", "")
