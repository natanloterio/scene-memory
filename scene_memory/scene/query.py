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
from collections.abc import Callable

from . import canon
from .scene import Scene, Slot, SlotValue

_TOK = re.compile(r"[^\W_]+", re.UNICODE)   # split on _ and - (see canon._TOK)

# question words + first-person carry no slot identity on the query side
_QUERY_STOP = canon._STOP | {
    "how", "many", "much", "what", "which", "where", "when", "who", "whom",
    "whose", "why", "do", "does", "did", "have", "has", "had", "my", "i", "me",
    "mine", "we", "us", "our", "number", "total", "currently", "now", "recent",
    "recently", "last", "get", "got", "so", "far",
}

_Q_SYS = ("Extract the (subject, relation) the question ASKS ABOUT. The relation "
          "is the predicate without the answer. Output ONE JSON object: "
          '{"s":"subject","r":"relation"}. No other text.')


def _content_tokens(text: str) -> set[str]:
    return {token for token in _TOK.findall(text.lower()) if token not in canon._STOP}


def _query_tokens(query: str) -> set[str]:
    return {token for token in _TOK.findall(query.lower()) if token not in _QUERY_STOP}


# recency sentinel: a slot without a current value loses any tie-break on ts
_TS_NO_CURRENT = -1

# light suffix stemmer for relation<->query matching ONLY (slot keys stay
# unstemmed): "citizenship"->"citizen", "works"/"worked"->"work". Longest
# suffix first; the stemmed root keeps >= 3 chars so "died" stays "died".
_STEM_SUFFIXES = ("ship", "ing", "ed", "es", "s")
_STEM_MIN_ROOT = 3


def _stem(token: str) -> str:
    for suffix in _STEM_SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= _STEM_MIN_ROOT:
            return token[: len(token) - len(suffix)]
    return token


def _stemmed(tokens: set[str] | frozenset[str]) -> set[str]:
    return {_stem(token) for token in tokens}


def relation_signal(slot: Slot, query: str) -> bool:
    """True when the slot's relation shares at least one (stemmed) content
    token with the query. False = the blind regime: the slot matched on
    subject alone, with zero evidence the RELATION is what the query asks —
    the regime where recency tie-breaks pick parasitic slots (§palheiros)."""
    return bool(_stemmed(canon.canon_relation(slot.relation))
                & _stemmed(_query_tokens(query)))


def _slot_match_score(slot: Slot, query_tokens: set[str], min_overlap: int,
                      filters: dict[str, any] | None = None) -> tuple | None:
    """Score `slot` against the query token set, or None if it doesn't qualify.

    Two gates: a NAMED (non-"user") subject must be FULLY in the query
    (disambiguates many same-relation slots) — no overlap required; a "user"
    slot needs a relation signal (`overlap >= min_overlap`). The score tuple
    prefers a named-subject match, then (stemmed) relation overlap, then
    SUBJECT SPECIFICITY (more matched subject tokens beats fewer — "c. s.
    forester" over "c#"), and only then recency: the bare-ts tie-break was the
    measured stable-question killer in dense pools (§palheiros).

    Optional filters can be applied during scoring to prune slots early.
    """
    # Apply metadata filters during traversal
    if filters and not _matches_filters(slot, filters):
        return None

    relation_tokens = canon.canon_relation(slot.relation)
    overlap = len(_stemmed(relation_tokens) & _stemmed(query_tokens))
    subject_tokens = _content_tokens(canon.canon_subject(slot.subject)) - {"user"}
    named = bool(subject_tokens)
    specificity = 0
    if named:
        # gate on the subject's QUERY-VISIBLE tokens: _QUERY_STOP strips
        # first-person "i" from the query, which used to disqualify
        # roman-numeral subjects ("john paul i") even with a perfect index
        gate_tokens = subject_tokens - _QUERY_STOP
        if not gate_tokens or not gate_tokens <= query_tokens:
            return None
        specificity = len(gate_tokens)
    elif overlap < min_overlap:
        return None
    current_value = slot.current
    return (named, overlap, overlap / max(1, len(relation_tokens)), specificity,
            current_value.unit.ts if current_value else _TS_NO_CURRENT)


