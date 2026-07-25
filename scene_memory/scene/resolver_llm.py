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


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _parse(resp: str, batch: list[MemoryUnit]) -> dict[str, tuple[str, str, str]]:
    out = {}
    for line in resp.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            d = json.loads(line)
            i = int(d["i"])
            if 0 <= i < len(batch):
                out[batch[i].id] = (_norm(d.get("s", "")), _norm(d.get("r", "")), _norm(d.get("o", "")))
        except Exception:
            continue
    return out


def extract_triples(units: list[MemoryUnit], client, variant: str,
                    batch_size: int = 40, progress: bool = True) -> dict[str, tuple[str, str, str]]:
    _CACHE.mkdir(parents=True, exist_ok=True)
    cache = _CACHE / f"{variant}.{getattr(client, 'model', 'x').replace(':', '_')}.json"
    if cache.exists():
        raw = json.loads(cache.read_text(encoding="utf-8"))
        return {k: tuple(v) for k, v in raw.items()}

    # each triple JSON line is ~30-40 tokens; the default num_predict (32) would
    # truncate a whole batch to ~1 line. Give it room.
    if hasattr(client, "num_predict"):
        client.num_predict = max(getattr(client, "num_predict", 0), batch_size * 45)

    triples: dict[str, tuple[str, str, str]] = {}
    for start in range(0, len(units), batch_size):
        batch = units[start:start + batch_size]
        numbered = "\n".join(f"{i}. {u.text}" for i, u in enumerate(batch))
        resp = client.complete(_SYS, f"Facts:\n{numbered}\n\nTriples:")
        triples.update(_parse(resp, batch))
        if progress:
            print(f"    extracted {min(start + batch_size, len(units))}/{len(units)}")
    cache.write_text(json.dumps(triples, ensure_ascii=False), encoding="utf-8")
    return triples


def slot_of(unit: MemoryUnit, triples: dict[str, tuple[str, str, str]]) -> str:
    """(subject, relation) key from the extracted triple; '' if not extracted."""
    t = triples.get(unit.id)
    return f"{t[0]}|{t[1]}" if t else ""


def resolver_accuracy(examples, triples) -> dict:
    """Of the known conflict pairs (from templated derivation), how often does the
    LLM resolver put the gold and its old sibling in the SAME slot?"""
    ok = total = 0
    for ex in examples:
        if ex.category != "conflict":
            continue
        slots = ex.meta.get("same_slot", [])
        if len(slots) < 2:
            continue
        keys = {slot_of(MemoryUnit(id=f"f{i}", text=""), triples) for i in slots}
        keys.discard("")
        total += 1
        if len(keys) == 1:      # all same-slot facts collapsed to one slot
            ok += 1
    return {"conflict_pairs": total, "grouped_correctly": ok,
            "accuracy": ok / total if total else 0.0}
