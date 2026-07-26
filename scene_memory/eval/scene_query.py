"""Scene-query evaluation — does indexing INTO the scene return the CURRENT fact?

Judge-free AND reader-free. For each query we resolve a slot and check whether
the slot's CURRENT unit contains the gold answer (substring). This isolates the
memory substrate: no reader to disambiguate, no top-k ordering — the index
itself must return the up-to-date value.

Head-to-head, on the SAME judge-free basis ("does the single returned fact
contain gold?"):
  - retrieve-top1  : highest-lexical-overlap fact (BM25/grep). On a conflict
                     slot the stale and current facts both match lexically.
  - scene-query    : slot.current — validity resolved structurally.
  - scene+fallback : scene-query, falling back to top-1 when the scene abstains
                     (the practical hybrid).

The conflict subset is the whole point: if scene-query >> top1 there, structural
validity beats lexical ranking at returning what is CURRENTLY true.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..eval.e2e import obj_match, substring_match, substring_match_relaxed
from ..retrieve.base import make as make_retriever
from ..scene.answer import answer_from_scene
from ..scene.query import (
    resolve_query_heuristic,
    resolve_query_llm,
    resolve_query_llm_select,
    resolve_query_merged,
)
from ..scene.scene import Scene
from ..scene.session_facts import extract_session_facts
from ..types import Example, MemoryUnit

_AGG = re.compile(r"\bhow many\b|\bhow much\b|\bnumber of\b|\btotal\b", re.I)

# LongMemEval abstention questions: the GOLD is "not enough information", so a
# correct memory system must abstain — the base metric counts that abstain as a
# miss. `obj_acc_abs` scores it as a hit, reported ALONGSIDE obj_acc (never
# replacing it) to keep every historical number comparable.
_ABSTAIN_GOLD = "the information provided is not enough"

# yes/no question about the user ("Do I…", "Is my…"): the structure can hold
# the premise fact but never the word "yes" — a representation ceiling.
# A wh-word anywhere disqualifies ("Where do I keep…" is not yes/no).
_YESNO_Q = re.compile(
    r"\b(do|does|did|is|are|am|was|were|have|has|had)\s+(i|my|we|our)\b", re.I)
_WH_Q = re.compile(r"\b(what|which|where|when|who|whom|whose|why|how)\b", re.I)

_NEG_OBJ = re.compile(r"\b(no|not|none|never|stopped|quit|haven't|didn't|don't)\b", re.I)


def gold_wants_abstain(gold) -> bool:
    return str(gold or "").strip().lower().startswith(_ABSTAIN_GOLD)


def derive_yesno(query: str, obj: str) -> str | None:
    """EXPLORATORY (dataset-bias caveat: most yes/no golds here are 'Yes', so
    presence->yes exploits the benchmark unless the premise check is real).
    If the query is yes/no-shaped and a slot resolved, derive the polarity from
    the resolved object: negated object -> 'no', else 'yes'. Returns the
    derived answer (with the evidence kept for matching) or None if the query
    is not yes/no-shaped."""
    if _WH_Q.search(query) or not _YESNO_Q.search(query):
        return None
    polarity = "no" if _NEG_OBJ.search(obj or "") else "yes"
    return f"{polarity} ({obj})"


def _kind(query: str) -> str:
    return "count" if _AGG.search(query) else "value"


@dataclass
class SQResult:
    method: str
    n: int
    overall: float          # accuracy: returned fact contains gold
    abstain: float          # fraction with no slot / no retrieval
    by_category: dict       # cat -> {"acc":.., "abstain":.., "n":..}


def _contains(unit: MemoryUnit | None, gold: str, matcher) -> bool:
    return unit is not None and bool(gold) and matcher(unit.text, gold)


def _aggregate(method: str, rows: list[tuple[str, bool, bool]]) -> SQResult:
    cats = sorted({c for c, _, _ in rows})
    by_cat = {}
    for c in cats:
        sub = [(h, a) for cc, h, a in rows if cc == c]
        n = len(sub)
        by_cat[c] = {
            "acc": sum(h for h, _ in sub) / n if n else 0.0,
            "abstain": sum(a for _, a in sub) / n if n else 0.0,
            "n": n,
        }
    n = len(rows)
    return SQResult(
        method=method,
        n=n,
        overall=sum(h for _, h, _ in rows) / n if n else 0.0,
        abstain=sum(a for _, _, a in rows) / n if n else 0.0,
        by_category=by_cat,
    )


def _scene_for(units: list[MemoryUnit], triples: dict, cache: dict) -> Scene:
    key = id(units)                       # MAB shares one pool across questions
    if key not in cache:
        cache[key] = Scene.from_triples(units, triples)
    return cache[key]


def eval_scene_query(examples: list[Example], triples: dict, client=None,
                     matcher=substring_match, fallback_retriever: str | None = None) -> SQResult:
    """Resolve each query to a slot and score the slot's CURRENT unit.

    client=None -> heuristic query resolver (zero-LLM, isolates the index).
    client set  -> LLM query-side extraction with heuristic fallback.
    fallback_retriever -> on abstain, use that retriever's top-1 (the hybrid).
    """
    scenes: dict = {}
    ret = make_retriever(fallback_retriever) if fallback_retriever else None
    method = "scene+fallback" if ret else ("scene-query-llm" if client else "scene-query")
    rows = []
    for ex in examples:
        scene = _scene_for(ex.units, triples, scenes)
        slot = (resolve_query_llm(scene, ex.query, client) if client
                else resolve_query_heuristic(scene, ex.query))
        abstain = slot is None
        cur = slot.current.unit if slot and slot.current else None
        if abstain and ret is not None:
            ranked = ret.retrieve(ex.units, ex.query, 1)
            if ranked:
                cur = {u.id: u for u in ex.units}[ranked[0].unit_id]
                abstain = False           # the hybrid answered via fallback
        rows.append((ex.category, _contains(cur, ex.gold_answer or "", matcher), abstain))
    return _aggregate(method, rows)


@dataclass
class ConvResult:
    method: str
    n: int
    session_acc: float      # returned session contains gold
    obj_acc: float          # extracted current OBJECT matches gold (stricter)
    obj_acc_abs: float      # obj_acc, but a correct abstain (gold says "not
                            # enough info") counts as a hit — side column
    abstain: float
    by_kind: dict           # "count"/"value" -> {"session":.., "obj":.., "abstain":.., "n":..}


def eval_scene_query_conv(examples: list[Example], client, retriever_name: str = "bm25",
                          k: int = 5, matcher=substring_match_relaxed,
                          version: str = "v2", merge_sim: float | None = 0.5,
                          select_client=None, prev_aware: bool = False,
                          yesno: bool = False, strict_select: bool = False,
                          extract_passes: int = 1,
                          progress: bool = True) -> tuple[ConvResult, ConvResult]:
    """Conversational scene-query (reader-free) vs retrieve-top-1, head to head.

    For each question: retrieve top-k SESSIONS, extract user-facts from each
    (query-agnostic, cached), build a multi-slot scene, resolve the query to a
    slot, and take slot.current. Two judge-free scores:
      - session_acc: does the returned session contain the gold answer?
      - obj_acc: does the extracted current OBJECT match gold? (purely
        structural — no reader, no session text — the strongest claim)
    Baseline top1 gets session_acc on the same basis (obj_acc N/A -> session).
    Segmented count vs value ("how many/much" is a count-update).
    """
    ret = make_retriever(retriever_name)
    srows, trows = [], []
    for i, ex in enumerate(examples):
        ranked = ret.retrieve(ex.units, ex.query, k)
        by_id = {u.id: u for u in ex.units}
        top = [by_id[r.unit_id] for r in ranked]
        facts = extract_session_facts(top, client, cache_key=ex.id, version=version,
                                      passes=extract_passes, progress=False)
        scene = Scene.from_multi(top, facts)
        if select_client is not None:                                    # LLM query->slot
            cur = resolve_query_llm_select(scene, ex.query, select_client,
                                           merge_sim=merge_sim if merge_sim else 0.5,
                                           prev_aware=prev_aware,
                                           strict=strict_select)
        elif merge_sim is not None:
            cur = resolve_query_merged(scene, ex.query, merge_sim=merge_sim,
                                       prev_aware=prev_aware)  # SlotValue|None
        else:
            slot = resolve_query_heuristic(scene, ex.query)
            cur = slot.current if slot and slot.current else None
        gold = ex.gold_answer or ""
        obj = cur.obj if cur else ""
        if yesno and cur is not None:
            obj = derive_yesno(ex.query, obj) or obj
        obj_hit = bool(cur) and obj_match(obj, gold)
        srows.append((_kind(ex.query),
                      bool(cur) and matcher(cur.unit.text, gold),
                      obj_hit,
                      cur is None,
                      obj_hit or (cur is None and gold_wants_abstain(gold))))
        t1 = top[0] if top else None
        trows.append((_kind(ex.query), bool(t1) and matcher(t1.text, gold),
                      False, False, False))
        if progress and (i + 1) % 10 == 0:
            print(f"    scene-query-conv {i+1}/{len(examples)}")

    def agg(method, rows):
        kinds = sorted({k for k, *_ in rows})
        by_kind = {}
        for kd in kinds:
            sub = [r[1:] for r in rows if r[0] == kd]
            n = len(sub)
            by_kind[kd] = {"session": sum(s for s, *_ in sub) / n,
                           "obj": sum(o for _, o, *_ in sub) / n,
                           "abstain": sum(a for _, _, a, _ in sub) / n,
                           "obj_abs": sum(b for *_, b in sub) / n, "n": n}
        n = len(rows)
        return ConvResult(method, n,
                          sum(s for _, s, _, _, _ in rows) / n,
                          sum(o for _, _, o, _, _ in rows) / n,
                          sum(b for _, _, _, _, b in rows) / n,
                          sum(a for _, _, _, a, _ in rows) / n, by_kind)

    return agg("scene-query", srows), agg("top1:bm25", trows)


@dataclass
class SlotReaderResult:
    method: str
    n: int
    acc: float              # relaxed match of the GENERATED answer vs gold
    acc_abs: float          # + a correct "unknown" on a gold-abstain question
    abstain: float          # no slot selected, or reader said "unknown"
    by_kind: dict
    avg_words: float        # pool words handed to the micro-reader


def eval_slot_reader(examples: list[Example], extract_client, select_client,
                     read_client, retriever_name: str = "bm25", k: int = 5,
                     version: str = "v4", merge_sim: float = 0.5,
                     strict: bool = True, matcher=substring_match_relaxed,
                     progress: bool = True) -> SlotReaderResult:
    """Micro-reader over the WINNING slot's merged pool (~10-50 words).

    Pipeline: retrieve top-k -> cached extraction -> scene -> LLM slot select
    (strict: an explicit -1 abstains) -> merged pool -> tiny reader GENERATES
    the answer ("unknown" allowed). Judge-free (relaxed substring), NOT
    reader-free — the point is the cost-accuracy spot between pure structure
    and the 550-word scene-reader."""
    from ..scene.answer import answer_from_pool, render_pool
    from ..scene.query import merged_pool, select_slot_llm
    ret = make_retriever(retriever_name)
    rows, words = [], 0
    for i, ex in enumerate(examples):
        ranked = ret.retrieve(ex.units, ex.query, k)
        by_id = {u.id: u for u in ex.units}
        top = [by_id[r.unit_id] for r in ranked]
        facts = extract_session_facts(top, extract_client, cache_key=ex.id,
                                      version=version, progress=False)
        scene = Scene.from_multi(top, facts)
        slot, explicit_none = select_slot_llm(scene, ex.query, select_client)
        if slot is None and not (strict and explicit_none):
            slot = resolve_query_heuristic(scene, ex.query)
        gold = ex.gold_answer or ""
        if slot is None:
            abstained, hit = True, False
        else:
            pool = merged_pool(scene, slot, merge_sim)
            label = f"{slot.subject} | {slot.relation}"
            words += len(render_pool(pool, label).split())
            ans = (answer_from_pool(pool, ex.query, read_client,
                                    label=label) or "").strip()
            abstained = ans.lower().startswith("unknown")
            hit = (not abstained) and matcher(ans, gold)
        rows.append((_kind(ex.query), hit, abstained,
                     hit or (abstained and gold_wants_abstain(gold))))
        if progress and (i + 1) % 10 == 0:
            print(f"    slot-reader {i+1}/{len(examples)}")
    kinds = sorted({k for k, *_ in rows})
    by_kind = {kd: {"acc": sum(h for k, h, _, _ in rows if k == kd)
                    / max(1, sum(1 for k, *_ in rows if k == kd)),
                    "n": sum(1 for k, *_ in rows if k == kd)} for kd in kinds}
    n = len(rows)
    return SlotReaderResult("slot-reader", n,
                            sum(h for _, h, _, _ in rows) / n,
                            sum(b for _, _, _, b in rows) / n,
                            sum(a for _, _, a, _ in rows) / n,
                            by_kind, words / max(1, n))


@dataclass
class NarrowResult:
    method: str
    n: int
    recall: float           # gold contained in SOME returned session
    avg_sessions: float     # how many sessions the funnel returns
    base_recall_k: float    # recall of the full top-k it narrowed from
    by_kind: dict


def eval_scene_narrow(examples: list[Example], extract_client, select_client,
                      retriever_name: str = "bm25", k: int = 5,
                      version: str = "v4", merge_sim: float = 0.5,
                      union_top1: bool = False,
                      matcher=substring_match_relaxed,
                      progress: bool = True) -> NarrowResult:
    """Scene-guided narrowing: instead of ONE session (session_acc) or all
    top-k, return the sessions of the winning slot's merged POOL — for a
    knowledge-update the evidence is exactly the update's mentions (~2
    sessions). Falls back to the full top-k when no slot resolves (the funnel
    must never lose evidence to an abstention)."""
    from ..scene.query import merged_pool, select_slot_llm
    ret = make_retriever(retriever_name)
    rows = []
    for i, ex in enumerate(examples):
        ranked = ret.retrieve(ex.units, ex.query, k)
        by_id = {u.id: u for u in ex.units}
        top = [by_id[r.unit_id] for r in ranked]
        facts = extract_session_facts(top, extract_client, cache_key=ex.id,
                                      version=version, progress=False)
        scene = Scene.from_multi(top, facts)
        slot, _ = select_slot_llm(scene, ex.query, select_client)
        if slot is None:
            slot = resolve_query_heuristic(scene, ex.query)
        gold = ex.gold_answer or ""
        if slot is not None:
            pool = merged_pool(scene, slot, merge_sim)
            by_sess = {v.unit.id: v.unit for v in pool}
            if union_top1 and top and top[0].id not in by_sess:
                by_sess[top[0].id] = top[0]              # hybrid guard: the 3
            sess = list(by_sess.values())                # losses vs top-5 were
        else:                                            # pool-missed evidence
            sess = top                                   # fallback: keep top-k
        hit = any(matcher(u.text, gold) for u in sess)
        base = any(matcher(u.text, gold) for u in top)
        rows.append((_kind(ex.query), hit, len(sess), base))
        if progress and (i + 1) % 10 == 0:
            print(f"    narrow {i+1}/{len(examples)}")
    kinds = sorted({k for k, *_ in rows})
    by_kind = {kd: {"recall": sum(h for k, h, _, _ in rows if k == kd)
                    / max(1, sum(1 for k, *_ in rows if k == kd)),
                    "sessions": sum(s for k, _, s, _ in rows if k == kd)
                    / max(1, sum(1 for k, *_ in rows if k == kd)),
                    "n": sum(1 for k, *_ in rows if k == kd)} for kd in kinds}
    n = len(rows)
    return NarrowResult("scene-narrow", n,
                        sum(h for _, h, _, _ in rows) / n,
                        sum(s for _, _, s, _ in rows) / n,
                        sum(b for _, _, _, b in rows) / n, by_kind)


@dataclass
class RouteResult:
    method: str
    n: int
    acc: float              # mixed basis: structural obj_match / reader relaxed
    by_kind: dict           # count -> structural, value -> scene-reader


def eval_routed(examples: list[Example], extract_client, select_client,
                read_client, retriever_name: str = "bm25", k: int = 5,
                version: str = "v4", merge_sim: float = 0.5,
                prev_aware: bool = True,
                matcher=substring_match_relaxed,
                progress: bool = True) -> RouteResult:
    """The ladder, routed automatically by answer format (Frente 1 finding:
    rungs have complementary strengths): COUNT questions -> structural rung
    (beats the reader there), everything else -> scene-reader (generation pays
    only with whole-scene context). One shared retrieval + extraction; scoring
    is per-rung (obj_match for structural, relaxed substring for generated)."""
    from ..scene.query import merged_pool, pick_from_pool, select_slot_llm
    ret = make_retriever(retriever_name)
    rows = []
    for i, ex in enumerate(examples):
        ranked = ret.retrieve(ex.units, ex.query, k)
        by_id = {u.id: u for u in ex.units}
        top = [by_id[r.unit_id] for r in ranked]
        facts = extract_session_facts(top, extract_client, cache_key=ex.id,
                                      version=version, progress=False)
        scene = Scene.from_multi(top, facts)
        gold = ex.gold_answer or ""
        kind = _kind(ex.query)
        if kind == "count":                              # rung 0: structural
            slot, explicit_none = select_slot_llm(scene, ex.query, select_client)
            if slot is None and not explicit_none:
                slot = resolve_query_heuristic(scene, ex.query)
            cur = (pick_from_pool(merged_pool(scene, slot, merge_sim),
                                  ex.query, prev_aware) if slot else None)
            hit = bool(cur) and obj_match(cur.obj, gold)
        else:                                            # rung 2: scene-reader
            ans = answer_from_scene(scene, ex.query, read_client)
            hit = matcher(ans, gold)
        rows.append((kind, hit))
        if progress and (i + 1) % 10 == 0:
            print(f"    route {i+1}/{len(examples)}")
    kinds = sorted({k for k, _ in rows})
    by_kind = {kd: {"acc": sum(h for k, h in rows if k == kd)
                    / max(1, sum(1 for k, _ in rows if k == kd)),
                    "n": sum(1 for k, _ in rows if k == kd)} for kd in kinds}
    n = len(rows)
    return RouteResult("routed-ladder", n, sum(h for _, h in rows) / n, by_kind)


@dataclass
class ReaderResult:
    method: str
    n: int
    acc: float
    by_kind: dict           # count/value -> {"acc":.., "n":..}
    avg_words: float        # scene size handed to the reader


def eval_scene_reader(examples: list[Example], extract_client, read_client,
                      retriever_name: str = "bm25", k: int = 5, version: str = "v2",
                      matcher=substring_match_relaxed, progress: bool = True) -> ReaderResult:
    """Read the COMPRESSED scene (not the raw sessions) and generate the answer.
    Judge-free (substring match), but NOT reader-free — the point is that reading
    the deconflicted scene beats reading the raw top-k at a fraction of the input."""
    from ..scene.answer import render_scene
    ret = make_retriever(retriever_name)
    rows, words = [], 0
    for i, ex in enumerate(examples):
        ranked = ret.retrieve(ex.units, ex.query, k)
        by_id = {u.id: u for u in ex.units}
        top = [by_id[r.unit_id] for r in ranked]
        facts = extract_session_facts(top, extract_client, cache_key=ex.id,
                                      version=version, progress=False)
        scene = Scene.from_multi(top, facts)
        words += len(render_scene(scene).split())
        ans = answer_from_scene(scene, ex.query, read_client)
        rows.append((_kind(ex.query), matcher(ans, ex.gold_answer or "")))
        if progress and (i + 1) % 10 == 0:
            print(f"    scene-reader {i+1}/{len(examples)}")
    kinds = sorted({k for k, _ in rows})
    by_kind = {kd: {"acc": sum(h for k, h in rows if k == kd) / max(1, sum(1 for k, _ in rows if k == kd)),
                    "n": sum(1 for k, _ in rows if k == kd)} for kd in kinds}
    n = len(rows)
    return ReaderResult("scene-reader", n, sum(h for _, h in rows) / n,
                        by_kind, words / max(1, n))


def eval_retrieve_top1(examples: list[Example], retriever_name: str = "bm25",
                       matcher=substring_match) -> SQResult:
    """Baseline: does the single top-1 retrieved fact contain gold? Same
    judge-free basis as scene-query, so the two are directly comparable."""
    ret = make_retriever(retriever_name)
    rows = []
    for ex in examples:
        ranked = ret.retrieve(ex.units, ex.query, 1)
        cur = {u.id: u for u in ex.units}[ranked[0].unit_id] if ranked else None
        rows.append((ex.category, _contains(cur, ex.gold_answer or "", matcher), False))
    return _aggregate(f"top1:{retriever_name}", rows)
