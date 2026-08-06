"""The unsubscribe endpoint. Without this the whole system is illegal to run.

Every email carries a List-Unsubscribe header and a footer link pointing at
/u/<token>. Something has to actually answer that URL and write to the
suppression list, or the opt out is decoration and the consent basis collapses.

The token is an HMAC of the address, so it cannot be reversed. Instead we hash
every address we have ever contacted and look for the one that matches. That
means a token only works for someone we actually emailed, and the URL never
exposes anybody's address.

Handles both:
  GET  /u/<token>   a person clicking the link in the footer
  POST /u/<token>   RFC 8058 one click, which Gmail and Yahoo now require

  python3 -m outreach.unsubscribe --port 8723
"""
from __future__ import annotations

import argparse
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

from .guard import unsubscribe_token
from .store import Store

PAGE = """<!doctype html><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>
 body{{font:16px/1.6 -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;
   background:#12100E;color:#FFF3E6;display:grid;place-items:center;
   min-height:100vh;margin:0;padding:24px}}
 .c{{max-width:30rem;text-align:center}}
 h1{{font-size:1.5rem;margin:0 0 .5rem}}
 p{{color:#C9C0B4;margin:0}}
</style>
<div class=c><h1>{title}</h1><p>{msg}</p></div>
"""

OK_TITLE = "You are unsubscribed"
OK_MSG = ("Your address has been removed and you will not be contacted again. "
          "No reply needed.")
BAD_TITLE = "Link not recognised"
BAD_MSG = ("This unsubscribe link is not valid. If you are still getting email "
           "you did not ask for, reply to it and it will be stopped by hand.")


def resolve(token: str, secret: str, store: Store) -> str | None:
    """Find which contacted address this token belongs to, or None."""
    token = (token or "").strip().lower()
    if len(token) != 32 or not all(c in "0123456789abcdef" for c in token):
        return None
    rows = store.db.execute("SELECT DISTINCT email FROM sends")
    for (email,) in rows:
        if unsubscribe_token(email, secret) == token:
            return email
    return None


def unsubscribe(token: str, secret: str, store: Store) -> str | None:
    """Suppress the address behind this token. Returns the address, or None."""
    email = resolve(token, secret, store)
    if email:
        store.suppress(email, reason="clicked unsubscribe")
    return email


class Handler(BaseHTTPRequestHandler):
    secret = ""
    db_path = "outreach.db"

    def _token(self) -> str:
        path = self.path.split("?", 1)[0].rstrip("/")
        return path.rsplit("/", 1)[-1] if path.startswith("/u/") else ""

    def _respond(self, ok: bool):
        body = PAGE.format(title=OK_TITLE if ok else BAD_TITLE,
                           msg=OK_MSG if ok else BAD_MSG).encode()
        self.send_response(200 if ok else 404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _handle(self):
        store = Store(self.db_path)
        email = unsubscribe(self._token(), self.secret, store)
        if email:
            print(f"  unsubscribed {email}")
        self._respond(bool(email))

    do_GET = _handle

    def do_POST(self):
        # RFC 8058 one click. The mail client posts here with no user interaction.
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        self._handle()

    def log_message(self, *a):
        pass


def main():
    p = argparse.ArgumentParser(prog="outreach.unsubscribe")
    p.add_argument("--port", type=int, default=8723)
    p.add_argument("--db", default="outreach.db")
    a = p.parse_args()
    Handler.secret = os.environ["OUTREACH_UNSUB_SECRET"]
    Handler.db_path = a.db
    print(f"unsubscribe endpoint on :{a.port}, pointing at {a.db}")
    print("put this behind your domain so /u/<token> reaches it")
    HTTPServer(("0.0.0.0", a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
