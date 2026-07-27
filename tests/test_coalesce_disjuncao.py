"""Coalescência por disjunção lexical no merge de irmãos (merged_pool).

Supersessão exige que o valor novo seja uma REVISÃO do mesmo atributo — e
revisões compartilham léxico (o referente reaparece: título, lugar,
contagem-alvo). Quando dois valores de um slot/irmãos são frases longas
(>= 3 tokens de conteúdo pós-stem em ambos) com Jaccard de tokens < 0.25,
descrevem fatos distintos co-rotulados num balde genérico pelo extrator
('experience past', 'recommended restaurant') — enumeração, não supersessão.
Valores antigos disjuntos do current entram no composto do current ('; ',
ordem cronológica preservada). Objetos curtos ficam fora pelo guard de
comprimento, preservando a supersessão genuína.
"""
from scene_memory.scene.query import merged_pool, pick_from_pool
from scene_memory.scene.scene import Scene
from scene_memory.types import MemoryUnit


def _scene(unit_triples: dict[str, list[tuple[str, str, str]]],
           unit_ts: dict[str, int]) -> Scene:
    units = [MemoryUnit(id=unit_id, text="", ts=timestamp)
             for unit_id, timestamp in unit_ts.items()]
    return Scene.from_multi(units, unit_triples)


def _best_slot(scene: Scene, relation: str):
    return next(slot for slot in scene.slots.values()
                if slot.relation == relation)


def test_disjoint_long_phrases_enumerate_instead_of_superseding():
    # two sessions, two distinct past experiences co-labeled "experience past":
    # zero lexical overlap => enumeration, not an update of one fact
    scene = _scene(
        {"a": [("user", "experience past", "went hiking in the alps with maria")],
         "b": [("user", "experience past", "cooked a paella dinner for friends")]},
        {"a": 1, "b": 9})
    slot = _best_slot(scene, "experience past")
    pool = merged_pool(scene, slot, 0.5)
    assert [value.obj for value in pool] == [
        "went hiking in the alps with maria; cooked a paella dinner for friends"]
    picked = pick_from_pool(pool)
    assert picked is not None
    assert picked.obj == ("went hiking in the alps with maria; "
                          "cooked a paella dinner for friends")
    assert picked.unit.ts == 9   # the composite carries the current unit


def test_shared_lexicon_revision_still_supersedes():
    # the referent reappears (boston marathon, april): genuine revision —
    # Jaccard >= 0.25, newest value wins alone
    scene = _scene(
        {"a": [("user", "running goal", "training for the boston marathon in april")],
         "b": [("user", "running goal", "finished the boston marathon in april")]},
        {"a": 1, "b": 9})
    slot = _best_slot(scene, "running goal")
    pool = merged_pool(scene, slot, 0.5)
    assert [value.obj for value in pool] == [
        "training for the boston marathon in april",
        "finished the boston marathon in april"]
    assert pick_from_pool(pool).obj == "finished the boston marathon in april"


def test_short_scalar_values_keep_genuine_supersession():
    # counts stay under the length guard: "three" -> "four" is an update
    scene = _scene(
        {"a": [("user", "bikes owned", "three")],
         "b": [("user", "bikes owned so far", "four")]},
        {"a": 1, "b": 9})
    slot = _best_slot(scene, "bikes owned")
    pool = merged_pool(scene, slot, 0.5)
    assert [value.obj for value in pool] == ["three", "four"]
    assert pick_from_pool(pool).obj == "four"


def test_bare_entity_name_values_keep_genuine_supersession():
    # entity-valued attribute (the value IS the referent): swapping one bare
    # proper-noun phrase for another is the canonical revision — zero lexical
    # overlap expected, so the disjunction rule must NOT enumerate them
    scene = _scene(
        {"a": [("laura bush", "partner",
                "Princess Alice, Duchess of Gloucester")],
         "b": [("laura bush", "partner", "George W. Bush")]},
        {"a": 1, "b": 9})
    slot = _best_slot(scene, "partner")
    pool = merged_pool(scene, slot, 0.5)
    assert [value.obj for value in pool] == [
        "Princess Alice, Duchess of Gloucester", "George W. Bush"]
    assert pick_from_pool(pool).obj == "George W. Bush"


def test_long_old_phrase_with_short_current_stays_superseded():
    # the guard requires BOTH sides to be long phrases
    scene = _scene(
        {"a": [("user", "weekly mileage", "around twenty five kilometers per week")],
         "b": [("user", "weekly mileage", "thirty")]},
        {"a": 1, "b": 9})
    slot = _best_slot(scene, "weekly mileage")
    pool = merged_pool(scene, slot, 0.5)
    assert [value.obj for value in pool] == [
        "around twenty five kilometers per week", "thirty"]
    assert pick_from_pool(pool).obj == "thirty"


def test_mixed_pool_folds_disjoint_and_keeps_revision_superseded():
    # oldest value is disjoint from current (folds in, chronological order);
    # the middle value shares lexicon with current (a revision — superseded)
    scene = _scene(
        {"a": [("user", "recommended restaurant",
                "the sushi place near the harbor downtown")],
         "b": [("user", "recommended restaurant",
                "the vegan bistro on elm street corner")],
         "c": [("user", "recommended restaurant",
                "the vegan bistro that moved to elm street")]},
        {"a": 1, "b": 5, "c": 9})
    slot = _best_slot(scene, "recommended restaurant")
    pool = merged_pool(scene, slot, 0.5)
    assert [value.obj for value in pool] == [
        "the vegan bistro on elm street corner",
        ("the sushi place near the harbor downtown; "
         "the vegan bistro that moved to elm street")]
    assert pick_from_pool(pool).obj == (
        "the sushi place near the harbor downtown; "
        "the vegan bistro that moved to elm street")


def test_disjoint_coalescence_does_not_mutate_slot_values():
    scene = _scene(
        {"a": [("user", "experience past", "went hiking in the alps with maria")],
         "b": [("user", "experience past", "cooked a paella dinner for friends")]},
        {"a": 1, "b": 9})
    slot = _best_slot(scene, "experience past")
    before = [value.obj for value in slot.values]
    merged_pool(scene, slot, 0.5)
    assert [value.obj for value in slot.values] == before


def test_prev_aware_superseded_group_survives_disjoint_step():
    # existing prev-aware behavior on scalar-ish values is untouched
    scene = _scene(
        {"a": [("user", "5k goal time", "30:00"),
               ("user", "5k goal", "sub thirty")],
         "b": [("user", "5k goal time", "27:00")]},
        {"a": 1, "b": 9})
    slot = _best_slot(scene, "5k goal time")
    pool = merged_pool(scene, slot, 0.5)
    assert [value.obj for value in pool] == ["30:00; sub thirty", "27:00"]
    previous = pick_from_pool(pool, "What was my previous 5k goal time?",
                              prev_aware=True)
    assert previous is not None and previous.obj == "30:00; sub thirty"
