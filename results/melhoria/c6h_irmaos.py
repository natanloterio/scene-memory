"""Escada de IRMANDADE: quanto o pool de irmãos pode render, do teto ao gate fino."""
import sys

sys.path.insert(0, "/tmp/claude-1000/-media-loterio-workspace-workspace-research/526f1153-7f7f-4165-a156-0f8a5de9dd53/scratchpad")
from c6h_base import acertos, carrega_cenas, carrega_escolhas            # noqa: E402
from c6h_pool import isca, palavras_medianas, _nucleo                    # noqa: E402

from scene_memory.scene import canon                                     # noqa: E402
from scene_memory.scene.query import (_coalesce_cotemporal, _coalesce_disjoint,  # noqa: E402
                                      _relation_sim, _COTEMPORAL_SEP, merged_pool)
from scene_memory.scene.scene import SlotValue                           # noqa: E402

FALANTES = {"user", "assistant"}


def _cobertura(a: frozenset, b: frozenset) -> float:
    menor = min(len(a), len(b))
    return len(a & b) / menor if menor else 0.0


def _so_numeral(token: str) -> bool:
    return token.isdigit()


def _core(valor: SlotValue) -> SlotValue:
    nucleo = _nucleo(valor.obj)
    return valor if nucleo == valor.obj else SlotValue(obj=nucleo, unit=valor.unit)


def faz_irmao(admite, pelo_nucleo=False, enumera_tudo=False):
    """admite(relacao_irma, relacao_best, subject_canon) -> bool"""
    def pool_fn(scene, best, merge_sim):
        best_relation = canon.canon_relation(best.relation)
        best_subject = canon.canon_subject(best.subject)
        pool = list(best.values)
        for slot in scene.slots.values():
            if slot is best or canon.canon_subject(slot.subject) != best_subject:
                continue
            relation = canon.canon_relation(slot.relation)
            if _relation_sim(relation, best_relation) >= merge_sim:
                pool.extend(slot.values)
            elif admite(relation, best_relation, best_subject):
                pool.extend(_core(v) for v in slot.values) if pelo_nucleo else pool.extend(slot.values)
        chronological = sorted(pool, key=lambda value: value.unit.ts)
        resultado = _coalesce_disjoint(_coalesce_cotemporal(chronological))
        if enumera_tudo and len(resultado) > 1:
            objs = list(dict.fromkeys(v.obj for v in resultado))
            return [SlotValue(obj=_COTEMPORAL_SEP.join(objs), unit=resultado[-1].unit)]
        return resultado
    return pool_fn


def _difere_so_por_numeral(relacao, best_relation, _subject) -> bool:
    """Duas relações cuja diferença simétrica é só de tokens NUMERAIS puros —
    'designer 1' vs 'designer 2': o índice enumera, não identifica atributo."""
    if not relacao or not best_relation:
        return False
    diferenca = relacao ^ best_relation
    return bool(relacao & best_relation) and bool(diferenca) and all(
        _so_numeral(token) for token in diferenca)


CANDIDATOS = {
    "S0_teto_mesmo_sujeito": faz_irmao(lambda r, b, s: True, enumera_tudo=True),
    "S0b_teto_overlap1": faz_irmao(lambda r, b, s: bool(r & b), enumera_tudo=True),
    "S1_cobertura": faz_irmao(lambda r, b, s: _cobertura(r, b) >= 0.5),
    "S2_l3c5": faz_irmao(lambda r, b, s: s in FALANTES and _cobertura(r, b) >= 0.5,
                         pelo_nucleo=True),
    "S3_numeral": faz_irmao(_difere_so_por_numeral),
    "S3n_numeral_nucleo": faz_irmao(_difere_so_por_numeral, pelo_nucleo=True),
    "S4_overlap1": faz_irmao(lambda r, b, s: bool(r & b)),
    "S4n_overlap1_nucleo": faz_irmao(lambda r, b, s: bool(r & b), pelo_nucleo=True),
}

if __name__ == "__main__":
    cenas = carrega_cenas()
    escolhas = carrega_escolhas()
    base = acertos(cenas, escolhas)
    print(f"BASE acertos={sum(base.values())} isca={isca(cenas, escolhas, merged_pool):.4f} "
          f"mediana={palavras_medianas(cenas, escolhas, merged_pool)}")
    for nome, pool_fn in CANDIDATOS.items():
        novos = acertos(cenas, escolhas, pool_fn)
        ganhos = sorted(i for i, ok in novos.items() if ok and not base.get(i))
        perdas = sorted(i for i, ok in novos.items() if not ok and base.get(i))
        print(f"\n{nome}: +{len(ganhos)}/-{len(perdas)} "
              f"isca={isca(cenas, escolhas, pool_fn):.4f} "
              f"mediana={palavras_medianas(cenas, escolhas, pool_fn)}")
        print(f"  ganhos={ganhos}")
        print(f"  perdas={perdas}")
