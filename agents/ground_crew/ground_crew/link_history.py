"""Append-only liveness observations shared by sites referencing the same URL."""

import json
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
            CREATE TABLE IF NOT EXISTS live_evidence (
                url TEXT, feature TEXT, observation INTEGER UNIQUE, page TEXT, image BLOB,
                PRIMARY KEY(url, feature)
            );
            CREATE TABLE IF NOT EXISTS locations (
                observation INTEGER, target TEXT, result TEXT, due REAL,
                PRIMARY KEY(observation, target)
            );
            CREATE INDEX IF NOT EXISTS by_resource ON observations(url, feature, id);
        """)

    def close(self):
        self.db.close()

    def latest(self, url, feature):
        row = self.db.execute(
            "SELECT id, live, decision, due, EXISTS(SELECT 1 FROM live_evidence WHERE observation=observations.id) "
            "FROM observations "
            "WHERE url=? AND feature=? ORDER BY id DESC LIMIT 1", (url, feature)
        ).fetchone()
        if row:
            key, live, decision, due, evidence = row
            return dict(id=key, evidence=bool(evidence), live=None if live is None else bool(live),
                        decision=decision, due=due)

    def record(self, url, feature, live, *, evidence=None):
        now = time()
        previous = self.latest(url, feature)
        decision = "covered" if live else "retry"
        if (live is False and previous and previous["live"] is False
                and now >= previous["due"]):
            decision = "review_stale"
        due = now + (RETRY if decision == "retry" else RECHECK)
        with self.db:
            key = self.db.execute(
                "INSERT INTO observations(url,feature,checked,live,decision,due) VALUES(?,?,?,?,?,?)",
                (url, feature, now, live, decision, due),
            ).lastrowid
            self.db.execute("DELETE FROM live_evidence WHERE url=? AND feature=?", (url, feature))
            if live and evidence:
                page, image = evidence
                self.db.execute("INSERT INTO live_evidence VALUES(?,?,?,?,?)",
                                (url, feature, key, json.dumps(page), image))
        return dict(id=key, live=live, decision=decision, due=due)

    def evidence(self, observation):
        page, image = self.db.execute(
            "SELECT page,image FROM live_evidence WHERE observation=?", (observation,)
        ).fetchone()
        return json.loads(page), image

    def location(self, observation, target):
        row = self.db.execute(
            "SELECT result,due FROM locations WHERE observation=? AND target=?",
            (observation, target),
        ).fetchone()
        if row and row[1] > time():
            return json.loads(row[0]), row[1]

    def save_location(self, observation, target, result, due):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO locations VALUES(?,?,?,?)",
                            (observation, target, json.dumps(result), due))
