"""Irmandade CO-TEMPORAL: o irmão fraco só entra quando fala no MESMO ts.

Princípio já aceito no código (l2c2): ts igual é enumeração de um mesmo ato de
fala, não supersessão. Um rótulo irmão criado dentro do mesmo turno é o mesmo
ato de fala partido pelo extrator; um rótulo de OUTRA sessão é outro fato.
"""
import sys

sys.path.insert(0, "/tmp/claude-1000/-media-loterio-workspace-workspace-research/526f1153-7f7f-4165-a156-0f8a5de9dd53/scratchpad")
from c6h_base import acertos, carrega_cenas, carrega_escolhas             # noqa: E402
from c6h_pool import isca, palavras_medianas, _nucleo                     # noqa: E402
from c6h_sombra import sombra_acertos                                     # noqa: E402

from scene_memory.scene import canon                                      # noqa: E402
from scene_memory.scene.query import (_coalesce_cotemporal, _coalesce_disjoint,  # noqa: E402
                                      _relation_sim, merged_pool)
from scene_memory.scene.scene import SlotValue                            # noqa: E402

FALANTES = {"user", "assistant"}


def _cobertura(a: frozenset, b: frozenset) -> float:
    menor = min(len(a), len(b))
    return len(a & b) / menor if menor else 0.0


def _core(valor: SlotValue) -> SlotValue:
    nucleo = _nucleo(valor.obj)
    return valor if nucleo == valor.obj else SlotValue(obj=nucleo, unit=valor.unit)


def faz(admite, pelo_nucleo=True, cotemporal=True):
    def pool_fn(scene, best, merge_sim):
        best_relation = canon.canon_relation(best.relation)
        best_subject = canon.canon_subject(best.subject)
        ts_do_best = {valor.unit.ts for valor in best.values}
        pool = list(best.values)
        for slot in scene.slots.values():
            if slot is best or canon.canon_subject(slot.subject) != best_subject:
                continue
            relation = canon.canon_relation(slot.relation)
            if _relation_sim(relation, best_relation) >= merge_sim:
                pool.extend(slot.values)
                continue
            if not admite(relation, best_relation, best_subject):
                continue
            valores = [valor for valor in slot.values
                       if not cotemporal or valor.unit.ts in ts_do_best]
            pool.extend(_core(valor) if pelo_nucleo else valor for valor in valores)
        chronological = sorted(pool, key=lambda value: value.unit.ts)
        return _coalesce_disjoint(_coalesce_cotemporal(chronological))
    return pool_fn


CANDIDATOS = {
    "C1_cotemp_overlap1_nucleo": faz(lambda r, b, s: bool(r & b)),
    "C2_cotemp_overlap1_inteiro": faz(lambda r, b, s: bool(r & b), pelo_nucleo=False),
    "C3_cotemp_cobertura_nucleo": faz(lambda r, b, s: _cobertura(r, b) >= 0.5),
    "C4_cotemp_cobertura_falante": faz(
        lambda r, b, s: s in FALANTES and _cobertura(r, b) >= 0.5),
    "C5_cotemp_overlap1_falante": faz(lambda r, b, s: s in FALANTES and bool(r & b)),
}

if __name__ == "__main__":
    cenas = carrega_cenas()
    escolhas = carrega_escolhas()
    base = acertos(cenas, escolhas)
    print(f"BASE +0/-0 isca={isca(cenas, escolhas, merged_pool):.4f} "
          f"mediana={palavras_medianas(cenas, escolhas, merged_pool)}")
    for nome, pool_fn in CANDIDATOS.items():
        novos = acertos(cenas, escolhas, pool_fn)
        ganhos = sorted(i for i, ok in novos.items() if ok and not base.get(i))
        perdas = sorted(i for i, ok in novos.items() if not ok and base.get(i))
        sombras = [sorted(i for i, ok in sombra_acertos(cenas, escolhas, pool_fn, s).items()
                          if ok and not base.get(i)) for s in (1, 2, 3)]
        media = sum(len(g) for g in sombras) / 3
        exclusivos = set(ganhos) - set().union(*[set(g) for g in sombras])
        print(f"\n{nome}: +{len(ganhos)}/-{len(perdas)} sombra={media:.1f} "
              f"isca={isca(cenas, escolhas, pool_fn):.4f} "
              f"mediana={palavras_medianas(cenas, escolhas, pool_fn)}")
        print(f"  ganhos={ganhos}")
        print(f"  perdas={perdas}")
        print(f"  fora da sombra={sorted(exclusivos)}")
