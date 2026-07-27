"""Montagem da cena a partir das unidades e das triplas extraídas.

Existe porque o caminho público entregava a cena SEM os mecanismos que a
pesquisa aceitou. Todo o ganho medido — composição por falante, coalescência
co-temporal, coalescência por disjunção lexical, reparo de oração, recomposição
da enumeração partida — vive em `repair_triples`, que até aqui só era chamado
dentro de `_retrieve_scene`, função privada do harness de eval. Quem seguisse a
API pública montava a cena com `Scene.from_multi` e recebia o pipeline de antes
da pesquisa toda, sem nenhum aviso.

`Scene.from_multi` continua sendo o construtor CRU, e deve continuar: o caminho
multi-hop tem cena pré-registrada e não pode receber o reparo. A escolha é
explícita — quem quer o pipeline medido chama `build_scene`, quem quer as
triplas como saíram da extração chama `Scene.from_multi`.
"""
from __future__ import annotations

from ..types import MemoryUnit
from .scene import Scene
from .value_repair import repair_triples

Triple = tuple[str, str, str]


def build_scene(units: list[MemoryUnit],
                triples_by_unit: dict[str, list[Triple]]) -> Scene:
    """A cena deconflitada COM o reparo de valor — o caminho que a pesquisa mede.

    Cada `SlotValue` sai daqui sabendo o seu núcleo: `obj` é o valor enriquecido
    que o matcher vê, `display` é o que o extrator copiou. Sem isso o consumidor
    só tem o valor enriquecido, que arrasta a oração de origem inteira e não se
    mostra a ninguém.

    Não muta `triples_by_unit`: `repair_triples` devolve dicionário novo, então
    o cache de extração em disco e o dicionário do chamador ficam intactos.
    """
    unit_list = list(units)
    repaired = repair_triples(unit_list, triples_by_unit)
    scene = Scene.from_multi(unit_list, repaired)
    _attach_cores(scene, triples_by_unit, repaired)
    return scene


def _attach_cores(scene: Scene, original: dict[str, list[Triple]],
                  repaired: dict[str, list[Triple]]) -> None:
    """Liga cada valor reparado ao objeto que o extrator tinha copiado.

    O pareamento é POSICIONAL e exato — `repair_triples` percorre as mesmas
    listas na mesma ordem —, e não por recorte do separador: 0.56% dos objetos
    já saem da extração com '; ' dentro, e cortar ali truncaria um valor
    legítimo em vez de remover enriquecimento.
    """
    core_by_unit_value: dict[tuple[str, str], str] = {}
    for unit_id, triples in original.items():
        for (_subject, _relation, obj), (_s, _r, obj_repaired) in zip(
                triples, repaired.get(unit_id, ())):
            core_by_unit_value.setdefault((unit_id, obj_repaired), obj)

    for slot in scene.slots.values():
        for value in slot.values:
            value.core = core_by_unit_value.get((value.unit.id, value.obj), value.obj)