def _matches_filters(slot: Slot, filters: dict[str, any]) -> bool:
    """Check if a slot matches the given filters.

    Filters are applied to slot metadata during traversal to prune irrelevant paths early.
    """
    for key, value in filters.items():
        if key in slot.metadata:
            slot_value = slot.metadata[key]
            # Handle different filter types
            if isinstance(value, set):
                # Set membership filter
                if slot_value not in value:
                    return False
            elif isinstance(value, (list, tuple)):
                # List containment filter
                if slot_value not in value:
                    return False
            else:
                # Direct equality filter
                if slot_value != value:
                    return False
        else:
            # Filter key not present in slot metadata
            return False
    return True


def matching_slots(scene: Scene, query: str, min_overlap: int = 1,
                   filters: dict[str, any] | None = None) -> list[Slot]:
    """TODOS os slots cuja relação casa a pergunta, não só o melhor.

    A resolução devolve um slot só. Quando a pergunta casa mais de um, a
    resposta cobre apenas parte do que foi perguntado — "qual é meu nome
    completo?" casa `user|name` e `user|sobrenome` e responde um deles. Isto
    existe para que o chamador possa DIZER isso, em vez de entregar uma resposta
    parcial com cara de completa.

    Determinístico e sem LLM: é o mesmo escore de sobreposição de tokens que o
    resolvedor heurístico usa para ranquear.

    Optional filters can be applied to prune slots during matching.
    """
    query_token_set = _query_tokens(query)
    if not query_token_set:
        return []
    return [slot for slot in scene.slots.values()
            if _slot_match_score(slot, query_token_set, min_overlap, filters) is not None]


def resolve_query_heuristic(scene: Scene, query: str, min_overlap: int = 1,
                            filters: dict[str, any] | None = None) -> Slot | None:
    """Match the query to a slot by RELATION-token overlap against the raw query.

    The slot subject is often "user" (first person), which never appears
    literally in the question — so we key on relation-token overlap, not subject
    presence. A NAMED (non-"user") subject, though, must be mentioned in the
    query (so "Where did Rachel move" won't hijack a "user" slot). Rank by
    (overlap count, overlap fraction of the relation, recency). None if nothing
    clears `min_overlap` — abstain, never a silent wrong slot.

    Optional filters can be applied during resolution to prune slots early.
    """
    query_token_set = _query_tokens(query)
    if not query_token_set:
        return None
    best: Slot | None = None
    best_score: tuple | None = None
    for slot in scene.slots.values():
        score = _slot_match_score(slot, query_token_set, min_overlap, filters)
        if score is None:
            continue
        # strict > : ties keep the FIRST slot in scene.slots insertion order
        if best_score is None or score > best_score:
            best_score, best = score, slot
    return best


def _relation_sim(a: frozenset, b: frozenset) -> float:
    return len(a & b) / len(a | b) if (a and b) else 0.0


# previous-state questions want the SUPERSEDED value, not the current one
# ("what was my previous best…", "…before I updated my goal"). Kept tight:
# "last"/"recent" stay out (they usually mean the current value).
_PREV_RE = re.compile(
    r"\b(previous(ly)?|former(ly)?|prior|originally|initially|used to)\b"
    r"|\bat first\b|\bbefore\b", re.IGNORECASE)


def wants_previous(query: str) -> bool:
    return bool(_PREV_RE.search(query))


# co-temporal enumeration separator: distinct same-ts objects are FACTS OF THE
# SAME SESSION (an enumeration, or two extractor labels for one fact), joined —
# not superseded, since supersession requires the passage of time (ts strictly
# greater). Insertion order between sibling slots carries no temporal signal.
_COTEMPORAL_SEP = "; "


def _coalesce_group(group: list[SlotValue]) -> SlotValue:
    """One composite SlotValue for a same-ts group: distinct objects joined in
    mention order; the LAST mention's unit is kept (the same unit the old
    pool[-1] pick surfaced). A single-object group passes through unchanged."""
    distinct_objs = list(dict.fromkeys(value.obj for value in group))
    if len(distinct_objs) == 1 and len(group) == 1:
        return group[-1]
    # `core` acompanha: sem ele o valor sintetizado perde o núcleo e um
    # consumidor exibe a concatenação dos valores ENRIQUECIDOS. `obj` fica
    # byte-idêntico — o matcher não vê diferença.
    return SlotValue(obj=_COTEMPORAL_SEP.join(distinct_objs),
                     unit=group[-1].unit,
                     core=_COTEMPORAL_SEP.join(
                         dict.fromkeys(value.display for value in group)))


