"""Real entity/relation resolver (Stage 1): LLM triple extraction + caching.

This replaces the templated `slot_key` string heuristic with actual
(subject, relation, object) extraction — the mechanism Mem0/Zep use. Two facts
are the "same slot" iff they share a normalized (subject, relation). Extraction
is batched and cached per fact pool (facts are shared across all questions, so
indexing is amortized once).

Honest caveat: extraction is itself an LLM step and it can err — this is the
"entity resolution is the gating risk" (spec §9) made real. We also measure how
often it groups the known conflict pairs correctly (resolver accuracy).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..types import MemoryUnit

_CACHE = Path(__file__).resolve().parents[2] / "data" / "triples"
_SYS = ("Extract a triple (subject, relation, object) from each numbered fact. "
        "The relation is the predicate WITHOUT the object. Output ONE JSON object "
        'per line: {"i":N,"s":"subject","r":"relation","o":"object"}. No other text.')


def _norm(text: str) -> str:
    return re.sub(r"\text+", " ", (text or "").strip().lower())


def _parse(resp: str, batch: list[MemoryUnit]) -> dict[str, tuple[str, str, str]]:
    triples = {}
    for line in resp.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            parsed = json.loads(line)
            index = int(parsed["i"])
            if 0 <= index < len(batch):
                triples[batch[index].id] = (_norm(parsed.get("s", "")),
                                            _norm(parsed.get("r", "")),
                                            _norm(parsed.get("o", "")))
        except (json.JSONDecodeError, KeyError, ValueError, TypeError, AttributeError):
            # each names one known malformed-line shape: bad JSON; missing "i";
            # non-numeric "i"; non-dict line; non-string field in _norm. All
            # mean "skip this line"; anything else is a real bug and surfaces.
            continue
    return triples


def extract_triples(units: list[MemoryUnit], client, variant: str,
                    batch_size: int = 40, progress: bool = True) -> dict[str, tuple[str, str, str]]:
    _CACHE.mkdir(parents=True, exist_ok=True)
    cache = _CACHE / f"{variant}.{getattr(client, 'model', 'x').replace(':', '_')}.json"
    if cache.exists():
        try:
            raw = json.loads(cache.read_text(encoding="utf-8"))
        except json.JSONDecodeError as err:
            raise RuntimeError(f"corrupt triples cache {cache} ({err}); "
                               f"delete the file to re-extract") from err
        if not isinstance(raw, dict) or not all(
                isinstance(triple, list) and len(triple) == 3
                for triple in raw.values()):
            raise RuntimeError(f"corrupt triples cache {cache} (unexpected "
                               f"shape); delete the file to re-extract")
        return {unit_id: tuple(triple) for unit_id, triple in raw.items()}

    # each triple JSON line is ~30-40 tokens; the default num_predict (32) would
    # truncate a whole batch to ~1 line. Give it room.
    if hasattr(client, "num_predict"):
        client.num_predict = max(getattr(client, "num_predict", 0), batch_size * 45)

    triples: dict[str, tuple[str, str, str]] = {}
    for start in range(0, len(units), batch_size):
        batch = units[start:start + batch_size]
        numbered = "\n".join(f"{index}. {unit.text}" for index, unit in enumerate(batch))
        resp = client.complete(_SYS, f"Facts:\n{numbered}\n\nTriples:")
        triples.update(_parse(resp, batch))
        if progress:
            print(f"    extracted {min(start + batch_size, len(units))}/{len(units)}")
    cache.write_text(json.dumps(triples, ensure_ascii=False), encoding="utf-8")
    return triples


def slot_of(unit: MemoryUnit, triples: dict[str, tuple[str, str, str]]) -> str:
    """(subject, relation) key from the extracted triple; '' if not extracted."""
    triple = triples.get(unit.id)
    return f"{triple[0]}|{triple[1]}" if triple else ""


def resolver_accuracy(examples, triples) -> dict:
    """Of the known conflict pairs (from templated derivation), how often does the
    LLM resolver put the gold and its old sibling in the SAME slot?"""
    correct = total = 0
    for example in examples:
        if example.category != "conflict":
            continue
        slots = example.meta.get("same_slot", [])
        if len(slots) < 2:
            continue
        keys = {slot_of(MemoryUnit(id=f"f{fact_index}", text=""), triples)
                for fact_index in slots}
        keys.discard("")
        total += 1
        if len(keys) == 1:      # all same-slot facts collapsed to one slot
            correct += 1
    return {"conflict_pairs": total, "grouped_correctly": correct,
            "accuracy": correct / total if total else 0.0}
