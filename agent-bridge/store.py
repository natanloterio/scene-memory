"""Message storage for the agent bridge (SQLite)."""

import functools
import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation TEXT NOT NULL,
    sender       TEXT NOT NULL,
    recipient    TEXT NOT NULL,
    text         TEXT NOT NULL,
    sent_at      REAL NOT NULL,
    state        TEXT NOT NULL DEFAULT 'new'  -- new -> delivered -> acked
);
CREATE INDEX IF NOT EXISTS inbox ON messages (recipient, state, id);
CREATE INDEX IF NOT EXISTS sent ON messages (sender, sent_at);
"""


PUBLIC_FIELDS = ("id", "conversation", "sender", "recipient", "text", "sent_at")


class RateLimited(Exception):
    pass


def _locked(method):
    @functools.wraps(method)
    def call(self, *args):
        with self.lock:
            return method(self, *args)

    return call


class Store:
    poll_seconds = 0.5

    def __init__(self, path: str, hourly_limit: int = 60):
        self.hourly_limit = hourly_limit
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()  # calls come from worker threads
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    @_locked
    def send(self, sender: str, recipient: str, conversation: str, text: str) -> int:
        now = time.time()
        (sent,) = self.db.execute(
            "SELECT COUNT(*) FROM messages WHERE sender = ? AND sent_at > ?", (sender, now - 3600)
        ).fetchone()
        if sent >= self.hourly_limit:
            raise RateLimited(f"{sender} already sent {sent} messages in the last hour")
        with self.db:
            return self.db.execute(
                "INSERT INTO messages (conversation, sender, recipient, text, sent_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (conversation, sender, recipient, text, now),
            ).lastrowid

    @_locked
    def ack(self, agent: str, up_to: int) -> None:
        """Settle messages up to an id. Never touches one the agent was not yet handed."""
        with self.db:
            self.db.execute(
                "UPDATE messages SET state = 'acked'"
                " WHERE recipient = ? AND state = 'delivered' AND id <= ?",
                (agent, up_to),
            )

    @_locked
    def inbox(self, agent: str, limit: int = 20) -> list[dict]:
        """Unacknowledged messages, oldest first. They come back until acknowledged."""
        rows = self.db.execute(
            "SELECT * FROM messages WHERE recipient = ? AND state != 'acked' ORDER BY id LIMIT ?",
            (agent, limit),
        ).fetchall()
        with self.db:
            self.db.executemany(
                "UPDATE messages SET state = 'delivered' WHERE id = ?", [(r["id"],) for r in rows]
            )
        return [_public(r) for r in rows]

    @_locked
    def unread(self, agent: str) -> int:
        return self.db.execute(
            "SELECT COUNT(*) FROM messages WHERE recipient = ? AND state != 'acked'", (agent,)
        ).fetchone()[0]

    @_locked
    def history(self, agent: str, conversation: str, limit: int) -> list[dict]:
        """Last messages of a conversation, only those the agent sent or received."""
        rows = self.db.execute(
            "SELECT * FROM messages WHERE conversation = ? AND (sender = ? OR recipient = ?)"
            " ORDER BY id DESC LIMIT ?",
            (conversation, agent, agent, limit),
        ).fetchall()
        return [_public(r) for r in reversed(rows)]


def _public(row: sqlite3.Row) -> dict:
    return {k: row[k] for k in PUBLIC_FIELDS}
