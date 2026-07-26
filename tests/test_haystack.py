"""Haystack-cycle regressions (§palheiros): S1 merge in the MAB eval, S2
specificity tie-break, S3 canonicalization/stemming/roman-numeral gate, S4
blind-regime fallback. Each test pins one mechanism from the 262k autopsy."""
from scene_memory.eval.sq_slot import eval_scene_query
from scene_memory.scene import canon
from scene_memory.scene.query import (_slot_match_score, relation_signal,
                                      resolve_query_heuristic)
from scene_memory.scene.scene import Scene
from scene_memory.types import Example, MemoryUnit


def _unit(unit_id: str, text: str, ts: int) -> MemoryUnit:
    return MemoryUnit(id=unit_id, text=text, session_id="mab", ts=ts)


# --- S3: denominalization (predicate swallowed into the subject) ---

def test_denominalize_of_template():
    subject, relation = canon.denominalize("the head coach of san francisco giants", "is")
    assert (subject, relation) == ("san francisco giants", "head coach")


def test_denominalize_iterates_through_vacuous_predicate():
    subject, relation = canon.denominalize(
        "the name of the current head of the nova scotia government", "is")
    assert subject == "nova scotia government"
    assert canon.canon_relation(relation) == frozenset({"head"})


def test_denominalize_where_template():
    subject, relation = canon.denominalize(
        "the univeristy where pablo neruda was educated", "is")
    assert subject == "pablo neruda"
    assert "educated" in canon.canon_relation(relation)


def test_denominalize_keeps_contentful_relations():
    subject, relation = canon.denominalize("pablo neruda", "educated at")
    assert (subject, relation) == ("pablo neruda", "educated at")
    # real "of"-subjects with a contentful relation are never rewritten
    subject, relation = canon.denominalize("university of chile", "located in")
    assert subject == "university of chile"


def test_slot_key_ignores_auxiliary_has():
    assert canon.slot_key("hard times", "has author") == canon.slot_key("hard times", "author of")


# --- S2/S3 query side: stemming, roman-numeral gate, specificity ---

def test_relation_signal_stems_citizenship_to_citizen():
    scene = Scene.from_triples(
        [_unit("f1", "C. S. Forester is a citizen of United Kingdom.", 1)],
        {"f1": ("c. s. forester", "citizen of", "united kingdom")})
    slot = next(iter(scene.slots.values()))
    assert relation_signal(slot, "What is the country of citizenship of C. S. Forester?")


def test_roman_numeral_subject_passes_the_gate():
    scene = Scene.from_triples(
        [_unit("f1", "John Paul I is affiliated with the Church of Scotland.", 1)],
        {"f1": ("john paul i", "affiliated with religion", "church of scotland")})
    slot = resolve_query_heuristic(scene, "Which religion is John Paul I affiliated with?")
    assert slot is not None and slot.subject == "john paul i"


def test_specificity_beats_recency_on_blind_ties():
    scene = Scene.from_triples(
        [_unit("f1", "Acme Corp announced a merger.", 1),
         _unit("f2", "Acme released a phone.", 99)],
        {"f1": ("acme corp", "announced", "a merger"),
         "f2": ("acme", "released", "a phone")})
    query_tokens = {"acme", "corp", "profit"}       # zero relation overlap for both
    scores = {slot.subject: _slot_match_score(slot, query_tokens, 1)
              for slot in scene.slots.values()}
    assert scores["acme corp"] > scores["acme"]     # 2 matched subject tokens > 1,
                                                    # despite the lower ts


# --- S1: sibling merge inside the MAB eval ---

def test_eval_merge_repairs_split_slots():
    units = [_unit("f1", "The original language of Gunsmoke is English.", 1),
             _unit("f2", "Gunsmoke has the language Hindi.", 2)]
    triples = {"f1": ("gunsmoke", "original language", "english"),
               "f2": ("gunsmoke", "language", "hindi")}
    example = Example(id="q", units=units, query="What is the original language of Gunsmoke?",
                      gold_unit_ids=["f2"], gold_answer="Hindi", category="conflict", meta={})
    without_merge = eval_scene_query([example], triples)
    with_merge = eval_scene_query([example], triples, merge_sim=0.5)
    assert without_merge.overall == 0.0             # split slot holds the stale value
    assert with_merge.overall == 1.0                # pool resolves to the newest
    assert with_merge.method.endswith("+merge")


# --- S4: blind-regime fallback (the scene annotates, it does not overrule) ---

def test_blind_fallback_answers_from_retriever():
    units = [_unit("f1", "Acme was founded in 1990.", 1),
             _unit("f2", "Acme sells rockets to collectors.", 2)]
    triples = {"f1": ("acme", "founded in year", "1990")}   # f2 has no triple
    example = Example(id="q", units=units, query="What does Acme sell?",
                      gold_unit_ids=["f2"], gold_answer="rockets", category="stable", meta={})
    blind = eval_scene_query([example], triples)
    guarded = eval_scene_query([example], triples, fallback_retriever="bm25",
                               blind_fallback=True)
    assert blind.overall == 0.0                     # recency lottery answers "1990"
    assert guarded.overall == 1.0                   # top-1 answers the stable fact
    assert guarded.method.endswith("+blind")
