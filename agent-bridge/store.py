"""Message and OAuth storage for the agent bridge (SQLite)."""

import asyncio
import functools
import hashlib
import json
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
CREATE TABLE IF NOT EXISTS auth (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    expires_at REAL NOT NULL
);
"""


PUBLIC_FIELDS = ("id", "conversation", "sender", "recipient", "text", "sent_at")


class RateLimited(Exception):
    pass


def auth_key(kind: str, key: str) -> str:
    """Codes and tokens are looked up by hash, so the database never holds a usable one."""
    return f"{kind}-{hashlib.sha256(key.encode()).hexdigest()}"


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

    async def put(self, kind: str, key: str, value: dict, ttl: int) -> None:
        await asyncio.to_thread(self._put, auth_key(kind, key), value, ttl)

    async def get(self, kind: str, key: str) -> dict | None:
        return await asyncio.to_thread(self._get, auth_key(kind, key), False)

    async def take(self, kind: str, key: str) -> dict | None:
        """Read and delete in one step: only one caller gets the value."""
        return await asyncio.to_thread(self._get, auth_key(kind, key), True)

    @_locked
    def _put(self, key: str, value: dict, ttl: int) -> None:
        now = time.time()
        with self.db:
            self.db.execute("DELETE FROM auth WHERE expires_at < ?", (now,))
            self.db.execute(
                "INSERT OR REPLACE INTO auth VALUES (?, ?, ?)", (key, json.dumps(value), now + ttl)
            )

    @_locked
    def _get(self, key: str, delete: bool) -> dict | None:
        row = self.db.execute(
            "SELECT value FROM auth WHERE key = ? AND expires_at > ?", (key, time.time())
        ).fetchone()
        if delete:
            with self.db:
                self.db.execute("DELETE FROM auth WHERE key = ?", (key,))
        return json.loads(row["value"]) if row else None


def _public(row: sqlite3.Row) -> dict:
    return {k: row[k] for k in PUBLIC_FIELDS}
