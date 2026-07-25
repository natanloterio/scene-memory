"""Relation normalization (Stage 2h) — merge same-attribute slots at build time.

The recall extractor labels one real attribute several inconsistent ways
("personal_best_time" vs "charity 5k run result"), so an update splits across
zero-overlap slots and neither the merge nor the selector can reunite them
(§2g residual). Here an LLM assigns a CANONICAL attribute name to each slot's
relation; slots sharing a canonical name (and subject) collapse into one, values
pooled and recency deciding `current`. The selection menu also shrinks.

Deliberately conservative: the LLM sees relations ONLY (not values, which made it
cluster by topic and over-merge distinct instances), and is told to keep slots
separate when unsure. Cached per scene. Measured, not assumed — over-merge would
destroy the conflict structure, so this is validated head-to-head, never trusted.

RESULT (measured, LongMemEval-S 78 KU, gemma extract+select): NET NEGATIVE.
obj_acc 0.513 -> 0.500 (net -1). The strict prompt merged only ~0.3 slots/scene
(too conservative to reunite the split updates it was built for — the 5K case
stayed 38->38 groups); where it DID merge it over-merged and polluted slots
(3 losses vs 2 gains). Conclusion: post-hoc LLM relation clustering can't
reliably repair inconsistent extractor labels — it under-merges the real splits
and over-merges distinct instances. Kept as a documented negative experiment;
NOT wired into the shipped pipeline. The real lever is schema-guided extraction
(a fixed relation vocabulary at extraction time), not read-time repair.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..types import MemoryUnit
from .scene import Scene

_CACHE = Path(__file__).resolve().parents[2] / "data" / "relation_norm"
_SYS = (
    "Below is a numbered list of relation phrases describing attributes of one "
    "user. Assign each a short canonical attribute name (lowercase, 1-3 words). "
    "Two phrases get the SAME name ONLY if they describe the exact same real "
    "attribute (e.g. 'personal best 5k time' and '5k run result time'). When in "
    "doubt, give DIFFERENT names — do NOT group merely related topics. Output one "
    "line per index: 'index: name'. Nothing else."
)


def _labels(resp: str, n: int) -> dict[int, str]:
    out = {}
    for line in resp.splitlines():
        m = re.match(r"\s*(\d+)\s*[:\-]\s*(.+)", line)
        if m:
            i = int(m.group(1))
            if 0 <= i < n:
                out[i] = re.sub(r"\s+", " ", m.group(2).strip().lower())
    return out


def canonical_labels(scene: Scene, client, cache_key: str) -> dict[str, str]:
    """slot.key -> canonical attribute name (relations only, cached)."""
    _CACHE.mkdir(parents=True, exist_ok=True)
    model = getattr(client, "model", "x").replace(":", "_")
    cache = _CACHE / f"{cache_key}.{model}.json"
    slots = list(scene.slots.values())
    if cache.exists():
        raw = json.loads(cache.read_text(encoding="utf-8"))
        return raw
    if hasattr(client, "num_predict"):
        client.num_predict = max(getattr(client, "num_predict", 0), 700)
    listing = "\n".join(f"{i}: {s.relation}" for i, s in enumerate(slots))
    resp = client.complete(_SYS, f"Relations:\n{listing}\n\nCanonical names:")
    lab = _labels(resp, len(slots))
    out = {s.key: lab.get(i, s.relation) for i, s in enumerate(slots)}
    cache.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


def normalize_scene(scene: Scene, client, cache_key: str) -> Scene:
    """Collapse slots whose relation maps to the same canonical name AND share a
    canonical subject. Values are pooled; the merged slot keeps a representative
    (subject, relation) and its `current` is the newest across the pool."""
    from . import canon
    labels = canonical_labels(scene, client, cache_key)
    # rebuild as multi-triples keyed by (subject, canonical-name)
    unit_triples: dict[str, list[tuple[str, str, str]]] = {}
    rep: dict[str, tuple[str, str]] = {}          # group -> representative (subj, rel)
    for slot in scene.slots.values():
        name = labels.get(slot.key, slot.relation)
        gkey = f"{canon.canon_subject(slot.subject)}||{name}"
        rep.setdefault(gkey, (slot.subject, name))
        for v in slot.values:
            unit_triples.setdefault(v.unit.id, []).append(
                (rep[gkey][0], rep[gkey][1], v.obj))
    # collect the actual MemoryUnits
    units = {}
    for slot in scene.slots.values():
        for v in slot.values:
            units[v.unit.id] = v.unit
    return Scene.from_multi(list(units.values()), unit_triples)
