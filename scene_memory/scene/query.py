"""Scene QUERY — the read path that indexes INTO the scene (Stage 2 core).

The write side (`Scene.from_triples`) organizes facts into slots keyed by
canonical (subject, relation). The read side, until now, was only a POST-FILTER
on a BM25 top-k (`resolve_latest` over retrieved units). This module makes the
scene the PRIMARY index: a query is mapped to a slot and the slot's CURRENT
value is returned directly — validity resolved at the index, not handed to a
reader to disambiguate.

resolve_query_heuristic(scene, query) -> Slot | None
    Zero-LLM. Find slots whose SUBJECT is named in the query, rank by
    relation-token overlap. Isolates whether the INDEX works, independent of an
    extractor. Returns None = abstain (no slot matched) — scored as a miss,
    never a silent wrong answer (no-silent-caps: an abstain is reported).

resolve_query_llm(scene, query, client) -> Slot | None
    Extract (subject, relation) from the QUESTION with the same resolver used on
    the write side, exact-lookup the canonical slot; fall back to the heuristic
    on a miss. Tests the full pipeline (the query-side "gate").
"""
from __future__ import annotations

import json
import re

from . import canon
from .scene import Scene, Slot

_TOK = re.compile(r"\w+", re.UNICODE)

_Q_SYS = ("Extract the (subject, relation) the question ASKS ABOUT. The relation "
          "is the predicate without the answer. Output ONE JSON object: "
          '{"s":"subject","r":"relation"}. No other text.')


def _content_tokens(text: str) -> set[str]:
    return {t for t in _TOK.findall(text.lower()) if t not in canon._STOP}


def resolve_query_heuristic(scene: Scene, query: str) -> Slot | None:
    """Slot whose subject is named in the query, best relation-token overlap.

    Subject match is strict (all subject tokens present in the query); among
    subject-matching slots, rank by (relation overlap, subject specificity,
    recency of the current value). None if no subject matches — abstain.
    """
    q = _content_tokens(query)
    if not q:
        return None
    best: Slot | None = None
    best_score: tuple | None = None
    for slot in scene.slots.values():
        subj_tok = _content_tokens(slot.subject) if slot.subject else set()
        if not subj_tok or not subj_tok <= q:
            continue                       # subject must be named in the query
        rel_overlap = len(canon.canon_relation(slot.relation) & q)
        cur = slot.current
        score = (rel_overlap, len(subj_tok), cur.unit.ts if cur else -1)
        if best_score is None or score > best_score:
            best_score, best = score, slot
    return best


def _extract_query_slot(query: str, client) -> tuple[str, str] | None:
    resp = client.complete(_Q_SYS, f"Question: {query}\n(subject, relation):")
    for line in resp.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            d = json.loads(line)
            return str(d.get("s", "")).strip(), str(d.get("r", "")).strip()
        except Exception:
            continue
    return None


def resolve_query_llm(scene: Scene, query: str, client) -> Slot | None:
    """Exact slot lookup from an LLM-extracted (subject, relation); heuristic
    fallback on extraction miss or unknown slot."""
    sr = _extract_query_slot(query, client)
    if sr and sr[0]:
        slot = scene.slots.get(canon.slot_key(sr[0], sr[1]))
        if slot is not None:
            return slot
    return resolve_query_heuristic(scene, query)
