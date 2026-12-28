"""Append-only liveness observations shared by sites referencing the same URL."""

import sqlite3
from time import time

RETRY = 2 * 3600
RECHECK = 24 * 3600


class LinkHistory:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS observations (
                id INTEGER PRIMARY KEY,
                url TEXT NOT NULL,
                feature TEXT NOT NULL,
                checked REAL NOT NULL,
                live INTEGER,
                decision TEXT NOT NULL,
                due REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS by_resource ON observations(url, feature, id);
        """)

    def close(self):
        self.db.close()

    def latest(self, url, feature):
        row = self.db.execute(
            "SELECT live, decision, due FROM observations "
            "WHERE url=? AND feature=? ORDER BY id DESC LIMIT 1", (url, feature)
        ).fetchone()
        if row:
            live, decision, due = row
            return dict(live=None if live is None else bool(live), decision=decision, due=due)

    def record(self, url, feature, live):
        now = time()
        previous = self.latest(url, feature)
        decision = "covered" if live else "retry"
        if (live is False and previous and previous["live"] is False
                and now >= previous["due"]):
            decision = "review_stale"
        due = now + (RETRY if decision == "retry" else RECHECK)
        with self.db:
            self.db.execute(
                "INSERT INTO observations(url,feature,checked,live,decision,due) VALUES(?,?,?,?,?,?)",
                (url, feature, now, live, decision, due),
            )
        return dict(live=live, decision=decision, due=due)
