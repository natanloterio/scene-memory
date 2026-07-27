"""Recomposição da enumeração PARTIDA no merge de irmãos (merged_pool).

Supersessão exige revisão do MESMO fato. Duas granularidades em que o extrator
parte um único ato de fala e o read-side trata os pedaços como se um
sobrescrevesse o outro:

- IRMÃO CO-TEMPORAL: um slot do mesmo sujeito com pelo menos um token de relação
  em comum, mas Jaccard abaixo de merge_sim (hoje nunca funde), entra no pool
  pelo NÚCLEO do seu valor quando fala no MESMO ts. Duplo portão — sujeito
  FALANTE (user/assistant), onde a relação é um rótulo inventado para uma fala e
  não a identidade de um atributo de referente nomeado; e co-temporalidade, a
  definição de enumeração já usada pela coalescência de mesmo ts.
- MEDIDA: um valor antigo coexiste com o atual quando ambos carregam número, os
  números diferem e nenhum contexto NÃO-numérico contém o outro. Revisão escalar
  tem contexto idêntico ou aninhado ("4 vezes" -> "6 vezes este mês"); medidas
  distintas trazem qualificadores que a outra não tem.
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


def test_cotemporal_speaker_sibling_enters_the_pool_by_its_head():
    # uma fala do usuário partida em dois rótulos fracamente parecidos
    # (Jaccard 0.25 < merge_sim): mesmo ts => enumeração, não supersessão
    scene = _scene(
        {"s": [("user", "trip plan destination", "lisbon in may"),
               ("user", "budget plan", "two thousand euros; saved over winter")]},
        {"s": 5})
    slot = _best_slot(scene, "trip plan destination")
    pool = merged_pool(scene, slot, 0.5)
    assert [value.obj for value in pool] == ["lisbon in may; two thousand euros"]
    assert pick_from_pool(pool).unit.ts == 5


def test_weak_sibling_of_another_session_stays_out_of_the_pool():
    # sem co-temporalidade não há ato de fala partido: outro turno é outro fato
    scene = _scene(
        {"a": [("user", "budget plan", "two thousand euros")],
         "b": [("user", "trip plan destination", "lisbon in may")]},
        {"a": 1, "b": 9})
    slot = _best_slot(scene, "trip plan destination")
    assert [value.obj for value in merged_pool(scene, slot, 0.5)] == ["lisbon in may"]


def test_weak_sibling_of_a_named_subject_never_enters_the_pool():
    # referente nomeado: a relação É a identidade do atributo, e dois atributos
    # do mesmo referente na mesma sessão são fatos distintos, não uma enumeração
    scene = _scene(
        {"s": [("marie curie", "nobel prize year", "1903"),
               ("marie curie", "year of birth", "1867")]},
        {"s": 5})
    slot = _best_slot(scene, "nobel prize year")
    assert [value.obj for value in merged_pool(scene, slot, 0.5)] == ["1903"]


def test_cotemporal_sibling_without_a_shared_relation_token_stays_out():
    scene = _scene(
        {"s": [("user", "trip plan destination", "lisbon in may"),
               ("user", "favorite tea", "oolong")]},
        {"s": 5})
    slot = _best_slot(scene, "trip plan destination")
    assert [value.obj for value in merged_pool(scene, slot, 0.5)] == ["lisbon in may"]


def test_strong_sibling_still_enters_whole_not_by_its_head():
    # o corte no núcleo é do portão fraco; a irmandade por Jaccard continua
    # trazendo o valor inteiro
    scene = _scene(
        {"s": [("user", "5k best time", "27:45; measured on the track"),
               ("user", "5k best", "25:50")]},
        {"s": 5})
    slot = _best_slot(scene, "5k best time")
    assert [value.obj for value in merged_pool(scene, slot, 0.5)] == [
        "27:45; measured on the track; 25:50"]


def test_cotemporal_sibling_merge_does_not_mutate_slot_values():
    scene = _scene(
        {"s": [("user", "trip plan destination", "lisbon in may"),
               ("user", "budget plan", "two thousand euros; saved over winter")]},
        {"s": 5})
    slot = _best_slot(scene, "budget plan")
    before = [value.obj for value in slot.values]
    merged_pool(scene, _best_slot(scene, "trip plan destination"), 0.5)
    assert [value.obj for value in slot.values] == before


def test_distinct_measures_coexist_instead_of_superseding():
    # qualificadores exclusivos dos dois lados (trail loop / track): são duas
    # medidas do mesmo rótulo genérico, não uma revisão da mesma medida
    scene = _scene(
        {"a": [("user", "trail running log", "ran 25 km on the trail loop")],
         "b": [("user", "trail running log", "ran 10 km on the track")]},
        {"a": 1, "b": 9})
    slot = _best_slot(scene, "trail running log")
    pool = merged_pool(scene, slot, 0.5)
    assert [value.obj for value in pool] == [
        "ran 25 km on the trail loop; ran 10 km on the track"]
    assert pick_from_pool(pool).unit.ts == 9


def test_scalar_revision_with_nested_context_still_supersedes():
    scene = _scene(
        {"a": [("user", "converse worn", "worn 4 times")],
         "b": [("user", "converse worn", "worn 6 times this month")]},
        {"a": 1, "b": 9})
    slot = _best_slot(scene, "converse worn")
    pool = merged_pool(scene, slot, 0.5)
    assert [value.obj for value in pool] == ["worn 4 times", "worn 6 times this month"]
    assert pick_from_pool(pool).obj == "worn 6 times this month"


def test_equal_numbers_are_a_revision_not_two_measures():
    scene = _scene(
        {"a": [("user", "trail running log", "ran 5 km on the trail loop")],
         "b": [("user", "trail running log", "ran 5 km on the coastal road")]},
        {"a": 1, "b": 9})
    slot = _best_slot(scene, "trail running log")
    pool = merged_pool(scene, slot, 0.5)
    assert [value.obj for value in pool] == ["ran 5 km on the trail loop",
                                             "ran 5 km on the coastal road"]


def test_a_value_without_a_number_carries_no_measure():
    scene = _scene(
        {"a": [("user", "trail running log", "ran the trail loop")],
         "b": [("user", "trail running log", "ran 10 km on the trail loop")]},
        {"a": 1, "b": 9})
    slot = _best_slot(scene, "trail running log")
    pool = merged_pool(scene, slot, 0.5)
    assert [value.obj for value in pool] == ["ran the trail loop",
                                             "ran 10 km on the trail loop"]


def test_measure_coalescence_does_not_mutate_slot_values():
    scene = _scene(
        {"a": [("user", "trail running log", "ran 25 km on the trail loop")],
         "b": [("user", "trail running log", "ran 10 km on the track")]},
        {"a": 1, "b": 9})
    slot = _best_slot(scene, "trail running log")
    before = [value.obj for value in slot.values]
    merged_pool(scene, slot, 0.5)
    assert [value.obj for value in slot.values] == before
