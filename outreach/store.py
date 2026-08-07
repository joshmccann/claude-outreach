"""SQLite state. Who we found, what we sent, who opted out."""
from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
  email TEXT PRIMARY KEY, name TEXT, company TEXT, role TEXT, domain TEXT,
  email_source TEXT, email_source_url TEXT, relevance TEXT,
  linkedin_url TEXT, website TEXT, research TEXT, found_on TEXT
);
CREATE TABLE IF NOT EXISTS sends (
  id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT, subject TEXT, body TEXT,
  sent_on TEXT, status TEXT, consent_json TEXT
);
CREATE TABLE IF NOT EXISTS suppression (
  email TEXT PRIMARY KEY, reason TEXT, added_on TEXT
);
"""


class Store:
    def __init__(self, path="outreach.db"):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def upsert_lead(self, **kw):
        cols = ",".join(kw); qs = ",".join("?" * len(kw))
        self.db.execute(f"INSERT OR REPLACE INTO leads ({cols}) VALUES ({qs})", tuple(kw.values()))
        self.db.commit()

    def suppress(self, email, reason="opted out"):
        self.db.execute("INSERT OR REPLACE INTO suppression VALUES (?,?,?)",
                        (email.lower(), reason, date.today().isoformat()))
        self.db.commit()

    def suppression(self) -> set[str]:
        return {r[0] for r in self.db.execute("SELECT email FROM suppression")}

    def sent_today(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM sends WHERE sent_on=? AND status IN ('sent','exported')",
                               (date.today().isoformat(),)).fetchone()[0]

    def domains_today(self) -> dict:
        rows = self.db.execute(
            "SELECT l.domain, COUNT(*) FROM sends s JOIN leads l ON l.email=s.email "
            "WHERE s.sent_on=? AND s.status IN ('sent','exported') GROUP BY l.domain",
            (date.today().isoformat(),))
        return {r[0]: r[1] for r in rows}

    def already_contacted(self, email) -> bool:
        return self.db.execute("SELECT 1 FROM sends WHERE email=? AND status='sent'",
                               (email.lower(),)).fetchone() is not None

    def record(self, email, subject, body, status, consent=None):
        self.db.execute("INSERT INTO sends (email,subject,body,sent_on,status,consent_json) "
                        "VALUES (?,?,?,?,?,?)",
                        (email.lower(), subject, body, date.today().isoformat(), status,
                         json.dumps(consent or {})))
        self.db.commit()

    def queued(self, limit=50):
        """Leads ready to draft. Excludes 'pending::' rows, which are prospects we
        found but never located a published address for, so there is nothing to send to."""
        return self.db.execute(
            "SELECT * FROM leads WHERE email NOT LIKE 'pending::%' "
            "AND email NOT IN (SELECT email FROM sends) "
            "AND email NOT IN (SELECT email FROM suppression) LIMIT ?", (limit,)).fetchall()

    def unenriched(self) -> int:
        return self.db.execute(
            "SELECT COUNT(*) FROM leads WHERE email LIKE 'pending::%'").fetchone()[0]
