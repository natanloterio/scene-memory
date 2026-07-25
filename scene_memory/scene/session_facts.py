"""Extract user-facts from CONVERSATIONAL sessions (Stage 2, non-templated).

Unlike the templated MAB fact ("N. subject relation of object"), a LongMemEval
session is a rambly multi-turn chat where the salient fact is one "by the way"
turn buried in an off-topic conversation. We extract, query-agnostically, the
facts the USER asserts about themselves/their world — especially quantities and
statuses that might be updated later ("I've tried four Korean restaurants",
"I've spent 10-12 hours"). Each session yields SEVERAL triples, so it feeds
`Scene.from_multi`.

Extraction is per-session (sessions are ~2.5k tokens, not batchable like short
facts) and cached by unit id. This is the query-side "gate" made real: it can
err, and when it does the slot won't match — measured downstream.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..types import MemoryUnit

_CACHE = Path(__file__).resolve().parents[2] / "data" / "session_facts"

# v1: precision-leaning (salient facts). v2: recall-leaning — the answer to a
# knowledge-update question is often a buried "by the way" aside, and the update
# (three -> four) needs BOTH mentions captured, so we extract exhaustively.
_SYS_V1 = (
    "You read ONE user-assistant conversation. Extract the facts the USER states "
    "about THEMSELVES or their world — prioritize quantities, counts, durations, "
    "amounts, and statuses that could be asked about later (e.g. 'how many X', "
    "'what is my current Y'). Use 'user' as the subject for the user themselves. "
    "The relation is the attribute WITHOUT its value; the object is the value "
    '(keep numbers/units verbatim). Output ONE JSON object per line: '
    '{"s":"user","r":"korean restaurants tried","o":"four"}. Only facts actually '
    "stated. No commentary, no other text."
)
_SYS_V2 = (
    "You extract EVERY fact the user states about themselves or people/things in "
    "their life, from this conversation. Be EXHAUSTIVE — include brief asides "
    "('by the way…'), personal details, quantities, counts, durations, amounts, "
    "dates, days, places, names, and current statuses, even if off the main topic. "
    "For each: subject ('user' for the user themselves, else the named person or "
    "thing), relation (the attribute WITHOUT its value), object (the value copied "
    "VERBATIM with the user's units/words). One JSON object per line: "
    '{"s":"user","r":"bikes owned","o":"four"}. Only stated facts. No other text.'
)
_PROMPTS = {"v1": (_SYS_V1, 512), "v2": (_SYS_V2, 900)}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _parse(resp: str) -> list[tuple[str, str, str]]:
    out = []
    for line in resp.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            d = json.loads(line)
            s, r, o = _norm(d.get("s", "")), _norm(d.get("r", "")), _norm(d.get("o", ""))
            if r and o:
                out.append((s or "user", r, o))
        except Exception:
            continue
    return out


def extract_session_facts(units: list[MemoryUnit], client, cache_key: str,
                          version: str = "v2",
                          progress: bool = True) -> dict[str, list[tuple[str, str, str]]]:
    """unit.id -> list of (subject, relation, object). Cached per (cache_key,
    version, model). version 'v2' is recall-leaning (default)."""
    _CACHE.mkdir(parents=True, exist_ok=True)
    sys_prompt, budget = _PROMPTS[version]
    model = getattr(client, "model", "x").replace(":", "_")
    cache = _CACHE / f"{cache_key}.{version}.{model}.json"
    if cache.exists():
        raw = json.loads(cache.read_text(encoding="utf-8"))
        return {k: [tuple(t) for t in v] for k, v in raw.items()}

    if hasattr(client, "num_predict"):
        client.num_predict = max(getattr(client, "num_predict", 0), budget)

    facts: dict[str, list] = {}
    for i, u in enumerate(units):
        resp = client.complete(sys_prompt, f"Conversation:\n{u.text}\n\nFacts:")
        facts[u.id] = _parse(resp)
        if progress and (i + 1) % 25 == 0:
            print(f"    session-facts {i+1}/{len(units)}")
    cache.write_text(json.dumps(facts, ensure_ascii=False), encoding="utf-8")
    return facts
