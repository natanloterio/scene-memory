"""Smoke + correctness tests. Run with `python3 tests/test_core.py` or pytest."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory import datasets, retrieve  # noqa: E402
from scene_memory.harness import evaluate  # noqa: E402
from scene_memory.metrics.recall import mrr, recall_at_k  # noqa: E402


def test_recall_at_k():
    assert recall_at_k(["a", "b", "c"], ["c"], 3) == 1.0
    assert recall_at_k(["a", "b", "c"], ["c"], 2) == 0.0
    assert recall_at_k(["a", "b"], [], 2) == 0.0
    assert recall_at_k([], ["a"], 5) == 0.0


def test_mrr():
    assert mrr(["a", "b", "c"], ["b"]) == 0.5
    assert mrr(["a", "b", "c"], ["a"]) == 1.0
    assert mrr(["a", "b"], ["z"]) == 0.0


def test_datasets_registered():
    assert "probe" in datasets.available()
    exs = datasets.load("probe")
    assert len(exs) == 12
    for ex in exs:
        assert ex.gold_unit_ids, f"{ex.id} has no gold"
        gold_ids = {u.id for u in ex.units}
        assert all(g in gold_ids for g in ex.gold_unit_ids), f"{ex.id} gold id not in units"


def test_retrievers_registered_and_run():
    for name in ["bm25", "grep", "vector", "scene_stub"]:
        r = retrieve.make(name)
        rep = evaluate(datasets.load("probe"), r, "probe", ks=(1, 3, 5))
        assert rep.n == 12
        for k in (1, 3, 5):
            assert 0.0 <= rep.overall[f"recall@{k}"] <= 1.0
        # recall is monotonic non-decreasing in k
        assert rep.overall["recall@1"] <= rep.overall["recall@3"] <= rep.overall["recall@5"]


def test_stable_category_is_easy():
    # facts stated once (no update) must be trivially retrievable at rank 1
    rep = evaluate(datasets.load("probe"), retrieve.make("bm25"), "probe", ks=(1,))
    assert rep.by_category["stable"]["recall@1"] == 1.0


def test_candidate_baseline_equals_bm25():
    # w_r=w_e=0 must reduce exactly to plain BM25 (baseline is a point in the space)
    from scene_memory.retrieve.candidate import Candidate
    exs = datasets.load("probe")
    base = evaluate(exs, Candidate(lexical="bm25", w_r=0.0, w_e=0.0), "probe", ks=(1, 3, 5))
    bm25 = evaluate(exs, retrieve.make("bm25"), "probe", ks=(1, 3, 5))
    for k in (1, 3, 5):
        assert abs(base.overall[f"recall@{k}"] - bm25.overall[f"recall@{k}"]) < 1e-9


def test_search_and_crossval_run():
    from scene_memory.search.loop import crossval_loo, search
    res = search(dataset="probe", target="update", guard="stable", k=1,
                 bootstrap=200, seed=0, verbose=False)
    assert res.baseline_obj >= 0.0
    assert len(res.trials) == 36
    cv = crossval_loo(dataset="probe", target="update", guard="stable", k=1,
                      bootstrap=200, seed=0, verbose=False)
    assert cv["n_heldout"] == 10
    assert 0.0 <= cv["selected_heldout"] <= 1.0
    # held-out selection must not beat in-sample optimism (sanity: selection bias direction)
    assert cv["selected_heldout"] <= (res.winner.obj if res.winner else res.best_within_noise.obj) + 1e-9


def test_resolve_latest_keeps_newest_per_slot():
    from scene_memory.eval.e2e import resolve_latest, slot_key, substring_match
    from scene_memory.types import MemoryUnit
    units = [
        MemoryUnit(id="a", text="goaltender is associated with the sport of ice hockey.", ts=10),
        MemoryUnit(id="b", text="goaltender is associated with the sport of pesäpallo.", ts=99),
        MemoryUnit(id="c", text="rugby union was created in the country of India.", ts=5),
    ]
    # same slot for a & b, different for c
    assert slot_key(units[0].text) == slot_key(units[1].text)
    assert slot_key(units[0].text) != slot_key(units[2].text)
    kept = resolve_latest(units)
    ids = {u.id for u in kept}
    assert ids == {"b", "c"}          # older 'a' dropped, newest 'b' survives
    assert substring_match("The answer is pesäpallo.", "pesäpallo")
    assert not substring_match("ice hockey", "pesäpallo")


def test_scene_canonicalizes_and_resolves():
    from scene_memory.scene.scene import Scene
    from scene_memory.types import MemoryUnit
    units = [
        MemoryUnit(id="a", text="goaltender is associated with the sport of ice hockey.", ts=1),
        MemoryUnit(id="b", text="goaltender is associated with the sport of pesäpallo.", ts=9),
        MemoryUnit(id="c", text="rugby union was created in the country of India.", ts=3),
    ]
    triples = {
        "a": ("goaltender", "is associated with the sport of", "ice hockey"),
        "b": ("goaltender", "associated with the sport of", "pesäpallo"),  # paraphrased relation
        "c": ("rugby union", "was created in the country of", "India"),
    }
    sc = Scene.from_triples(units, triples)
    # canonicalization: a and b share a slot despite different relation strings
    assert sc.slot_of(units[0]) == sc.slot_of(units[1])
    assert sc.slot_of(units[0]) != sc.slot_of(units[2])
    # current view keeps newest per slot; older 'a' superseded
    assert {u.id for u in sc.current_units()} == {"b", "c"}
    assert len(sc.conflicts()) == 1


def test_scene_query_returns_current_value():
    from scene_memory.scene.query import resolve_query_heuristic
    from scene_memory.scene.scene import Scene
    from scene_memory.types import MemoryUnit
    units = [
        MemoryUnit(id="a", text="goaltender is associated with the sport of ice hockey.", ts=1),
        MemoryUnit(id="b", text="goaltender is associated with the sport of pesäpallo.", ts=9),
        MemoryUnit(id="c", text="rugby union was created in the country of India.", ts=3),
    ]
    triples = {
        "a": ("goaltender", "is associated with the sport of", "ice hockey"),
        "b": ("goaltender", "associated with the sport of", "pesäpallo"),
        "c": ("rugby union", "was created in the country of", "India"),
    }
    sc = Scene.from_triples(units, triples)
    # query names the subject -> resolves to its slot -> returns the CURRENT (newest) unit
    slot = resolve_query_heuristic(sc, "Which sport is goaltender associated with?")
    assert slot is not None and slot.current.unit.id == "b"   # newest, not stale 'a'
    slot2 = resolve_query_heuristic(sc, "Which country was rugby union created in?")
    assert slot2 is not None and slot2.current.unit.id == "c"
    # a subject not in the scene -> abstain (None), never a silent wrong slot
    assert resolve_query_heuristic(sc, "What is the capital of France?") is None


def test_scene_multi_and_count_update_resolves():
    from scene_memory.scene.query import resolve_query_heuristic
    from scene_memory.scene.scene import Scene
    from scene_memory.types import MemoryUnit
    # conversational sessions: a session asserts several facts (multi-triple),
    # and a COUNT is just a value that gets updated (three -> four).
    units = [
        MemoryUnit(id="s0", text="... I've tried three Korean restaurants ...", ts=10),
        MemoryUnit(id="s1", text="... my 5K best time is 27:12 ...", ts=19),
        MemoryUnit(id="s2", text="... I've tried four Korean restaurants ... best time 25:50 ...", ts=40),
    ]
    unit_triples = {
        "s0": [("user", "korean restaurants tried", "three")],
        "s1": [("user", "5k best time", "27:12")],
        "s2": [("user", "korean restaurants tried", "four"), ("user", "5k best time", "25:50")],
    }
    sc = Scene.from_multi(units, unit_triples)
    # one unit populated two slots; the count-update collapsed to one slot
    assert sc.slots["user|korean+restaurants+tried"].current.obj == "four"   # newest
    # query maps to the slot by relation overlap (subject "user" not in query)
    slot = resolve_query_heuristic(sc, "How many Korean restaurants have I tried?")
    assert slot is not None and slot.current.obj == "four"
    slot2 = resolve_query_heuristic(sc, "What is my 5K best time?")
    assert slot2 is not None and slot2.current.obj == "25:50"


def test_obj_match_is_fair_but_guarded():
    from scene_memory.eval.e2e import obj_match
    # value with a unit the query supplied: extracted core should still match
    assert obj_match("10-12", "10-12 hours")
    # plural / inflection
    assert obj_match("fridays", "Friday")
    # exact still works
    assert obj_match("$400,000", "$400,000")
    # guard: a sentence-length gold must not be matched by a stray shared number
    long_gold = "When you started you led 4 engineers. Now you lead 5 engineers"
    assert not obj_match("5", long_gold)
    # non-match stays a non-match
    assert not obj_match("three", "four")


def test_slot_merge_reunites_split_update():
    from scene_memory.scene.query import resolve_query_merged
    from scene_memory.scene.scene import Scene
    from scene_memory.types import MemoryUnit
    # the recall extractor split one attribute into two relation phrasings, so
    # the update (three -> five) sits in separate slots; the heuristic winner
    # holds the STALE value. Query-time sibling merge must reunite them.
    units = [MemoryUnit(id="s0", text="... attended three sessions ...", ts=5),
             MemoryUnit(id="s1", text="... attended five sessions ...", ts=20)]
    unit_triples = {
        "s0": [("user", "bereavement group sessions attended", "three")],
        "s1": [("user", "bereavement support group", "five")],   # sibling phrasing
    }
    sc = Scene.from_multi(units, unit_triples)
    assert len(sc.slots) == 2                                     # genuinely split
    v = resolve_query_merged(sc, "How many bereavement sessions did I attend?", merge_sim=0.4)
    assert v is not None and v.obj == "five"                      # newest across siblings
    # an unrelated slot must NOT be absorbed
    sc2 = Scene.from_multi(
        [MemoryUnit(id="a", text="", ts=1), MemoryUnit(id="b", text="", ts=2)],
        {"a": [("user", "bikes owned", "four")], "b": [("user", "road bike miles", "2000")]})
    v2 = resolve_query_merged(sc2, "How many bikes do I own?", merge_sim=0.4)
    assert v2 is not None and v2.obj == "four"                    # miles not merged in


def test_llm_slot_selector_picks_and_falls_back():
    from scene_memory.scene.query import resolve_query_llm_select
    from scene_memory.scene.scene import Scene
    from scene_memory.types import MemoryUnit
    units = [MemoryUnit(id="a", text="", ts=1), MemoryUnit(id="b", text="", ts=2)]
    sc = Scene.from_multi(units, {
        "a": [("user", "cat name", "luna")],
        "b": [("user", "duration with cat", "9 months")]})
    order = [s.subject + "|" + s.relation for s in sc.slots.values() if s.current]

    class StubPick:                                   # picks the "duration" slot
        def complete(self, system, user):
            return str(order.index("user|duration with cat"))
    v = resolve_query_llm_select(sc, "How long have I had my cat?", StubPick(), merge_sim=0.5)
    assert v is not None and v.obj == "9 months"      # LLM overrode the lexical guess

    class StubJunk:                                   # invalid output -> heuristic fallback
        def complete(self, system, user):
            return "banana"
    v2 = resolve_query_llm_select(sc, "What is my cat's name?", StubJunk(), merge_sim=0.5)
    assert v2 is not None                             # fell back, did not crash


def test_scene_reader_renders_chronologically():
    from scene_memory.memory import SceneMemory
    from scene_memory.scene.answer import render_scene
    from scene_memory.scene.scene import Scene
    from scene_memory.types import MemoryUnit
    units = [MemoryUnit(id="a", text="", ts=5), MemoryUnit(id="b", text="", ts=20)]
    sc = Scene.from_multi(units, {
        "a": [("user", "korean restaurants tried", "three")],
        "b": [("user", "korean restaurants tried", "four")]})
    text = render_scene(sc)
    # both values shown, oldest first (recency is a signal the reader needs)
    assert text.index("three") < text.index("four")

    class StubReader:                       # echoes what it was asked to read
        def complete(self, system, user):
            assert "four" in user and "Question:" in user
            return "four"
    assert SceneMemory.for_scene(sc, StubReader()).answer(
        "How many Korean restaurants?") == "four"


def test_schema_guided_extraction_threads_menu():
    # v3: sessions go in ts order and each later prompt carries the menu of
    # (subject, relation) labels extracted so far — the anchor against
    # split-update slots ("personal_best_time" vs "charity 5k run result").
    import tempfile

    from scene_memory.scene import session_facts as sf
    from scene_memory.types import MemoryUnit

    class FakeExtractor:
        model = "fake"

        def __init__(self):
            self.prompts = []

        def complete(self, system, user):
            self.prompts.append((system, user))
            if "5K training" in user:               # the EARLIER session (ts=1)
                return '{"s":"user","r":"personal best time","o":"27:45"}'
            return '{"s":"user","r":"personal best time","o":"25:50"}'

    units = [MemoryUnit(id="late", text="race recap chat", ts=9),
             MemoryUnit(id="early", text="5K training chat", ts=1)]
    old_cache = sf._CACHE
    sf._CACHE = Path(tempfile.mkdtemp())
    try:
        fake = FakeExtractor()
        facts = sf.extract_session_facts(units, fake, cache_key="t_v3",
                                         version="v3", progress=False)
    finally:
        sf._CACHE = old_cache
    # chronological order despite score-ordered input
    assert "5K training" in fake.prompts[0][1]
    # first prompt has no menu; second carries the first session's label
    assert "Known attributes" not in fake.prompts[0][1]
    assert "user | personal best time" in fake.prompts[1][1]
    assert "reuse that EXACT subject and relation wording" in fake.prompts[1][0]
    # output keyed by unit id, unaffected by reordering
    assert facts["early"] == [("user", "personal best time", "27:45")]
    assert facts["late"] == [("user", "personal best time", "25:50")]


def test_prev_aware_returns_superseded_state():
    # "what was my PREVIOUS X" wants the superseded value, not the current one
    # (the §2e/§2j bass-count case: 7 on the earlier trip, 9 on the newer).
    from scene_memory.scene.query import resolve_query_merged, wants_previous
    from scene_memory.scene.scene import Scene
    from scene_memory.types import MemoryUnit

    units = [MemoryUnit(id="a", text="", ts=5), MemoryUnit(id="b", text="", ts=40)]
    sc = Scene.from_multi(units, {
        "a": [("user", "largemouth bass catch count", "7")],
        "b": [("user", "largemouth bass catch count", "9")]})
    q_prev = "How many largemouth bass did I catch on the earlier trip before the last one?"
    q_cur = "How many largemouth bass did I catch?"
    assert wants_previous(q_prev) and not wants_previous(q_cur)
    assert resolve_query_merged(sc, q_cur, prev_aware=True).obj == "9"
    assert resolve_query_merged(sc, q_prev, prev_aware=True).obj == "7"
    assert resolve_query_merged(sc, q_prev, prev_aware=False).obj == "9"  # off = old behavior
    # single-value slot: falls back to the only value, never abstains
    sc1 = Scene.from_multi(units[:1], {"a": [("user", "largemouth bass catch count", "7")]})
    assert resolve_query_merged(sc1, q_prev, prev_aware=True).obj == "7"


def test_same_ts_tie_prefers_later_mention():
    # two values from the SAME session ("watched 4 films... actually 5 MCU"):
    # the later mention is the correction and must win the tie.
    from scene_memory.scene.scene import Scene
    from scene_memory.types import MemoryUnit

    u = MemoryUnit(id="a", text="", ts=52)
    sc = Scene.from_multi([u], {"a": [("user", "mcu films watched", "4"),
                                      ("user", "mcu films watched", "5")]})
    assert sc.slots and next(iter(sc.slots.values())).current.obj == "5"


def test_v4_prompt_has_regression_rules():
    from scene_memory.scene.session_facts import _PROMPTS
    sys_v4, budget = _PROMPTS["v4"]
    assert budget >= 900
    for phrase in ("ONLY for naming", "never skip a fact", "vague buckets",
                   "not stated", "same attribute of the same thing"):
        assert phrase in sys_v4, phrase


def test_gold_abstain_detection():
    from scene_memory.eval.scene_query import gold_wants_abstain
    assert gold_wants_abstain("The information provided is not enough. You may ...")
    assert gold_wants_abstain("  the information provided is not enough")
    assert not gold_wants_abstain("in my bedroom")
    assert not gold_wants_abstain("")
    assert not gold_wants_abstain(None)


def test_derive_yesno_polarity():
    from scene_memory.eval.scene_query import derive_yesno
    # yes/no-shaped questions derive polarity from the resolved object
    y = derive_yesno("Did I finish reading 'The Nightingale'?", "finished it last week")
    assert y and y.startswith("yes")
    n = derive_yesno("Do I go to the gym more frequently than before?",
                     "stopped going to the gym")
    assert n and n.startswith("no")
    # aux verb mid-question still counts ("Before I ..., do I have ...")
    assert derive_yesno("Before I purchased the gravel bike, do I have other bikes?",
                        "a road bike") is not None
    # non yes/no questions pass through untouched
    assert derive_yesno("Where do I keep my sneakers?", "in a shoe rack") is None


def test_merged_pool_and_strict_abstain():
    from scene_memory.scene.query import (
        merged_pool, resolve_query_llm_select, select_slot_llm)
    from scene_memory.scene.scene import Scene
    from scene_memory.types import MemoryUnit

    units = [MemoryUnit(id="a", text="", ts=1), MemoryUnit(id="b", text="", ts=9)]
    sc = Scene.from_multi(units, {
        "a": [("user", "bikes owned", "three")],
        "b": [("user", "bikes owned so far", "four")]})

    class SaysNone:
        def complete(self, system, user):
            return "-1"

    class SaysZero:
        def complete(self, system, user):
            return "0"

    # pool merges sibling slots chronologically
    slot, none = select_slot_llm(sc, "How many bikes do I own?", SaysZero())
    assert slot is not None and not none
    pool = merged_pool(sc, slot, 0.5)
    assert [v.obj for v in pool] == ["three", "four"]
    # -1: strict abstains (None); non-strict falls back and still answers
    assert resolve_query_llm_select(sc, "How many bikes?", SaysNone(),
                                    strict=True) is None
    got = resolve_query_llm_select(sc, "How many bikes do I own?", SaysNone(),
                                   strict=False)
    assert got is not None and got.obj == "four"


def test_slot_reader_reads_pool_and_abstains():
    from scene_memory.scene.answer import answer_from_pool, render_pool
    from scene_memory.scene.query import merged_pool
    from scene_memory.scene.scene import Scene
    from scene_memory.types import MemoryUnit

    units = [MemoryUnit(id="a", text="", ts=1), MemoryUnit(id="b", text="", ts=9)]
    sc = Scene.from_multi(units, {
        "a": [("user", "5k best time", "27:45")],
        "b": [("user", "5k best time", "25:50")]})
    pool = merged_pool(sc, next(iter(sc.slots.values())), 0.5)
    text = render_pool(pool)
    assert text.index("27:45") < text.index("25:50")   # chronological

    class StubReader:
        def complete(self, system, user):
            assert "unknown" in system and "25:50" in user
            return "25:50"
    assert answer_from_pool(pool, "What is my best time?", StubReader()) == "25:50"


def test_scene_narrow_returns_evidence_sessions():
    from scene_memory.eval.scene_query import eval_scene_narrow
    from scene_memory.types import Example, MemoryUnit

    # 4 sessions; the update's two mentions live in s1 (old) and s3 (new)
    units = [
        MemoryUnit(id="s0", text="talked about the weather all day", ts=0),
        MemoryUnit(id="s1", text="I've tried three korean restaurants", ts=10),
        MemoryUnit(id="s2", text="my cat Luna is adorable", ts=20),
        MemoryUnit(id="s3", text="I've tried four korean restaurants now", ts=30),
    ]
    ex = Example(id="x1", query="How many korean restaurants have I tried?",
                 units=units, gold_unit_ids=["s3"], gold_answer="four",
                 category="ku")

    class FakeExtract:
        model = "fake"

        def complete(self, system, user):
            if "three korean" in user:
                return '{"s":"user","r":"korean restaurants tried","o":"three"}'
            if "four korean" in user:
                return '{"s":"user","r":"korean restaurants tried","o":"four"}'
            return ""

    class SelectFirst:
        def complete(self, system, user):
            # menu order is scene insertion order; the restaurants slot is 0
            return "0"

    import tempfile

    from scene_memory.scene import session_facts as sf
    old_cache = sf._CACHE
    sf._CACHE = Path(tempfile.mkdtemp())
    try:
        r = eval_scene_narrow([ex], FakeExtract(), SelectFirst(), k=4,
                              version="v2", progress=False)
    finally:
        sf._CACHE = old_cache
    assert r.n == 1 and r.recall == 1.0
    assert r.avg_sessions == 2.0        # exactly the two evidence sessions
    assert r.base_recall_k == 1.0


def test_multipass_extraction_unions_triples():
    # passes=2: distinct seeds per pass, union of triples, separate cache tag
    import tempfile

    from scene_memory.scene import session_facts as sf
    from scene_memory.types import MemoryUnit

    class SeededFake:
        model = "fake"
        seed = 42

        def complete(self, system, user):
            if self.seed == 42:
                return '{"s":"user","r":"bikes owned","o":"four"}'
            return ('{"s":"user","r":"bikes owned","o":"four"}\n'
                    '{"s":"user","r":"cat name","o":"luna"}')

    units = [MemoryUnit(id="a", text="chat", ts=1)]
    old_cache = sf._CACHE
    sf._CACHE = Path(tempfile.mkdtemp())
    try:
        fake = SeededFake()
        facts = sf.extract_session_facts(units, fake, cache_key="t_mp",
                                         version="v4", passes=2, progress=False)
        assert (sf._CACHE / "t_mp.v4x2.fake.json").exists()
    finally:
        sf._CACHE = old_cache
    assert facts["a"] == [("user", "bikes owned", "four"),
                          ("user", "cat name", "luna")]   # union, deduped
    assert fake.seed == 42                                # seed restored


def test_narrow_union_top1_adds_missing_session():
    from scene_memory.eval.scene_query import eval_scene_narrow
    from scene_memory.types import Example, MemoryUnit

    # gold lives ONLY in s0 (the BM25 top-1); the pool only covers s1
    units = [
        MemoryUnit(id="s0", text="korean restaurants: I loved the fourth one downtown", ts=5),
        MemoryUnit(id="s1", text="I've tried three korean restaurants", ts=10),
    ]
    ex = Example(id="x2", query="korean restaurants fourth downtown",
                 units=units, gold_unit_ids=["s0"], gold_answer="fourth",
                 category="ku")

    class FakeExtract:
        model = "fake"

        def complete(self, system, user):
            if "three korean" in user:
                return '{"s":"user","r":"korean restaurants tried","o":"three"}'
            return ""

    class SelectFirst:
        def complete(self, system, user):
            return "0"

    import tempfile

    from scene_memory.scene import session_facts as sf
    old_cache = sf._CACHE
    sf._CACHE = Path(tempfile.mkdtemp())
    try:
        plain = eval_scene_narrow([ex], FakeExtract(), SelectFirst(), k=2,
                                  version="v2", progress=False)
        hybrid = eval_scene_narrow([ex], FakeExtract(), SelectFirst(), k=2,
                                   version="v2", union_top1=True, progress=False)
    finally:
        sf._CACHE = old_cache
    assert plain.recall == 0.0                 # pool session lacks the gold
    assert hybrid.recall == 1.0                # top-1 guard recovers it
    assert hybrid.avg_sessions == 2.0


def test_routed_ladder_routes_by_kind():
    from scene_memory.eval.scene_query import eval_routed
    from scene_memory.types import Example, MemoryUnit

    units = [MemoryUnit(id="s0", text="I've tried four korean restaurants "
                                      "and my sauce is Kansas City", ts=5)]
    ex_count = Example(id="c1", query="How many korean restaurants have I tried?",
                       units=units, gold_unit_ids=["s0"], gold_answer="four",
                       category="ku")
    ex_value = Example(id="v1", query="Which sauce am I obsessed with?",
                       units=units, gold_unit_ids=["s0"],
                       gold_answer="Kansas City", category="ku")

    class FakeExtract:
        model = "fake"

        def complete(self, system, user):
            return ('{"s":"user","r":"korean restaurants tried","o":"four"}\n'
                    '{"s":"user","r":"favorite sauce","o":"kansas city"}')

    class SelectZero:
        def complete(self, system, user):
            return "0"

    class FakeReader:
        def complete(self, system, user):
            assert "Facts:" in user            # scene-reader path, whole scene
            return "Kansas City"

    import tempfile

    from scene_memory.scene import session_facts as sf
    old_cache = sf._CACHE
    sf._CACHE = Path(tempfile.mkdtemp())
    try:
        r = eval_routed([ex_count, ex_value], FakeExtract(), SelectZero(),
                        FakeReader(), k=1, version="v2", progress=False)
    finally:
        sf._CACHE = old_cache
    assert r.acc == 1.0
    assert r.by_kind["count"]["n"] == 1 and r.by_kind["value"]["n"] == 1


def test_parse_skips_junk_lines_but_surfaces_nothing_silently():
    # the narrowed except must keep skipping the two known junk shapes:
    # a bare-number JSON line and a non-string field (AttributeError in _norm)
    from scene_memory.scene.session_facts import _parse
    resp = ('{"s":"user","r":"bikes owned","o":"four"}\n'
            '3\n'                                   # json.loads ok, not a dict
            '{"s":1,"r":2,"o":3}\n'                 # non-string fields
            '{broken json\n'
            'model chatter without braces')
    assert _parse(resp) == [("user", "bikes owned", "four")]


def test_corrupt_cache_fails_fast_with_actionable_error():
    import tempfile

    from scene_memory.scene import session_facts as sf
    from scene_memory.types import MemoryUnit

    class NeverCalled:
        model = "fake"

        def complete(self, system, user):
            raise AssertionError("cache hit expected — no extraction call")

    old_cache = sf._CACHE
    sf._CACHE = Path(tempfile.mkdtemp())
    try:
        corrupt = sf._cache_path("t_bad", "v2", 1, "fake")
        corrupt.write_text('{"a": "not-a-list-of-triples"}', encoding="utf-8")
        units = [MemoryUnit(id="a", text="chat", ts=1)]
        try:
            sf.extract_session_facts(units, NeverCalled(), cache_key="t_bad",
                                     version="v2", progress=False)
            raise AssertionError("corrupt cache must raise")
        except RuntimeError as err:
            assert "corrupt session-facts cache" in str(err)
            assert "delete the file" in str(err)
    finally:
        sf._CACHE = old_cache


def test_a1_extractor_assistente_registrado():
    """a1 (§3c, port do branch assistant-facts): extrator dedicado aos fatos
    do ASSISTENTE, não guiado pelo menu, orçamento recall — composto com o
    cache v4 intacto na leitura, nunca substituindo-o."""
    from scene_memory.scene import session_facts
    prompt, budget = session_facts._PROMPTS["a1"]
    assert '"s":"assistant"' in prompt
    assert "VERBATIM" in prompt
    assert budget == session_facts._BUDGET_RECALL
    assert "a1" not in session_facts._GUIDED_VERSIONS
    # v1-v4 intocados: o cache do extrator de fatos do usuário é preservado
    assert session_facts._PROMPTS["v4"][1] == session_facts._BUDGET_RECALL


def test_portao_enderecamento_assistente():
    """Portão genérico de endereçamento (§3c): dispara quando a pergunta se
    dirige ao assistente (you/your/assistant); nunca em pergunta do usuário."""
    from scene_memory.scene.answer import wants_assistant_facts
    assert wants_assistant_facts("What restaurant did you recommend?")
    assert wants_assistant_facts("Which book did the assistant suggest?")
    assert wants_assistant_facts("What was YOUR estimate?")
    assert not wants_assistant_facts("How many bikes do I own?")
    assert not wants_assistant_facts("What is my sister's name?")


def test_retrieve_scene_compoe_uniao_v4_a1_sob_portao():
    """_retrieve_scene com assistant_version: pergunta endereçada ao assistente
    ingere a UNIÃO dos fatos v4 + a1; pergunta sobre o usuário fica no caminho
    v4 puro (portão fechado — a1 nem é extraído)."""
    import tempfile

    from scene_memory.eval.sq_shared import _retrieve_scene
    from scene_memory.scene import session_facts as sf
    from scene_memory.types import Example, MemoryUnit

    units = [MemoryUnit(id="s1", text="chat", ts=1)]

    class _Hit:
        unit_id = "s1"

    class FakeRetriever:
        def retrieve(self, units_arg, query, k):
            return [_Hit()]

    class FakeClient:
        model = "fake"
        a1_calls = 0

        def complete(self, system, user):
            if system.startswith("Extract the concrete facts the ASSISTANT"):
                FakeClient.a1_calls += 1
                return '{"s":"assistant","r":"restaurant recommended","o":"luigi\'s"}'
            return '{"s":"user","r":"bikes owned","o":"four"}'

    assistant_query = Example(id="e_a", query="What restaurant did you recommend?",
                              units=units, gold_unit_ids=["s1"],
                              gold_answer="luigi's", category="ss")
    user_query = Example(id="e_u", query="How many bikes do I own?",
                         units=units, gold_unit_ids=["s1"],
                         gold_answer="four", category="ku")
    old_cache = sf._CACHE
    sf._CACHE = Path(tempfile.mkdtemp())
    try:
        _, open_gate_scene = _retrieve_scene(FakeRetriever(), assistant_query, 1,
                                             FakeClient(), "v4",
                                             assistant_version="a1")
        _, closed_gate_scene = _retrieve_scene(FakeRetriever(), user_query, 1,
                                               FakeClient(), "v4",
                                               assistant_version="a1")
    finally:
        sf._CACHE = old_cache
    open_subjects = {slot.subject for slot in open_gate_scene.slots.values()}
    closed_subjects = {slot.subject for slot in closed_gate_scene.slots.values()}
    assert open_subjects == {"user", "assistant"}      # união v4 + a1
    assert closed_subjects == {"user"}                 # portão fechado: só v4
    assert FakeClient.a1_calls == 1                    # a1 extraído SÓ no portão


def _run_all():
    passed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"  PASS {name}")
            passed += 1
    print(f"\n{passed} tests passed")


if __name__ == "__main__":
    _run_all()


def test_a1_extrator_so_assistente():
    """a1 (§3c alavanca 2): registrado, não-guiado, sujeito 'assistant';
    v5 (prompt único) foi medido e removido — não deve existir."""
    from scene_memory.scene import session_facts
    prompt, budget = session_facts._PROMPTS["a1"]
    assert "assistant" in prompt.lower()
    assert "v5" not in session_facts._PROMPTS
    assert "a1" not in session_facts._GUIDED_VERSIONS


def test_gate_assistant_filtra_por_enderecamento():
    """Portão de leitura (§3c): slots do assistente só aparecem quando a
    pergunta se dirige a ele; sem o portão o render é o mesmo de sempre."""
    from scene_memory.scene.answer import render_scene, wants_assistant_facts
    from scene_memory.scene.scene import Scene
    from scene_memory.types import MemoryUnit
    units = [MemoryUnit(id="u1", text="", session_id="s", ts=1)]
    facts = {"u1": [("user", "bikes owned", "four"),
                    ("assistant", "restaurant recommended", "luigi's")]}
    scene = Scene.from_multi(units, facts)
    assert wants_assistant_facts("What restaurant did you recommend?")
    assert not wants_assistant_facts("How many bikes do I own?")
    full = render_scene(scene)
    gated = render_scene(scene, include_assistant=False)
    assert "luigi's" in full and "luigi's" not in gated
    assert "bikes owned" in gated


def test_api_publica_exporta_extracao_e_cena():
    """A extração texto->memória é o ativo write-side da lib: importável do
    topo do pacote, sem depender dos módulos internos scene.*."""
    import scene_memory

    assert callable(scene_memory.extract_session_facts)
    assert callable(scene_memory.Scene.from_multi)
    assert "extract_session_facts" in scene_memory.__all__
    assert "Scene" in scene_memory.__all__


def test_extract_session_facts_cache_dir_configuravel(tmp_path):
    """cache_dir explícito grava no diretório dado, com o esquema de nomes
    congelado ({key}.{version}.{model}.json), e a releitura bate no cache."""
    from scene_memory import extract_session_facts
    from scene_memory.types import MemoryUnit

    class FakeExtractor:
        model = "fake"

        def __init__(self):
            self.calls = 0

        def complete(self, system, user):
            self.calls += 1
            return '{"s":"user","r":"bikes owned","o":"four"}'

    units = [MemoryUnit(id="u1", text="bike chat", ts=1)]
    fake = FakeExtractor()
    facts = extract_session_facts(units, fake, cache_key="t_dir", version="v2",
                                  progress=False, cache_dir=tmp_path)
    assert facts == {"u1": [("user", "bikes owned", "four")]}
    assert (tmp_path / "t_dir.v2.fake.json").exists()
    extract_session_facts(units, fake, cache_key="t_dir", version="v2",
                          progress=False, cache_dir=tmp_path)
    assert fake.calls == 1                    # segunda chamada veio do cache


def test_cli_ingest_extrai_e_grava(tmp_path, monkeypatch):
    """Comando `ingest`: lê sessões de um JSON, extrai fatos com o modelo
    configurado e grava triplas em --out, cacheando em --cache-dir."""
    import argparse
    import json

    import scene_memory.reader.clients as clients
    from scene_memory.commands import add_ingest_parser

    class FakeExtractor:
        model = "fake"

        def complete(self, system, user):
            return '{"s":"user","r":"bikes owned","o":"four"}'

    monkeypatch.setattr(clients, "make_client", lambda spec: FakeExtractor())

    input_path = tmp_path / "sessions.json"
    input_path.write_text(json.dumps([{"id": "s1", "text": "bike chat", "ts": 1}]),
                          encoding="utf-8")
    out_path = tmp_path / "facts.json"
    cache_dir = tmp_path / "cache"

    parser = argparse.ArgumentParser()
    add_ingest_parser(parser.add_subparsers())
    args = parser.parse_args(["ingest", "--input", str(input_path),
                              "--cache-dir", str(cache_dir),
                              "--out", str(out_path)])
    args.func(args)

    payload = json.loads(out_path.read_text(encoding="utf-8"))
    assert payload == {"s1": [["user", "bikes owned", "four"]]}
    assert any(cache_dir.iterdir())           # cache criado no diretório dado


def test_cli_ingest_valida_input_na_borda(tmp_path):
    """Sessão sem id/text falha cedo com mensagem clara, não como lixo na
    extração (validação na borda, regra do repo)."""
    import argparse
    import json

    import pytest

    from scene_memory.commands import add_ingest_parser

    input_path = tmp_path / "ruim.json"
    input_path.write_text(json.dumps([{"texto_errado": "sem id"}]), encoding="utf-8")

    parser = argparse.ArgumentParser()
    add_ingest_parser(parser.add_subparsers())
    args = parser.parse_args(["ingest", "--input", str(input_path)])
    with pytest.raises(SystemExit, match="id"):
        args.func(args)


def test_conv_row_pair_equivale_ao_eval_agregado(tmp_path):
    """Refactor neutro: o agregado do eval congelado deve ser reprodutível
    pergunta a pergunta via conv_row_pair (a função por-exemplo extraída)."""
    from scene_memory import datasets
    from scene_memory.eval.sq_conv import (_agg_conv, conv_row_pair,
                                           eval_scene_query_conv)
    from scene_memory.reader.base import EchoClient
    from scene_memory.retrieve.base import make as make_retriever
    from scene_memory.scene import session_facts as sf

    examples = datasets.load("probe")
    old_cache = sf._CACHE
    sf._CACHE = tmp_path
    try:
        official_scene, official_top1 = eval_scene_query_conv(
            examples, EchoClient(), progress=False)
        retriever = make_retriever("bm25")
        pairs = [conv_row_pair(retriever, example, EchoClient()) for example in examples]
    finally:
        sf._CACHE = old_cache
    assert _agg_conv("scene-query", [pair[0] for pair in pairs]) == official_scene
    assert _agg_conv("top1:bm25", [pair[1] for pair in pairs]) == official_top1


def test_conv_workers_paralelo_e_deterministico(tmp_path):
    """workers=1 e workers=3 produzem resultado IDÊNTICO — o sharding é
    enabler neutro: muda wall-clock, nunca o resultado nem a ordem das rows."""
    from scene_memory import datasets
    from scene_memory.eval.sq_conv import eval_scene_query_conv_rows
    from scene_memory.reader.base import EchoClient
    from scene_memory.scene import session_facts as sf

    examples = datasets.load("probe")
    old_cache = sf._CACHE
    sf._CACHE = tmp_path
    try:
        solo = eval_scene_query_conv_rows(examples, lambda: EchoClient(),
                                          workers=1, progress=False)
        tres = eval_scene_query_conv_rows(examples, lambda: EchoClient(),
                                          workers=3, progress=False)
    finally:
        sf._CACHE = old_cache
    assert solo == tres
    scene_result, top1_result, rows = solo
    assert len(rows) == len(examples)
    assert [row["id"] for row in rows] == [example.id for example in examples]
    assert {"id", "category", "kind", "session_hit", "obj_hit",
            "abstained", "abstain_credit"} <= set(rows[0])


def test_cli_conv_aceita_workers_e_rows_out(tmp_path, monkeypatch):
    """Flags aditivas no comando congelado: --workers paraleliza e --rows-out
    grava o formato de rows por id que os evals pareados consomem."""
    import argparse
    import json

    import scene_memory.reader.clients as clients
    from scene_memory.commands import add_scene_query_conv_parser
    from scene_memory.reader.base import EchoClient
    from scene_memory.scene import session_facts as sf

    monkeypatch.setattr(clients, "make_client", lambda spec: EchoClient())
    old_cache = sf._CACHE
    sf._CACHE = tmp_path
    rows_path = tmp_path / "rows.json"
    try:
        parser = argparse.ArgumentParser()
        add_scene_query_conv_parser(parser.add_subparsers())
        args = parser.parse_args(["scene-query-conv", "--dataset", "probe",
                                  "--workers", "3", "--quiet",
                                  "--rows-out", str(rows_path)])
        args.func(args)
    finally:
        sf._CACHE = old_cache
    payload = json.loads(rows_path.read_text(encoding="utf-8"))
    assert set(payload) == {"obj_acc", "obj_acc_abs", "abstain", "session_acc",
                            "by_kind", "rows"}
    assert len(payload["rows"]) == 12


def test_cli_conv_ids_file_filtra_subset(tmp_path, monkeypatch):
    """--ids-file roda só os ids listados (ordem do dataset preservada) — o
    enabler dos runs de subset do loop de melhoria."""
    import argparse
    import json

    import scene_memory.reader.clients as clients
    from scene_memory import datasets
    from scene_memory.commands import add_scene_query_conv_parser
    from scene_memory.reader.base import EchoClient
    from scene_memory.scene import session_facts as sf

    monkeypatch.setattr(clients, "make_client", lambda spec: EchoClient())
    todos = [example.id for example in datasets.load("probe")]
    escolhidos = [todos[3], todos[0], todos[7]]        # fora de ordem de propósito
    ids_path = tmp_path / "ids.json"
    ids_path.write_text(json.dumps(escolhidos), encoding="utf-8")
    rows_path = tmp_path / "rows.json"

    old_cache = sf._CACHE
    sf._CACHE = tmp_path
    try:
        parser = argparse.ArgumentParser()
        add_scene_query_conv_parser(parser.add_subparsers())
        args = parser.parse_args(["scene-query-conv", "--dataset", "probe",
                                  "--ids-file", str(ids_path), "--quiet",
                                  "--rows-out", str(rows_path)])
        args.func(args)
    finally:
        sf._CACHE = old_cache
    payload = json.loads(rows_path.read_text(encoding="utf-8"))
    assert [row["id"] for row in payload["rows"]] == [todos[0], todos[3], todos[7]]
