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
    from scene_memory.scene.answer import answer_from_scene, render_scene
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
    assert answer_from_scene(sc, "How many Korean restaurants?", StubReader()) == "four"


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
