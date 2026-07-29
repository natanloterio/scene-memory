"""Baseline zero-LLM: enumeração cega de caminhos current-only (walk).

Papel duplo pré-registrado (duplo diamante, pattern 2): baseline intermediário
entre BM25 e a travessia guiada de chain.py — isola "quanto vale a ESTRUTURA da
cena" (grafo + slot.current + âncora) de "quanto vale o maquinário de leitura"
(sinal, aliases, regra de parada, menu). Por isso, deliberadamente NÃO usa
aliases nem consumo de sinal: enumera todos os caminhos de profundidade <=
MAX_DEPTH a partir da âncora seguindo apenas valores current, e pontua cada
caminho pela cobertura LEXICAL crua dos tokens da pergunta pelas relações.

Scoring congelado no prereg (sem tabela de keywords ajustável — a ablação da
pesquisa apontou overfit; usamos só overlap de canon_relation): cobertura de
tokens + bônus wh-type no hop terminal; empate no topo = abstenção ('tie').
"""
from __future__ import annotations

from . import canon
from .chain import (
    ChainResult,
    Hop,
    _content_tokens,
    find_anchor,
    relation_target_type,
    wh_target_type,
)
from .query import merged_pool, pick_from_pool
from .scene import Scene

MAX_DEPTH = 4
MERGE_SIM = 0.5
_WH_BONUS = 0.5

_Path = list[tuple[str, "object", str, str]]   # (entity, slot, value, unit_id)


def _paths_from(scene: Scene, entity: str, depth: int,
                seen: frozenset[str], filters: dict[str, any] | None = None) -> list[_Path]:
    """Generate paths from an entity with optional filtering during traversal.

    This implements Qdrant-like filtering during graph traversal - pruning irrelevant
    paths early in the search process rather than filtering after generation.
    """
    if depth == 0:
        return []
    paths: list[_Path] = []

    # Get slots for the current entity
    slots = scene.by_subject.get(entity, [])

    # Apply filters during traversal - prune slots early
    if filters:
        from .chain import _matches_filters_during_traversal
        slots = [slot for slot in slots if _matches_filters_during_traversal(slot, filters)]

    for slot in slots:
        value = pick_from_pool(merged_pool(scene, slot, MERGE_SIM))
        if value is None:
            continue
        step = (entity, slot, value.obj, value.unit.id)
        paths.append([step])
        next_key = canon.canon_subject(value.obj)
        if next_key in seen or next_key not in scene.by_subject:
            continue
        for tail in _paths_from(scene, next_key, depth - 1, seen | {next_key}, filters):
            paths.append([step, *tail])
    return paths


def _score(path: _Path, question_tokens: set[str], wh_type: str | None) -> float:
    covered: set[str] = set()
    for _entity, slot, _value, _unit in path:
        covered |= canon.canon_relation(slot.relation) & question_tokens
    score = float(len(covered))
    terminal_relation = path[-1][1].relation
    if wh_type is not None and relation_target_type(terminal_relation) == wh_type:
        score += _WH_BONUS
    return score


def resolve_walk(scene: Scene, question: str, filters: dict[str, any] | None = None) -> ChainResult:
    """Caminho de maior cobertura lexical; empate ou nada => abstém.

    Optional filters can be applied during traversal to prune irrelevant paths early,
    similar to Qdrant's filtering during graph traversal approach.
    """
    anchor = find_anchor(scene, question)
    if anchor is None:
        return ChainResult(None, [], "anchor")
    question_tokens = _content_tokens(question)
    paths = _paths_from(scene, anchor, MAX_DEPTH, frozenset({anchor}), filters)
    if not paths:
        return ChainResult(None, [], "no_path")
    scored = sorted(((_score(p, question_tokens, wh_target_type(question)), p)
                     for p in paths), key=lambda sp: sp[0], reverse=True)
    best_score = scored[0][0]
    winners = [p for score, p in scored if score == best_score]
    if len(winners) > 1:
        return ChainResult(None, [], "tie")
    best = winners[0]
    hops = [Hop(entity=e, relation=s.relation, value=v, unit_id=u,
                fanout=len(scene.by_subject.get(e, [])), decided_by="walk")
            for e, s, v, u in best]
    return ChainResult(best[-1][2], hops)
