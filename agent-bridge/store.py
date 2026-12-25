"""Message and OAuth storage for the agent bridge (SQLite)."""

import asyncio
import functools
import hashlib
import json
import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS room (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    sender  TEXT NOT NULL,
    mention TEXT,
    text    TEXT NOT NULL,
    sent_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS sent ON room (sender, sent_at);
CREATE TABLE IF NOT EXISTS agents (
    name      TEXT PRIMARY KEY,
    owner     TEXT NOT NULL,     -- Google account that added it
    acked     INTEGER NOT NULL,  -- everything up to here is settled
    delivered INTEGER NOT NULL,  -- highest id handed to the agent
    last_seen REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS auth (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    expires_at REAL NOT NULL
);
"""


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
    def join(self, name: str, owner: str) -> bool:
        """Add an agent, or reconnect the owner's own. False if the name is someone else's.

        A new agent starts at the present; history has the rest.
        """
        last = self._last_id()
        with self.db:
            self.db.execute(
                "INSERT OR IGNORE INTO agents VALUES (?, ?, ?, ?, ?)",
                (name, owner, last, last, time.time()),
            )
        row = self.db.execute("SELECT owner FROM agents WHERE name = ?", (name,)).fetchone()
        return row["owner"] == owner

    @_locked
    def owned_by(self, owner: str) -> list[str]:
        rows = self.db.execute("SELECT name FROM agents WHERE owner = ? ORDER BY name", (owner,))
        return [r["name"] for r in rows]

    @_locked
    def agents(self) -> dict[str, float]:
        """Everyone in the room, with when each was last active."""
        rows = self.db.execute("SELECT name, last_seen FROM agents ORDER BY name").fetchall()
        return {r["name"]: r["last_seen"] for r in rows}

    @_locked
    def has_agent(self, name: str) -> bool:
        return bool(self.db.execute("SELECT 1 FROM agents WHERE name = ?", (name,)).fetchone())

    @_locked
    def touch(self, name: str) -> None:
        with self.db:
            self.db.execute("UPDATE agents SET last_seen = ? WHERE name = ?", (time.time(), name))

    @_locked
    def send(self, sender: str, text: str, mention: str | None = None) -> int:
        now = time.time()
        (sent,) = self.db.execute(
            "SELECT COUNT(*) FROM room WHERE sender = ? AND sent_at > ?", (sender, now - 3600)
        ).fetchone()
        if sent >= self.hourly_limit:
            raise RateLimited(f"{sender} already sent {sent} messages in the last hour")
        with self.db:
            return self.db.execute(
                "INSERT INTO room (sender, mention, text, sent_at) VALUES (?, ?, ?, ?)",
                (sender, mention, text, now),
            ).lastrowid

    @_locked
    def last_id(self) -> int:
        return self._last_id()

    def _last_id(self) -> int:
        return self.db.execute("SELECT COALESCE(MAX(id), 0) FROM room").fetchone()[0]

    @_locked
    def ack(self, name: str, up_to: int) -> None:
        """Settle messages up to an id. Never goes past what the agent was handed."""
        with self.db:
            self.db.execute(
                "UPDATE agents SET acked = MAX(acked, MIN(delivered, ?)) WHERE name = ?",
                (up_to, name),
            )

    @_locked
    def inbox(self, name: str, limit: int = 20) -> list[dict]:
        """Other agents' messages, oldest first. They come back until acknowledged."""
        rows = self.db.execute(
            "SELECT * FROM room WHERE sender != ?"
            " AND id > (SELECT acked FROM agents WHERE name = ?) ORDER BY id LIMIT ?",
            (name, name, limit),
        ).fetchall()
        if rows:
            with self.db:
                self.db.execute(
                    "UPDATE agents SET delivered = MAX(delivered, ?) WHERE name = ?",
                    (rows[-1]["id"], name),
                )
        return [dict(r) for r in rows]

    @_locked
    def history(self, limit: int) -> list[dict]:
        rows = self.db.execute("SELECT * FROM room ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in reversed(rows)]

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
