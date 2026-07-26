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
    labels = {}
    for line in resp.splitlines():
        match = re.match(r"\s*(\d+)\s*[:\-]\s*(.+)", line)
        if match:
            index = int(match.group(1))
            if 0 <= index < n:
                labels[index] = re.sub(r"\s+", " ", match.group(2).strip().lower())
    return labels


def canonical_labels(scene: Scene, client, cache_key: str) -> dict[str, str]:
    """slot.key -> canonical attribute name (relations only, cached)."""
    _CACHE.mkdir(parents=True, exist_ok=True)
    model = getattr(client, "model", "x").replace(":", "_")
    cache = _CACHE / f"{cache_key}.{model}.json"
    if cache.exists():
        raw = json.loads(cache.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise RuntimeError(f"corrupt relation-norm cache {cache}; "
                               f"delete the file to re-normalize")
        return raw
    slots = list(scene.slots.values())
    if hasattr(client, "num_predict"):
        client.num_predict = max(getattr(client, "num_predict", 0), 700)
    listing = "\n".join(f"{index}: {slot.relation}" for index, slot in enumerate(slots))
    resp = client.complete(_SYS, f"Relations:\n{listing}\n\nCanonical names:")
    label_by_index = _labels(resp, len(slots))
    canonical = {slot.key: label_by_index.get(index, slot.relation)
                 for index, slot in enumerate(slots)}
    cache.write_text(json.dumps(canonical, ensure_ascii=False), encoding="utf-8")
    return canonical


def normalize_scene(scene: Scene, client, cache_key: str) -> Scene:
    """Collapse slots whose relation maps to the same canonical name AND share a
    canonical subject. Values are pooled; the merged slot keeps a representative
    (subject, relation) and its `current` is the newest across the pool."""
    from . import canon
    labels = canonical_labels(scene, client, cache_key)
    # rebuild as multi-triples keyed by (subject, canonical-name)
    unit_triples: dict[str, list[tuple[str, str, str]]] = {}
    representative: dict[str, tuple[str, str]] = {}   # group -> representative (subj, rel)
    for slot in scene.slots.values():
        name = labels.get(slot.key, slot.relation)
        group_key = f"{canon.canon_subject(slot.subject)}||{name}"
        representative.setdefault(group_key, (slot.subject, name))
        for value in slot.values:
            unit_triples.setdefault(value.unit.id, []).append(
                (representative[group_key][0], representative[group_key][1], value.obj))
    # collect the actual MemoryUnits
    units = {}
    for slot in scene.slots.values():
        for value in slot.values:
            units[value.unit.id] = value.unit
    return Scene.from_multi(list(units.values()), unit_triples)
