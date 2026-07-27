"""Candidatos POOL-LEVEL (chave de slot intacta => mensuráveis contra a escolha real).

Cada candidato é um merged_pool alternativo; o pick continua sendo o congelado.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, "/tmp/claude-1000/-media-loterio-workspace-workspace-research/526f1153-7f7f-4165-a156-0f8a5de9dd53/scratchpad")
from c6h_base import acertos, carrega_cenas, carrega_escolhas, resposta  # noqa: E402

from scene_memory.eval.e2e import obj_match                               # noqa: E402
from scene_memory.scene import canon                                      # noqa: E402
from scene_memory.scene.query import (_coalesce_cotemporal, _coalesce_disjoint,  # noqa: E402
                                      _relation_sim, _stemmed_content_tokens,
                                      _is_bare_entity_name, _token_jaccard,
                                      _COTEMPORAL_SEP, merged_pool)
from scene_memory.scene.scene import SlotValue                            # noqa: E402


def _nucleo(obj: str) -> str:
    return obj.split(_COTEMPORAL_SEP)[0]


def _tem_digito(token: str) -> bool:
    return any(char.isdigit() for char in token)


def _numeros(tokens: set[str]) -> set[str]:
    return {token for token in tokens if _tem_digito(token)}


# --- P1: coexistência de medidas -------------------------------------------
def _medidas_distintas(obj_a: str, obj_b: str) -> bool:
    tokens_a = _stemmed_content_tokens(obj_a)
    tokens_b = _stemmed_content_tokens(obj_b)
    num_a, num_b = _numeros(tokens_a), _numeros(tokens_b)
    if not num_a or not num_b or num_a == num_b:
        return False
    resto_a, resto_b = tokens_a - num_a, tokens_b - num_b
    if not resto_a or not resto_b:
        return False
    return not (resto_a <= resto_b or resto_b <= resto_a)


def _coalesce_medidas(pool):
    if len(pool) < 2:
        return pool
    current = pool[-1]
    enumerados, superados = [], []
    for older in pool[:-1]:
        (enumerados if _medidas_distintas(older.obj, current.obj) else superados).append(older)
    if not enumerados:
        return pool
    objs = list(dict.fromkeys([v.obj for v in enumerados] + [current.obj]))
    return superados + [SlotValue(obj=_COTEMPORAL_SEP.join(objs), unit=current.unit)]


# --- P2: disjunção medida no NÚCLEO ----------------------------------------
def _disjunto_por_nucleo(obj_a: str, obj_b: str) -> bool:
    nucleo_a, nucleo_b = _nucleo(obj_a), _nucleo(obj_b)
    tokens_a = _stemmed_content_tokens(nucleo_a)
    tokens_b = _stemmed_content_tokens(nucleo_b)
    if min(len(tokens_a), len(tokens_b)) < 3:
        return False
    if _is_bare_entity_name(nucleo_a) or _is_bare_entity_name(nucleo_b):
        return False
    return _token_jaccard(tokens_a, tokens_b) < 0.25


def _coalesce_disjunto_nucleo(pool):
    if len(pool) < 2:
        return pool
    current = pool[-1]
    enumerados, superados = [], []
    for older in pool[:-1]:
        (enumerados if _disjunto_por_nucleo(older.obj, current.obj) else superados).append(older)
    if not enumerados:
        return pool
    objs = list(dict.fromkeys([v.obj for v in enumerados] + [current.obj]))
    return superados + [SlotValue(obj=_COTEMPORAL_SEP.join(objs), unit=current.unit)]


# --- P0: degenerado (enumera tudo) -----------------------------------------
def _coalesce_tudo(pool):
    if len(pool) < 2:
        return pool
    objs = list(dict.fromkeys(v.obj for v in pool))
    return [SlotValue(obj=_COTEMPORAL_SEP.join(objs), unit=pool[-1].unit)]


def faz_pool(extra):
    def pool_fn(scene, best, merge_sim):
        best_relation = canon.canon_relation(best.relation)
        best_subject = canon.canon_subject(best.subject)
        pool = list(best.values)
        for slot in scene.slots.values():
            if slot is best or canon.canon_subject(slot.subject) != best_subject:
                continue
            if _relation_sim(canon.canon_relation(slot.relation), best_relation) >= merge_sim:
                pool.extend(slot.values)
        chronological = sorted(pool, key=lambda value: value.unit.ts)
        return extra(_coalesce_disjoint(_coalesce_cotemporal(chronological)))
    return pool_fn


CANDIDATOS = {
    "P0_tudo": faz_pool(_coalesce_tudo),
    "P1_medidas": faz_pool(_coalesce_medidas),
    "P2_nucleo": faz_pool(_coalesce_disjunto_nucleo),
    "P3_medidas+nucleo": faz_pool(lambda pool: _coalesce_medidas(_coalesce_disjunto_nucleo(pool))),
}


def isca(cenas, escolhas, pool_fn, n_iscas=20, semente=20260727):
    """Falso positivo: gold de OUTRA pergunta do mesmo estrato contra a resposta."""
    golds = [(exemplo.id, exemplo.gold_answer or "") for exemplo, _ in cenas]
    rng = random.Random(semente)
    acertos_falsos = total = 0
    for exemplo, scene in cenas:
        escolha = escolhas.get(exemplo.id)
        if escolha is None:
            continue
        resp = resposta(scene, escolha, exemplo.query, pool_fn)
        if resp is None:
            continue
        alheios = [gold for id_outro, gold in golds if id_outro != exemplo.id and gold]
        for gold in rng.sample(alheios, min(n_iscas, len(alheios))):
            total += 1
            acertos_falsos += bool(obj_match(resp, gold))
    return acertos_falsos / total if total else 0.0


def palavras_medianas(cenas, escolhas, pool_fn):
    tamanhos = []
    for exemplo, scene in cenas:
        escolha = escolhas.get(exemplo.id)
        if escolha is None:
            continue
        resp = resposta(scene, escolha, exemplo.query, pool_fn)
        if resp:
            tamanhos.append(len(resp.split()))
    tamanhos.sort()
    return tamanhos[len(tamanhos) // 2] if tamanhos else 0


if __name__ == "__main__":
    cenas = carrega_cenas()
    escolhas = carrega_escolhas()
    base = acertos(cenas, escolhas)
    isca_base = isca(cenas, escolhas, merged_pool)
    print(f"BASE acertos={sum(base.values())} isca={isca_base:.4f} "
          f"mediana_palavras={palavras_medianas(cenas, escolhas, merged_pool)}")
    for nome, pool_fn in CANDIDATOS.items():
        novos = acertos(cenas, escolhas, pool_fn)
        ganhos = sorted(i for i, ok in novos.items() if ok and not base.get(i))
        perdas = sorted(i for i, ok in novos.items() if not ok and base.get(i))
        print(f"\n{nome}: acertos={sum(novos.values())} +{len(ganhos)}/-{len(perdas)} "
              f"isca={isca(cenas, escolhas, pool_fn):.4f} "
              f"mediana_palavras={palavras_medianas(cenas, escolhas, pool_fn)}")
        print(f"  ganhos={ganhos}")
        print(f"  perdas={perdas}")
