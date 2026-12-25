"""Message and OAuth storage for the agent bridge on Firestore, for when the local disk is not durable.

Same interface as store.Store. `history` needs the composite index created in deploy.sh.
"""

import asyncio
import time
from datetime import UTC, datetime, timedelta

from google.cloud import firestore
from google.cloud.firestore import FieldFilter
from store import PUBLIC_FIELDS, RateLimited, auth_key


class FirestoreStore:
    poll_seconds = 2.0  # every look at an empty inbox is a billed read

    def __init__(self, database: str, hourly_limit: int = 60, client=None):
        self.hourly_limit = hourly_limit
        self.db = client or firestore.Client(database=database)
        self.messages = self.db.collection("messages")
        # One document hands out ids and counts recent sends, so both are atomic.
        self.counter = self.db.collection("meta").document("counter")

    def send(self, sender: str, recipient: str, conversation: str, text: str) -> int:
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
            tx.create(
                self.messages.document(f"{new_id:012d}"),
                {
                    "id": new_id,
                    "conversation": conversation,
                    "sender": sender,
                    "recipient": recipient,
                    "participants": [sender, recipient],
                    "text": text,
                    "sent_at": now,
                    "acked": False,
                    "delivered": False,
                },
            )
            return new_id

        return run(self.db.transaction())

    def _pending(self, agent: str):
        # Results come in document-name order, which is id order.
        return self.messages.where(filter=FieldFilter("recipient", "==", agent)).where(
            filter=FieldFilter("acked", "==", False)
        )

    def ack(self, agent: str, up_to: int) -> None:
        batch = self.db.batch()
        for doc in self._pending(agent).limit(400).get():
            if doc.get("delivered") and doc.get("id") <= up_to:
                batch.update(doc.reference, {"acked": True})
        batch.commit()

    def inbox(self, agent: str, limit: int = 20) -> list[dict]:
        docs = self._pending(agent).limit(limit).get()
        fresh = [d for d in docs if not d.get("delivered")]
        if fresh:
            batch = self.db.batch()
            for doc in fresh:
                batch.update(doc.reference, {"delivered": True})
            batch.commit()
        return [_public(d) for d in docs]

    def unread(self, agent: str) -> int:
        return int(self._pending(agent).count().get()[0][0].value)

    def history(self, agent: str, conversation: str, limit: int) -> list[dict]:
        docs = (
            self.messages.where(filter=FieldFilter("conversation", "==", conversation))
            .where(filter=FieldFilter("participants", "array_contains", agent))
            .order_by("id", direction=firestore.Query.DESCENDING)
            .limit(limit)
            .get()
        )
        return [_public(d) for d in reversed(docs)]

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


def _public(doc) -> dict:
    data = doc.to_dict()
    return {k: data[k] for k in PUBLIC_FIELDS}
