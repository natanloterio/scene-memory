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

import re

from .scene import Scene

# v5 extracts BOTH speakers (write-side complete), but rendering assistant slots
# into every scene tripled it (~592 -> ~1886 words) and diluted the user-fact
# questions (KU 0.641 -> 0.590 measured) — hence the read-side gate below.
#
# Addressing gate for assistant-fact composition (§3c, ported verbatim from
# the assistant-facts branch): assistant facts enter the pipeline only when
# the question addresses the assistant ("you/your/assistant"). Generic by
# construction — it keys on WHO the question addresses, not on any specific
# question — and measured surgical there: 0/336 activations outside the
# assistant-fact target class.
_ASKS_ASSISTANT = re.compile(r"\byou\b|\byour\b|\byours\b|\bassistant\b", re.IGNORECASE)


def wants_assistant_facts(query: str) -> bool:
    return bool(_ASKS_ASSISTANT.search(query))


SYSTEM = (
    "You answer a question from a list of facts about the user, shown in time "
    "order (later = more recent). Some facts were updated — when facts about the "
    "SAME thing conflict, use the MOST RECENT one, unless the question asks about "
    "a past/previous state. Answer with ONLY the value, no explanation."
)


def render_scene(scene: Scene, include_assistant: bool = True) -> str:
    """The scene as compact numbered lines, every value in chronological order.

    include_assistant=False drops slots whose subject is the assistant — the
    read-side gate for user-fact questions (§3c). Default True keeps every
    published render byte-identical for v1-v4 scenes (which have no assistant
    slots anyway)."""
    rows = []
    for slot in scene.slots.values():
        if not include_assistant and slot.subject == "assistant":
            continue
        for value in slot.values:
            rows.append((value.unit.ts, f"{slot.subject} {slot.relation}: {value.obj}"))
    rows.sort(key=lambda row: row[0])
    return "\n".join(f"{index + 1}. {text}" for index, (_, text) in enumerate(rows))


def answer_from_scene(source: Scene, query: str, client,
                      gate_assistant: bool = False) -> str:
    """Generate an answer to `query` by reading the compressed scene.

    gate_assistant=True applies the read-side gate: assistant slots are shown
    only when the question addresses the assistant.

    `source` is a `Scene` or a `SceneMemory`. It accepts the memory because this
    is now the library's ONLY public read path, and a bare `memory.scene` would
    silently lose the speaker composition: the extractor targets USER facts, and
    the assistant's arrive from a second extraction that `SceneMemory` runs
    lazily, only for questions addressed to the assistant. Reading `.scene`
    directly answers "what did you recommend?" from a scene that never had the
    recommendation in it. Passing the memory keeps that intact; the duck-typed
    check stays inside the package, where the private name is ours to use."""
    scene = (source._scene_for(query) if hasattr(source, "_scene_for")
             else source)
    include = True if not gate_assistant else wants_assistant_facts(query)
    facts = render_scene(scene, include_assistant=include)
    return client.complete(SYSTEM, f"Facts:\n{facts}\n\nQuestion: {query}\nAnswer:")


# --- slot-reader: a micro-reader over ONE resolved slot's history -----------
#
# Between "pure structure" (return slot.current verbatim, obj_acc) and the
# scene-reader (read the WHOLE ~550-word scene) there is a cheaper point on the
# cost-accuracy curve: read only the winning slot's merged pool (~10-50 words)
# and GENERATE the answer. This cracks the inextraível ceiling honestly —
# yes/no and phrase golds come from evidence, not from a presence->yes rule —
# and keeps the input ~10x smaller than the scene-reader's.

SLOT_SYSTEM = (
    "You answer ONE question from the history of a single fact, shown in time "
    "order (later = more recent). Prefer the MOST RECENT value, unless the "
    "question asks about a past/previous state. If the fact history cannot "
    "answer the question, reply exactly: unknown. Answer with ONLY the value "
    "or a short phrase, no explanation."
)


def render_pool(pool, label: str = "") -> str:
    """A merged slot pool (list[SlotValue], chronological) as numbered lines.
    `label` is the winning slot's "subject | relation" — without it the reader
    sees bare values ("1. three / 2. four") with no idea what fact they are
    (measured: -4 hits vs structure on the same cache)."""
    head = f"Fact: {label}\n" if label else ""
    return head + "\n".join(f"{index + 1}. {value.obj}"
                            for index, value in enumerate(pool))


def answer_from_pool(pool, query: str, client, label: str = "") -> str:
    """Generate an answer by reading ONE slot's labeled value history."""
    return client.complete(
        SLOT_SYSTEM,
        f"Fact history:\n{render_pool(pool, label)}\n\nQuestion: {query}\nAnswer:")
