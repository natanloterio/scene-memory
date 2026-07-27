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
    """One observed value of a slot, tied to the unit that asserted it.

    `obj` é o valor ENRIQUECIDO — o que o reparo de valor produziu para casar
    com o matcher lexical do benchmark, e que costuma arrastar a oração inteira
    de origem ("lisboa; eu moro em lisboa e trabalho como engenheiro"). Não é
    texto para mostrar a ninguém.

    `core` é o valor como o extrator o copiou, antes de qualquer reparo — é ele
    que se exibe. Vazio quando não houve reparo (aí `obj` já é o núcleo), e a
    propriedade `display` resolve os dois casos.
    """
    obj: str
    unit: MemoryUnit
    core: str = ""

    @property
    def display(self) -> str:
        """O valor legível: o núcleo extraído, ou o próprio obj se não houve
        reparo. Consumidor mostra ISTO; o matcher continua vendo `obj`."""
        return self.core or self.obj


@dataclass
class Slot:
    """All values seen over time for one canonical (subject, relation)."""
    subject: str
    relation: str
    key: str
    values: list[SlotValue] = field(default_factory=list)

    @property
    def current(self) -> SlotValue | None:
        """Newest value by unit ts; None when the slot has no values."""
        # ties on ts (two mentions in one session): the LATER mention wins —
        # sorted() is stable, so same-ts values keep extraction order and [-1]
        # is the last thing said ("…4 films, actually 5 MCU ones" -> 5).
        if not self.values:
            return None
        return sorted(self.values, key=lambda value: value.unit.ts)[-1]

    @property
    def superseded(self) -> list[SlotValue]:
        """Every value except the current one — kept, not deleted (Zep-style)."""
        current = self.current
        return [value for value in self.values if value is not current]


class Scene:
    """Active graph of resolved slots — see the module docstring for the model."""

    def __init__(self) -> None:
        self.slots: dict[str, Slot] = {}
        self._unit_slot: dict[str, str] = {}
        self._by_subject: dict[str, list[Slot]] | None = None

    @property
    def by_subject(self) -> dict[str, list[Slot]]:
        """Índice sujeito-canônico -> slots (lookup O(1) do hop na travessia
        multi-hop). Construído no primeiro acesso — a cena está completa após
        from_triples/from_multi, então não há invalidação a gerir."""
        if self._by_subject is None:
            index: dict[str, list[Slot]] = {}
            for slot in self.slots.values():
                index.setdefault(canon.canon_subject(slot.subject), []).append(slot)
            self._by_subject = index
        return self._by_subject

    def _ingest(self, key: str, subject: str, relation: str,
                obj: str, unit: MemoryUnit) -> None:
        """Get-or-create the slot for `key` and append the observed value.
        Slot creation order == first-mention order (dict insertion order feeds
        the selector menu and tie-breaks — behavior, not cosmetics)."""
        slot = self.slots.get(key)
        if slot is None:
            slot = Slot(subject=subject, relation=relation, key=key)
            self.slots[key] = slot
        slot.values.append(SlotValue(obj=obj, unit=unit))

    @classmethod
    def from_triples(cls, units: list[MemoryUnit],
                     triples: dict[str, tuple[str, str, str]]) -> Scene:
        scene = cls()
        for unit in units:
            triple = triples.get(unit.id)
            if triple:
                subject, relation, obj = triple
                # predicate-swallowed subjects split slots AND lose all
                # relation signal at query time (§palheiros autopsy)
                subject, relation = canon.denominalize(subject, relation)
                key = canon.slot_key(subject, relation)
            else:
                # fall back to raw text prefix if extraction missed this fact
                key = raw_slot_of(unit, triples) or unit.text.lower()
                subject, relation, obj = "", "", ""
            scene._ingest(key, subject, relation, obj, unit)
            scene._unit_slot[unit.id] = key
        return scene

    @classmethod
    def from_multi(cls, units: list[MemoryUnit],
                   unit_triples: dict[str, list[tuple[str, str, str]]]) -> Scene:
        """Build from MANY triples per unit — a conversational session asserts
        several facts, each populating its own slot. A unit can therefore appear
        in multiple slots; `_unit_slot` keeps the first (for slot_of)."""
        scene = cls()
        for unit in units:
            for subject, relation, obj in unit_triples.get(unit.id, []):
                key = canon.slot_key(subject, relation)
                scene._ingest(key, subject, relation, obj, unit)
                scene._unit_slot.setdefault(unit.id, key)
        return scene

    def slot_of(self, unit: MemoryUnit) -> str:
        """Canonical slot key of the unit; '' if the unit was never ingested."""
        return self._unit_slot.get(unit.id, "")

    def current_units(self) -> list[MemoryUnit]:
        """Deconflicted view — one unit per slot, the newest — ordered by ts."""
        newest = [slot.current.unit for slot in self.slots.values() if slot.current]
        return sorted(newest, key=lambda unit: unit.ts)

    def conflicts(self) -> list[Slot]:
        """Slots that were updated over time (>1 value recorded).

        Note: the first clause is subsumed by the second (>1 distinct objs
        implies >1 values), but this is frozen metric semantics — do not
        simplify."""
        return [slot for slot in self.slots.values()
                if len({value.obj for value in slot.values if value.obj}) > 1
                or len(slot.values) > 1]

    def open_slots(self) -> list[Slot]:
        """Slots with no current value — see the module note on Stage 4."""
        return [slot for slot in self.slots.values() if slot.current is None]

    def stats(self) -> dict:
        """Counters for harness logging."""
        return {"slots": len(self.slots),
                "conflict_slots": len(self.conflicts()),
                "open_slots": len(self.open_slots())}