def _coalesce_cotemporal(pool: list[SlotValue]) -> list[SlotValue]:
    """Collapse each run of equal-ts values in a CHRONOLOGICALLY SORTED pool
    into one composite SlotValue (see `_coalesce_group`). Returns a NEW list —
    the slots' own value lists are never mutated."""
    groups: list[list[SlotValue]] = []
    for value in pool:
        if groups and groups[-1][-1].unit.ts == value.unit.ts:
            groups[-1] = groups[-1] + [value]   # new list — no shared mutation
        else:
            groups.append([value])
    return [_coalesce_group(group) for group in groups]


# lexical-disjunction enumeration (extends the co-temporal rule): supersession
# is a REVISION of the same attribute, and revisions share lexicon — the
# referent reappears (title, place, target count). Two LONG phrases (both with
# >= _ENUM_MIN_CONTENT_TOKENS stemmed content tokens) whose token Jaccard is
# below _ENUM_MAX_JACCARD describe DISTINCT facts the extractor co-labeled in
# a generic bucket ("experience past") — recency between them is session
# noise, not an update. Two guards keep genuine supersession intact:
#   - length: short objects ("three" -> "four") are scalar updates;
#   - bare proper noun: when a value is a bare entity name (every alphabetic
#     content token capitalized, e.g. "George W. Bush"), the value IS the
#     referent — swapping referents is the canonical revision, with zero
#     expected lexical overlap, so the disjunction signal is void there.
_ENUM_MIN_CONTENT_TOKENS = 3
_ENUM_MAX_JACCARD = 0.25


def _stemmed_content_tokens(text: str) -> set[str]:
    return _stemmed(_content_tokens(text))


def _token_jaccard(tokens_a: set[str], tokens_b: set[str]) -> float:
    union = tokens_a | tokens_b
    return len(tokens_a & tokens_b) / len(union) if union else 1.0


def _is_bare_entity_name(obj: str) -> bool:
    """True when every alphabetic content token is capitalized — a bare
    proper-noun phrase ("Princess Alice, Duchess of Gloucester"), i.e. the
    value is itself a referent, not a description that mentions one."""
    alphabetic = [token for token in _TOK.findall(obj)
                  if token[0].isalpha() and token.lower() not in canon._STOP]
    return bool(alphabetic) and all(token[0].isupper() for token in alphabetic)


def _is_disjoint_phrase_pair(obj_a: str, obj_b: str) -> bool:
    tokens_a = _stemmed_content_tokens(obj_a)
    tokens_b = _stemmed_content_tokens(obj_b)
    if min(len(tokens_a), len(tokens_b)) < _ENUM_MIN_CONTENT_TOKENS:
        return False
    if _is_bare_entity_name(obj_a) or _is_bare_entity_name(obj_b):
        return False
    return _token_jaccard(tokens_a, tokens_b) < _ENUM_MAX_JACCARD


def _fold_older_into_current(pool: list[SlotValue],
                             enumerates: Callable[[str, str], bool],
                             ) -> list[SlotValue]:
    """Fold every OLDER value that `enumerates(older_obj, current_obj)` accepts
    into the current composite ('; ', chronological order preserved). Older
    values it rejects (genuine revisions) stay superseded, in place, so
    prev-aware picks still see them. Returns a NEW list."""
    if len(pool) < 2:
        return pool
    current = pool[-1]
    enumerated: list[SlotValue] = []
    superseded: list[SlotValue] = []
    for older in pool[:-1]:
        target = enumerated if enumerates(older.obj, current.obj) else superseded
        target.append(older)
    if not enumerated:
        return pool
    distinct_objs = list(dict.fromkeys(
        [value.obj for value in enumerated] + [current.obj]))
    composite = SlotValue(obj=_COTEMPORAL_SEP.join(distinct_objs),
                          unit=current.unit,
                          core=_COTEMPORAL_SEP.join(dict.fromkeys(
                              [value.display for value in enumerated] + [current.display])))
    return superseded + [composite]


def _coalesce_disjoint(pool: list[SlotValue]) -> list[SlotValue]:
    """Older values lexically disjoint from the current one are enumeration,
    not supersession (see `_is_disjoint_phrase_pair`)."""
    return _fold_older_into_current(pool, _is_disjoint_phrase_pair)


# measure enumeration (third granularity of the same principle): a scalar
# REVISION restates the same measurement ("worn 4 times" -> "worn 6 times this
# month"), so its non-numeric context is identical or nested. Two values whose
# numbers differ AND whose non-numeric contexts each carry a qualifier the other
# lacks ("25 km on the trail loop" vs "10 km on the track") are two DISTINCT
# measurements the extractor filed under one generic label — they coexist.
def _numeric_tokens(tokens: set[str]) -> set[str]:
    return {token for token in tokens if any(char.isdigit() for char in token)}


