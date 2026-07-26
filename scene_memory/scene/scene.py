"""The scene builder: an active graph of resolved slots (Stage 1 core).

A Scene ingests facts (units) + their extracted triples and organizes them into
SLOTS keyed by canonical (subject, relation). Each slot holds its values over
time; the CURRENT value is the newest (highest ts) and older ones are
superseded (kept, not deleted — Zep-style invalidation). This is the structure
the read-time resolution used ad hoc, now made a first-class object.

What it exposes:
- `current_units()`  : the deconflicted view (latest per slot) — what beat the
                       reader's ~18% failure.
- `slot_of(unit)`    : canonical slot key (drop-in resolver for e2e).
- `conflicts()`      : slots that were updated (>1 distinct value).
- `open_slots()`     : slots present for an entity but with no current value.
                       (Populating EXPECTED-but-missing slots needs a schema —
                       that is Stage 4; here open slots come only from explicit
                       gaps, so on templated data this is usually empty.)
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..types import MemoryUnit
from . import canon
from .resolver_llm import slot_of as raw_slot_of


@dataclass
class SlotValue:
    obj: str
    unit: MemoryUnit


@dataclass
class Slot:
    subject: str
    relation: str
    key: str
    values: list[SlotValue] = field(default_factory=list)

    @property
    def current(self) -> SlotValue | None:
        # ties on ts (two mentions in one session): the LATER mention wins —
        # sorted() is stable, so same-ts values keep extraction order and [-1]
        # is the last thing said ("…4 films, actually 5 MCU ones" -> 5).
        return sorted(self.values, key=lambda v: v.unit.ts)[-1] if self.values else None

    @property
    def superseded(self) -> list[SlotValue]:
        cur = self.current
        return [v for v in self.values if v is not cur]


class Scene:
    def __init__(self) -> None:
        self.slots: dict[str, Slot] = {}
        self._unit_slot: dict[str, str] = {}

    @classmethod
    def from_triples(cls, units: list[MemoryUnit],
                     triples: dict[str, tuple[str, str, str]]) -> "Scene":
        sc = cls()
        for u in units:
            t = triples.get(u.id)
            if t:
                s, r, o = t
                key = canon.slot_key(s, r)
            else:
                # fall back to raw text prefix if extraction missed this fact
                key = raw_slot_of(u, triples) or u.text.lower()
                s, r, o = "", "", ""
            slot = sc.slots.get(key)
            if slot is None:
                slot = Slot(subject=s, relation=r, key=key)
                sc.slots[key] = slot
            slot.values.append(SlotValue(obj=o, unit=u))
            sc._unit_slot[u.id] = key
        return sc

    @classmethod
    def from_multi(cls, units: list[MemoryUnit],
                   unit_triples: dict[str, list[tuple[str, str, str]]]) -> "Scene":
        """Build from MANY triples per unit — a conversational session asserts
        several facts, each populating its own slot. A unit can therefore appear
        in multiple slots; `_unit_slot` keeps the first (for slot_of)."""
        sc = cls()
        for u in units:
            for t in unit_triples.get(u.id, []):
                s, r, o = t
                key = canon.slot_key(s, r)
                slot = sc.slots.get(key)
                if slot is None:
                    slot = Slot(subject=s, relation=r, key=key)
                    sc.slots[key] = slot
                slot.values.append(SlotValue(obj=o, unit=u))
                sc._unit_slot.setdefault(u.id, key)
        return sc

    def slot_of(self, unit: MemoryUnit) -> str:
        return self._unit_slot.get(unit.id, "")

    def current_units(self) -> list[MemoryUnit]:
        out = [s.current.unit for s in self.slots.values() if s.current]
        return sorted(out, key=lambda u: u.ts)

    def conflicts(self) -> list[Slot]:
        return [s for s in self.slots.values()
                if len({v.obj for v in s.values if v.obj}) > 1 or len(s.values) > 1]

    def open_slots(self) -> list[Slot]:
        return [s for s in self.slots.values() if s.current is None]

    def stats(self) -> dict:
        return {"slots": len(self.slots),
                "conflict_slots": len(self.conflicts()),
                "open_slots": len(self.open_slots())}
