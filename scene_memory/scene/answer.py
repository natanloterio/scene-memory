"""Scene-reader (Stage 2i) — a small reader over the COMPRESSED scene.

The pure structural resolver picks one slot and returns slot.current (obj_acc
0.513). It caps out on two things: multi-faceted queries (picks the wrong slot)
and free-form gold (a single value can't be "Yes" or a sentence — the §2h
inextraível ceiling of ~0.83). This module instead renders the whole scene as a
few hundred words — every slot's values in time order — and lets a small LLM
answer the question, told that the most recent value wins.

Why it beats reading the raw sessions (measured, same model): the scene is a
deconflicted, entity-grouped, recency-ordered COMPRESSION of ~123k tokens into
~550 words. The reader over the scene (0.603) beats the reader over the raw
top-5 sessions (0.513, same gemma) by +0.090 at ~16x less input — the noise the
scene strips out is exactly what confuses a reader on raw conversation. It also
generates free-form answers, cracking the obj-match ceiling.

The full value history (not just `current`) is shown, so a "what was my PREVIOUS
X" question can still be answered — the forgetting-aware axis, for free.
"""
from __future__ import annotations

from .scene import Scene

SYSTEM = (
    "You answer a question from a list of facts about the user, shown in time "
    "order (later = more recent). Some facts were updated — when facts about the "
    "SAME thing conflict, use the MOST RECENT one, unless the question asks about "
    "a past/previous state. Answer with ONLY the value, no explanation."
)


def render_scene(scene: Scene) -> str:
    """The scene as compact numbered lines, every value in chronological order."""
    rows = []
    for slot in scene.slots.values():
        for v in slot.values:
            rows.append((v.unit.ts, f"{slot.subject} {slot.relation}: {v.obj}"))
    rows.sort(key=lambda r: r[0])
    return "\n".join(f"{i + 1}. {text}" for i, (_, text) in enumerate(rows))


def answer_from_scene(scene: Scene, query: str, client) -> str:
    """Generate an answer to `query` by reading the compressed scene."""
    facts = render_scene(scene)
    return client.complete(SYSTEM, f"Facts:\n{facts}\n\nQuestion: {query}\nAnswer:")
