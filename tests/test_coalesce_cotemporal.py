"""Coalescência co-temporal no merge de irmãos (merged_pool).

Valores com o MESMO ts são fatos co-temporais (enumeração de uma sessão, ou
dois rótulos do extrator para o mesmo fato) — não supersessão. O pool mesclado
deve coalescê-los em UM SlotValue composto ('; '), preservando a ordem e sem
mutar as listas dos slots.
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


def test_same_ts_siblings_coalesce_into_one_composite_value():
    # one session (ts=5) enumerates two meditation resources into sibling
    # slots; insertion order between slots must not decide a "winner"
    scene = _scene(
        {"s": [("user", "meditation resource used", "youtube"),
               ("user", "meditation resource tried", "mindful.org")]},
        {"s": 5})
    slot = _best_slot(scene, "meditation resource used")
    pool = merged_pool(scene, slot, 0.5)
    assert [value.obj for value in pool] == ["youtube; mindful.org"]
    assert pool[0].unit.ts == 5
    picked = pick_from_pool(pool)
    assert picked is not None and picked.obj == "youtube; mindful.org"


def test_distinct_ts_stay_separate_and_newest_wins():
    scene = _scene(
        {"a": [("user", "bikes owned", "three")],
         "b": [("user", "bikes owned so far", "four")]},
        {"a": 1, "b": 9})
    slot = _best_slot(scene, "bikes owned")
    pool = merged_pool(scene, slot, 0.5)
    assert [value.obj for value in pool] == ["three", "four"]
    assert pick_from_pool(pool).obj == "four"


def test_duplicate_objs_at_same_ts_are_not_repeated():
    # extractor emits the same fact under two labels — coalesce, don't repeat
    scene = _scene(
        {"s": [("user", "favorite tea", "oolong"),
               ("user", "favorite tea kind", "oolong")]},
        {"s": 3})
    slot = _best_slot(scene, "favorite tea")
    pool = merged_pool(scene, slot, 0.5)
    assert [value.obj for value in pool] == ["oolong"]


def test_coalescence_does_not_mutate_slot_values():
    scene = _scene(
        {"s": [("user", "meditation resource used", "youtube"),
               ("user", "meditation resource tried", "mindful.org")]},
        {"s": 5})
    slot = _best_slot(scene, "meditation resource used")
    before = [value.obj for value in slot.values]
    merged_pool(scene, slot, 0.5)
    assert [value.obj for value in slot.values] == before
    assert slot.current is not None and slot.current.obj == "youtube"


def test_prev_aware_still_sees_superseded_group():
    # old session enumerates two values (ts=1); new session updates (ts=9);
    # a previous-state question should get the coalesced OLD group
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
