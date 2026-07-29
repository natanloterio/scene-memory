"""Travessia multi-hop sobre a Scene — o read path de cadeia (Stage mh).

Não decompõe a pergunta: âncora determinística por substring + travessia pelo
índice by_subject, com o LLM reduzido a desempate de menu restrito à entidade
corrente (0–1 chamadas/pergunta; zero-LLM quando client=None). A resolução de
validade em CADA hop é o slot.current via merge §2e — a tese do projeto,
composta por hop.

REGRA DE PARADA (explícita — o furo apontado pela cross-validação; congelar no
prereg antes de qualquer run confirmatório):
  1. escolha do próximo slot em by_subject[entidade]:
     a. SINAL: overlap da relação canônica com tokens não consumidos da
        pergunta; argmax único vence e consome seus tokens;
     b. empate com sinal > 0: menu LLM restrito (candidates) ou abstém;
     c. sinal zero: segue o ÚNICO slot de saída (hop escondido, padrão q58)
        apenas se o wh-type da pergunta ainda não foi satisfeito;
  2. para quando nenhum caso acima se aplica (guarda de overshoot: wh-type
     satisfeito bloqueia o hop escondido, padrão q38) ou em MAX_HOPS.
A âncora é local a este módulo — o gate de query.py fica intocado, preservando
o caminho single-hop pré-registrado byte-idêntico.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .spatial_index import SpatialIndex

from . import canon
from .query import _QUERY_STOP, merged_pool, pick_from_pool, select_slot_llm
from .scene import Scene, Slot

MAX_HOPS = 4
MERGE_SIM = 0.5

_TOK = canon._TOK


@dataclass(frozen=True)
class Hop:
    entity: str
    relation: str
    value: str
    unit_id: str
    fanout: int
    decided_by: str        # signal | unique | menu


@dataclass
class ChainResult:
    """HopTrace completo — comparável hop a hop à cadeia gold no eval."""
    value: str | None
    hops: list[Hop] = field(default_factory=list)
    abstained_at: str | None = None


def _content_tokens(text: str) -> set[str]:
    return {t for t in _TOK.findall(text.lower()) if t not in _QUERY_STOP}


def find_anchor(scene: Scene, question: str) -> str | None:
    """Sujeito canônico mais LONGO presente na pergunta (word-boundary).

    Subtração local de stop-words: uma chave precisa de ao menos um token de
    conteúdo ('our mutual friend' entra porque 'mutual'/'friend' contam, mesmo
    'our' sendo stop-word — o bug de assimetria do gate, resolvido localmente).
    """
    question_lower = question.lower()
    best: str | None = None
    for key in scene.by_subject:
        if not _content_tokens(key):
            continue
        # lookarounds em vez de \b: chaves terminadas em pontuação ('born in
        # the u.s.a.') não têm word-boundary antes de aspas/espaço (padrão q97)
        if re.search(rf"(?<![a-z0-9]){re.escape(key)}(?![a-z0-9])", question_lower):
            if best is None or len(key) > len(best):
                best = key
    return best


# -- tipos-alvo: relação -> tipo, wh-head -> tipo ---------------------------

_LOCATION_TYPES = [({"city", "capital", "headquarters"}, "city"),
                   ({"country", "citizen"}, "country"),
                   ({"continent"}, "continent"),
                   ({"language"}, "language"),
                   ({"sport"}, "sport"),
                   ({"position"}, "position"),
                   ({"educated", "university"}, "university"),
                   ({"genre", "music"}, "genre"),
                   ({"religion", "affiliated"}, "religion"),
                   ({"field"}, "field")]
_PERSON_TOKENS = {"spouse", "child", "author", "director", "chairperson", "officer",
                  "executive", "minister", "head", "founded", "founder", "developed",
                  "performed", "produced", "created"}

_WH_PATTERNS = [(r"\bcity or town\b|\b(?:which|what) city\b|\bwhat is the capital\b"
                 r"|\bname of the city\b|\bcity that\b|\b(?:what|which) (?:place|location)\b",
                 "city"),
                (r"\b(?:which|what|from which) country\b|\bwhich nation\b", "country"),
                (r"\bwhich continent\b", "continent"),
                (r"\b(?:which|what) language\b", "language"),
                (r"\b(?:which|what) sport\b|\bthe sport that\b", "sport"),
                (r"\b(?:which|what) position\b", "position"),
                (r"\bwhich university\b", "university"),
                (r"\bwho\b|\bwhom\b|\bwhich (?:individual|person)\b", "person")]

# alias map pergunta->fato (mecanismo obrigatório apontado pela cross-validação;
# tabela pequena e CONGELADA no prereg — vocabulário de pergunta que não aparece
# nas relações dos templates). Token da pergunta -> tokens de relação.
_QUESTION_ALIASES: dict[str, set[str]] = {
    "nation": {"country"},
    "birthplace": {"born", "created", "country"},
    "citizenship": {"citizen"},
    "affiliation": {"affiliated"},
    "religious": {"affiliated", "religion"},
    "established": {"founded"},
    "location": {"city"},
    "place": {"city"},
    "pass": {"died"},
    "away": {"died"},
    "breathe": {"died"},
    "last": {"died"},
    "death": {"died"},
    "made": {"produced"},
    "chief": {"head"},
    "executive": {"head"},
    "manager": {"director"},
    "work": {"famous"},
    "works": {"employed"},
}


def relation_target_type(relation: str) -> str | None:
    tokens = canon.canon_relation(relation)
    for keys, target in _LOCATION_TYPES:
        if keys & tokens:
            return target
    if tokens & _PERSON_TOKENS:
        return "person"
    return None


def wh_target_type(question: str) -> str | None:
    question_lower = question.lower()
    for pattern, target in _WH_PATTERNS:
        if re.search(pattern, question_lower):
            return target
    return None


# -- travessia ---------------------------------------------------------------

def _choose(slots: list[Slot], remaining: set[str],
            wh_satisfied: bool, filters: dict[str, any] | None = None,
            spatial_index: 'SpatialIndex' | None = None) -> tuple[Slot | None, str, list[Slot]]:
    """(slot, decided_by, empatados). slot=None: 'stop' ou 'ambiguous' (com a
    lista de empatados para o menu restrito).

    Enhanced version with spatial indexing, context-aware filtering, and vector embeddings.
    Implements Qdrant-like filtering during graph traversal with additional spatial optimizations.
    """
    # Apply filters during traversal - this is the key innovation
    live = [s for s in slots if s.current]

    # Filter slots during traversal, similar to Qdrant's approach
    if filters:
        live = [s for s in live if _matches_filters_during_traversal(s, filters)]

    if not live:
        return None, "stop", []

    # Apply spatial indexing optimizations if available
    if spatial_index:
        from .spatial_index import SpatialSlotCandidate
        candidates = []

        # Score slots using multiple criteria
        for slot in live:
            # Original lexical overlap score
            lexical_score = len(canon.canon_relation(slot.relation) & remaining)

            # Spatial/contextual scoring
            spatial_score = 0.0
            metadata_score = 0.0

            # If we have vector embeddings, compute similarity
            if slot.key in spatial_index.slot_vectors and hasattr(spatial_index, 'find_similar_slots'):
                # This would be enhanced with actual query vector in practice
                query_tokens = list(remaining)
                if query_tokens:
                    # Simple approximation - in practice, use actual query embedding
                    query_vector = np.zeros(128)
                    for i, token in enumerate(query_tokens):
                        if i < 128:
                            query_vector[i] = hash(token) % 1000 / 1000.0
                    # Compute similarity with slot vector
                    slot_vector = spatial_index.slot_vectors[slot.key]
                    if np.linalg.norm(query_vector) > 0 and np.linalg.norm(slot_vector) > 0:
                        spatial_score = np.dot(query_vector, slot_vector) / (
                            np.linalg.norm(query_vector) * np.linalg.norm(slot_vector)
                        )

            # Metadata relevance scoring
            if filters:
                # Count how many filter criteria are matched
                matched_filters = 0
                total_filters = len(filters)
                for filter_key, filter_value in filters.items():
                    if filter_key in slot.metadata:
                        slot_value = slot.metadata[filter_key]
                        if isinstance(filter_value, set) and slot_value in filter_value:
                            matched_filters += 1
                        elif isinstance(filter_value, (list, tuple)) and slot_value in filter_value:
                            matched_filters += 1
                        elif callable(filter_value) and filter_value(slot_value):
                            matched_filters += 1
                        elif slot_value == filter_value:
                            matched_filters += 1
                if total_filters > 0:
                    metadata_score = matched_filters / total_filters

            # Create spatial candidate with combined scoring
            candidate = SpatialSlotCandidate(
                slot=slot,
                spatial_score=lexical_score + spatial_score,  # Combined lexical and spatial
                context_score=0.0,  # Could be enhanced with contextual features
                metadata_score=metadata_score
            )
            candidates.append(candidate)

        # Sort by total score (enhanced with spatial/contextual scoring)
        candidates.sort(key=lambda c: c.total_score, reverse=True)
        top_score = candidates[0].total_score if candidates else 0

        if top_score > 0:
            winners = [c.slot for c in candidates if c.total_score == top_score]
            if len(winners) == 1:
                return winners[0], "signal+spatial", []  # Enhanced decision marker
            return None, "ambiguous+spatial", winners  # Enhanced ambiguity marker
    else:
        # Original scoring logic
        scored = [(len(canon.canon_relation(s.relation) & remaining), s) for s in live]
        top = max(score for score, _ in scored)
        if top > 0:
            winners = [s for score, s in scored if score == top]
            if len(winners) == 1:
                return winners[0], "signal", []
            return None, "ambiguous", winners

    # hop escondido (padrão q58): só com fan-out 1, wh-type insatisfeito E
    # sinal ainda não consumido na pergunta — sem sobra de sinal, a pergunta
    # já foi respondida (guarda de overshoot, padrão q45/q28)
    if len(live) == 1 and not wh_satisfied and remaining:
        return live[0], "unique", []
    return None, "stop", []


def _matches_filters_during_traversal(slot: Slot, filters: dict[str, any]) -> bool:
    """Check if a slot matches filters during traversal, similar to Qdrant's approach.

    This function implements filtering during graph traversal, pruning irrelevant
    paths early in the search process - the key innovation from Qdrant.
    """
    for filter_key, filter_value in filters.items():
        # Check if filter applies to slot metadata
        if filter_key in slot.metadata:
            slot_value = slot.metadata[filter_key]
            # Handle different filter types during traversal
            if isinstance(filter_value, set):
                # Set membership filter during traversal
                if slot_value not in filter_value:
                    return False
            elif isinstance(filter_value, (list, tuple)):
                # List containment filter during traversal
                if slot_value not in filter_value:
                    return False
            elif callable(filter_value):
                # Custom filter function during traversal
                if not filter_value(slot_value):
                    return False
            else:
                # Direct equality filter during traversal
                if slot_value != filter_value:
                    return False
        elif filter_key == "relation_type":
            # Special filter for relation type during traversal
            target_type = relation_target_type(slot.relation)
            if isinstance(filter_value, set):
                if target_type not in filter_value:
                    return False
            else:
                if target_type != filter_value:
                    return False
        elif filter_key == "recency":
            # Special filter for recency during traversal
            current = slot.current
            if current and isinstance(filter_value, int):
                # Filter by minimum timestamp
                if current.unit.ts < filter_value:
                    return False
        else:
            # Filter key not present in slot metadata - exclude during traversal
            return False
    return True


def _bridge(scene: Scene, value: str) -> str | None:
    """Objeto do hop -> chave de sujeito do próximo (canon exato; containment
    só quando único — empate NÃO escolhe, vira parada)."""
    key = canon.canon_subject(value)
    if key in scene.by_subject:
        return key
    value_tokens = _tokens_all(key)
    candidates = [k for k in scene.by_subject
                  if (t := _tokens_all(k)) and (t <= value_tokens or value_tokens <= t)]
    return candidates[0] if len(candidates) == 1 else None


def _tokens_all(text: str) -> set[str]:
    return set(_TOK.findall(text.lower()))


def resolve_chain(scene: Scene, question: str, client=None,
                  filters: dict[str, any] | None = None,
                  spatial_index: 'SpatialIndex' | None = None,
                  context_aware: bool = False) -> ChainResult:
    """Travessia da âncora ao valor final; abstém com o hop de quebra logado.

    Enhanced version with spatial indexing, context-aware filtering, and vector embeddings.
    Implements Qdrant-like filtering during graph traversal with additional spatial optimizations.

    Args:
        scene: The scene to traverse
        question: The question to answer
        client: Optional LLM client for disambiguation
        filters: Optional filters to apply during traversal (Qdrant-like filtering)
        spatial_index: Optional spatial index for enhanced slot selection
        context_aware: Whether to enable context-aware traversal optimizations
    """
    anchor = find_anchor(scene, question)
    if anchor is None:
        return ChainResult(None, [], "anchor")

    wh_type = wh_target_type(question)
    remaining = set()
    for token in _content_tokens(question) - _content_tokens(anchor):
        remaining |= _QUESTION_ALIASES.get(token, {token})
    entity = anchor
    result = ChainResult(None)
    wh_satisfied = False

    # Context-aware filters for traversal
    traversal_filters = dict(filters) if filters else {}

    # Add context-aware filters if enabled
    if context_aware:
        # Add relation type filter based on question wh-type
        if wh_type:
            traversal_filters["relation_type"] = wh_type

        # Add recency filter for recent information
        # This would be enhanced with actual timestamp logic
        # traversal_filters["recency"] = recent_timestamp_threshold

    for hop_index in range(MAX_HOPS):
        slots = scene.by_subject.get(entity, [])
        slot, decided_by, winners = _choose(slots, remaining, wh_satisfied,
                                          traversal_filters, spatial_index)
        if slot is None and "ambiguous" in decided_by:
            if client is not None:
                slot, _explicit = select_slot_llm(scene, question, client,
                                                  candidates=winners)
                decided_by = "menu"
            if slot is None:
                result.abstained_at = f"hop{hop_index}:ambiguous"
                return result
        elif slot is None:
            break
        # When filters are applied during traversal, use only the slot's values
        # to respect the filtering constraints. Merging sibling values would
        # include values from slots that didn't match the filters.
        if traversal_filters:
            value = pick_from_pool(list(slot.values), question)
        else:
            value = pick_from_pool(merged_pool(scene, slot, MERGE_SIM), question)
        if value is None:
            result.abstained_at = f"hop{hop_index}:empty_slot"
            return result
        result.hops.append(Hop(entity=entity, relation=slot.relation, value=value.obj,
                               unit_id=value.unit.id, fanout=len(slots),
                               decided_by=decided_by))
        result.value = value.obj
        # consome a relação seguida E o token do seu tipo-alvo ("country of
        # citizenship": 'country' descreve o alvo do hop citizen, não um hop novo)
        remaining = remaining - canon.canon_relation(slot.relation)
        target = relation_target_type(slot.relation)
        if target:
            remaining.discard(target)
        wh_satisfied = wh_type is not None and \
            relation_target_type(slot.relation) == wh_type

        # Update context-aware filters for next hop
        if context_aware and target:
            # Add target type to filters for subsequent hops
            traversal_filters["expected_target_type"] = target

        next_entity = _bridge(scene, value.obj)
        if next_entity is None:
            break
        entity = next_entity

    if not result.hops:
        result.abstained_at = "hop0:no_slot"
    return result
