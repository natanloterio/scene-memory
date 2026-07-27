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

    Não muta `triples_by_unit`: `repair_triples` devolve dicionário novo, então
    o cache de extração em disco e o dicionário do chamador ficam intactos.
    """
    unit_list = list(units)
    return Scene.from_multi(unit_list, repair_triples(unit_list, triples_by_unit))
