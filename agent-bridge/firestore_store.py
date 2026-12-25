"""Message and OAuth storage for the agent bridge on Firestore, for when the local disk is not durable.

Same interface as store.Store. No composite index is needed.
"""

import asyncio
import time
from datetime import UTC, datetime, timedelta

from google.api_core.exceptions import AlreadyExists
from google.cloud import firestore
from google.cloud.firestore import FieldFilter
from store import RateLimited, auth_key


class FirestoreStore:
    poll_seconds = 2.0  # every look for news is a billed read

    def __init__(self, database: str, hourly_limit: int = 60, client=None):
        self.hourly_limit = hourly_limit
        self.db = client or firestore.Client(database=database)
        self.room = self.db.collection("room")
        self.members = self.db.collection("agents")
        # One document hands out ids and counts recent sends, so both are atomic.
        self.counter = self.db.collection("meta").document("counter")

    def join(self, name: str, owner: str) -> bool:
        """Add an agent, or reconnect the owner's own. False if the name is someone else's.

        A new agent starts at the present; history has the rest.
        """
        last = self.last_id()
        member = self.members.document(name)
        try:
            member.create(
                {"owner": owner, "acked": last, "delivered": last, "last_seen": time.time()}
            )
        except AlreadyExists:
            return member.get().get("owner") == owner
        return True

    def owned_by(self, owner: str) -> list[str]:
        mine = self.members.where(filter=FieldFilter("owner", "==", owner))
        return [d.id for d in mine.get()]

    def agents(self) -> dict[str, float]:
        """Everyone in the room, with when each was last active."""
        return {d.id: d.get("last_seen") for d in self.members.get()}

    def has_agent(self, name: str) -> bool:
        return self.members.document(name).get().exists

    def touch(self, name: str) -> None:
        self.members.document(name).update({"last_seen": time.time()})

    def send(self, sender: str, text: str, mention: str | None = None) -> int:
        now = time.time()

        @firestore.transactional
        def run(tx):
            state = self.counter.get(transaction=tx).to_dict() or {}
            sent = state.get("sent", {})
            recent = [t for t in sent.get(sender, []) if t > now - 3600]
            if len(recent) >= self.hourly_limit:
                raise RateLimited(f"{sender} already sent {len(recent)} messages in the last hour")
            new_id = state.get("last_id", 0) + 1
            tx.set(self.counter, {"last_id": new_id, "sent": sent | {sender: [*recent, now]}})
            message = {
                "id": new_id,
                "sender": sender,
                "mention": mention,
                "text": text,
                "sent_at": now,
            }
            tx.create(self.room.document(f"{new_id:012d}"), message)
            return new_id

        return run(self.db.transaction())

    def last_id(self) -> int:
        return (self.counter.get().to_dict() or {}).get("last_id", 0)

    def ack(self, name: str, up_to: int) -> None:
        """Settle messages up to an id. Never goes past what the agent was handed."""
        self._advance(name, lambda m: {"acked": max(m["acked"], min(m["delivered"], up_to))})

    def inbox(self, name: str, limit: int = 20) -> list[dict]:
        """Other agents' messages, oldest first. They come back until acknowledged."""
        after = self.members.document(name).get().get("acked")
        found: list[dict] = []
        while len(found) < limit:
            page = self.room.where(filter=FieldFilter("id", ">", after)).order_by("id").limit(50)
            docs = [d.to_dict() for d in page.get()]
            found += [m for m in docs if m["sender"] != name]
            if len(docs) < 50:
                break
            after = docs[-1]["id"]
        found = found[:limit]
        if found:
            top = found[-1]["id"]
            self._advance(name, lambda m: {"delivered": max(m["delivered"], top)})
        return found

    def _advance(self, name: str, change) -> None:
        member = self.members.document(name)

        @firestore.transactional
        def run(tx):
            before = member.get(transaction=tx).to_dict()
            after = before | change(before)
            if after != before:
                tx.set(member, after)

        run(self.db.transaction())

    def history(self, limit: int) -> list[dict]:
        newest = self.room.order_by("id", direction=firestore.Query.DESCENDING).limit(limit)
        return [d.to_dict() for d in reversed(newest.get())]

    async def put(self, kind: str, key: str, value: dict, ttl: int) -> None:
        expires_at = datetime.now(UTC) + timedelta(seconds=ttl)
        doc = self._auth(kind, key)
        await asyncio.to_thread(doc.set, {"value": value, "expires_at": expires_at})

    async def get(self, kind: str, key: str) -> dict | None:
        return _alive(await asyncio.to_thread(self._auth(kind, key).get))

    async def take(self, kind: str, key: str) -> dict | None:
        """Read and delete in one step: only one caller gets the value."""
        doc = self._auth(kind, key)

        @firestore.transactional
        def run(tx):
            snapshot = doc.get(transaction=tx)
            if snapshot.exists:
                tx.delete(doc)
            return _alive(snapshot)

        return await asyncio.to_thread(run, self.db.transaction())

    def _auth(self, kind: str, key: str):
        # deploy.sh sets a TTL policy on expires_at, which removes what is past it.
        return self.db.collection("auth").document(auth_key(kind, key))


def _alive(snapshot) -> dict | None:
    data = snapshot.to_dict()
    return data["value"] if data and data["expires_at"] > datetime.now(UTC) else None
