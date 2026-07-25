"""Core data types shared across the harness.

Deliberately minimal and dependency-free. A `MemoryUnit` is the atomic
retrievable item; `recall@k` is defined over unit ids, which keeps the
primary metric exact and judge-free (see spec §6).
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class MemoryUnit:
    """One retrievable chunk of history (usually a user turn / a stated fact)."""
    id: str
    text: str
    session_id: str = ""
    ts: int = 0            # logical time / ordering within the example
    speaker: str = "user"
    meta: dict = field(default_factory=dict)


@dataclass
class Example:
    """One evaluation instance: a history + a query + the gold evidence unit(s)."""
    id: str
    units: list[MemoryUnit]
    query: str
    gold_unit_ids: list[str]
    gold_answer: str | None = None
    category: str = ""
    meta: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Retrieved:
    unit_id: str
    score: float


# --- Scene layer types (used from Stage 1 on; here so the shape is fixed) ---

@dataclass
class Slot:
    """An open hole in the scene: a relation whose target is not yet known."""
    subject: str
    relation: str
    target_type: str
    status: str = "open"          # open | filled
    target: str | None = None


@dataclass
class Scene:
    """The active, temporary subgraph used as a structured query (spec §3.2)."""
    entities: list[str] = field(default_factory=list)
    relations: list[tuple[str, str, str]] = field(default_factory=list)
    open_slots: list[Slot] = field(default_factory=list)