def _are_distinct_measures(obj_a: str, obj_b: str) -> bool:
    tokens_a = _stemmed_content_tokens(obj_a)
    tokens_b = _stemmed_content_tokens(obj_b)
    numbers_a, numbers_b = _numeric_tokens(tokens_a), _numeric_tokens(tokens_b)
    if not numbers_a or not numbers_b or numbers_a == numbers_b:
        return False
    context_a, context_b = tokens_a - numbers_a, tokens_b - numbers_b
    if not context_a or not context_b:
        return False
    return not (context_a <= context_b or context_b <= context_a)


def _coalesce_measures(pool: list[SlotValue]) -> list[SlotValue]:
    return _fold_older_into_current(pool, _are_distinct_measures)


# co-temporal sibling (second granularity): a slot the Jaccard gate rejects is
# still the SAME act of speech when it speaks at the same ts — the definition of
# enumeration already used by `_coalesce_cotemporal`. Restricted to a SPEAKER
# subject: there the relation is a label the extractor invented for an utterance,
# so two labels of one turn are one fact split in two. For a NAMED referent the
# relation IS the attribute's identity, and two attributes of one entity are two
# facts — the guard that keeps the conflict floor intact.
_SPEAKER_SUBJECTS = frozenset({"user", "assistant"})


def _headed(value: SlotValue) -> SlotValue:
    """The value reduced to its head (what precedes the first '; ') — a weak
    sibling contributes its core, not the repairs appended to it."""
    head = value.obj.split(_COTEMPORAL_SEP)[0]
    return value if head == value.obj else SlotValue(obj=head, unit=value.unit, core=head)


def _sibling_values(slot: Slot, best_relation: frozenset, best_subject: str,
                    best_timestamps: set[int], merge_sim: float) -> list[SlotValue]:
    """What a same-subject sibling contributes to the pool: all of its values
    when the relation Jaccard clears `merge_sim`; otherwise, for a speaker
    subject sharing at least one relation token, its CO-TEMPORAL values by
    their head; nothing otherwise."""
    relation = canon.canon_relation(slot.relation)
    if _relation_sim(relation, best_relation) >= merge_sim:
        return list(slot.values)
    if best_subject not in _SPEAKER_SUBJECTS or not relation & best_relation:
        return []
    return [_headed(value) for value in slot.values
            if value.unit.ts in best_timestamps]


def merged_pool(scene: Scene, best: Slot, merge_sim: float) -> list[SlotValue]:
    """The §2e merge, as a POOL: values of `best` + what its sibling slots
    contribute (same canonical subject — see `_sibling_values`), chronological.
    Same-ts values are CO-TEMPORAL and coalesce into one composite value
    (see `_coalesce_cotemporal`) — a tie on ts is an enumeration, not a
    supersession. Exposed so the slot-reader and the session-narrowing funnel
    can see the full history, not just the resolved value."""
    best_relation = canon.canon_relation(best.relation)
    best_subject = canon.canon_subject(best.subject)
    best_timestamps = {value.unit.ts for value in best.values}
    pool = list(best.values)
    for slot in scene.slots.values():
        if slot is best or canon.canon_subject(slot.subject) != best_subject:
            continue
        pool.extend(_sibling_values(slot, best_relation, best_subject,
                                    best_timestamps, merge_sim))
    chronological = sorted(pool, key=lambda value: value.unit.ts)  # stable:
    cotemporal = _coalesce_cotemporal(chronological)  # same-ts keeps order
    enumerated = _coalesce_disjoint(cotemporal)  # disjoint long phrases enumerate
    return _coalesce_measures(enumerated)  # distinct measurements coexist

def pick_from_pool(pool: list[SlotValue], query: str = "",
                   prev_aware: bool = False) -> SlotValue | None:
    """Newest value of the pool; on a previous-state question (prev_aware) the
    newest value whose object DIFFERS from the current one — the superseded
    state the question asks for. Falls back to newest when there is no
    distinct older value."""
    if not pool:
        return None
    newest = pool[-1]
    if prev_aware and query and wants_previous(query):
        older = [value for value in pool if value.obj != newest.obj]
        if older:
            return older[-1]
    return newest


def _merge_around(scene: Scene, best: Slot, merge_sim: float,
                  prev_aware: bool = False, query: str = "") -> SlotValue | None:
    return pick_from_pool(merged_pool(scene, best, merge_sim), query, prev_aware)


_SEL_SYS = ("You match a question to ONE fact-slot from a numbered menu. Each slot is "
            "'subject | attribute'. Pick the number whose attribute the question is "
            "asking about. Reply with ONLY that number, or -1 if none fits.")


def select_slot_llm(scene: Scene, query: str, client,
                    candidates: list[Slot] | None = None) -> tuple[Slot | None, bool]:
    """LLM picks a slot from the (subject | relation) menu. Returns
    (slot, explicit_none): explicit_none=True means the model ANSWERED -1
    ("none fits") — a calibrated abstention, distinct from a parse failure.

    candidates=None keeps the original global menu (single-hop path unchanged);
    a restricted list (e.g. scene.by_subject[entity] during multi-hop traversal)
    keeps the menu O(fan-out) instead of O(scene) — the only shape that scales
    to the 262k row without truncation."""
    if candidates is None:
        candidates = list(scene.slots.values())
    candidates = [slot for slot in candidates if slot.current]
    if not candidates:
        return None, False
    menu = "\n".join(f"{index}: {slot.subject} | {slot.relation}"
                     for index, slot in enumerate(candidates))
    resp = client.complete(_SEL_SYS, f"Question: {query}\n\nSlots:\n{menu}\n\nNumber:")
    match = re.search(r"-?\d+", resp or "")
    if match:
        choice = int(match.group())
        if choice == -1:
            return None, True
        if 0 <= choice < len(candidates):
            return candidates[choice], False
    return None, False


def resolve_query_llm_select(scene: Scene, query: str, client,
                             merge_sim: float = 0.5,
                             prev_aware: bool = False,
                             strict: bool = False) -> SlotValue | None:
    """LLM picks the slot from a menu of (subject | relation); the §2e sibling
    merge then resolves recency around it. Extraction stays as-is — only the
    query->slot step uses `client`. Falls back to the heuristic-merged result on
    an invalid/none pick, so the model can only help, never regress to abstain.

    strict: honor the model's explicit -1 as an ABSTENTION (None) instead of
    falling back — the calibrated-abstention path (gold-abstain questions want
    exactly this; trade-off: fallback hits on other questions are given up)."""
    slot, explicit_none = select_slot_llm(scene, query, client)
    if slot is not None:
        return _merge_around(scene, slot, merge_sim,
                             prev_aware=prev_aware, query=query)
    if strict and explicit_none:
        return None
    return resolve_query_merged(scene, query, merge_sim=merge_sim,
                                prev_aware=prev_aware)


def resolve_query_merged(scene: Scene, query: str, merge_sim: float = 0.5,
                         min_overlap: int = 1,
                         prev_aware: bool = False) -> SlotValue | None:
    """Query-time slot merge (the fix for the §2d resolution loss).

    The recall-leaning extractor phrases one real attribute several ways, so an
    update lands in split slots ("...times worn"->four vs "new black converse
    worn"->six) and the winner holds the STALE value. Instead of merging slots
    globally (which would destroy the conflict structure), we scope the merge to
    the QUERY: take the heuristic winner, pool the values of its SIBLING slots
    (same canonical subject, relation-token Jaccard >= merge_sim), and return the
    NEWEST value across the pool. Siblings are variants of the same relation, not
    just query-relevant slots, so "bikes owned" won't absorb "road bike miles".

    Returns the resolved SlotValue (.obj, .unit) or None on abstain.
    """
    best = resolve_query_heuristic(scene, query, min_overlap)
    if best is None:
        return None
    return _merge_around(scene, best, merge_sim,
                         prev_aware=prev_aware, query=query)


def _extract_query_slot(query: str, client) -> tuple[str, str] | None:
    resp = client.complete(_Q_SYS, f"Question: {query}\n(subject, relation):")
    for line in resp.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            parsed = json.loads(line)
            return str(parsed.get("s", "")).strip(), str(parsed.get("r", "")).strip()
        except (json.JSONDecodeError, AttributeError):
            # bad JSON, or a non-dict line (.get on it) — skip; real bugs surface
            continue
    return None


def resolve_query_llm(scene: Scene, query: str, client) -> Slot | None:
    """Exact slot lookup from an LLM-extracted (subject, relation); heuristic
    fallback on extraction miss or unknown slot."""
    subject_relation = _extract_query_slot(query, client)
    if subject_relation and subject_relation[0]:
        slot = scene.slots.get(canon.slot_key(subject_relation[0], subject_relation[1]))
        if slot is not None:
            return slot
    return resolve_query_heuristic(scene, query)
