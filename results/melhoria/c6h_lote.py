"""Lote final de medições: eco do rótulo, irmandade por token de cabeça, uniões."""
import sys

sys.path.insert(0, "/tmp/claude-1000/-media-loterio-workspace-workspace-research/526f1153-7f7f-4165-a156-0f8a5de9dd53/scratchpad")
from c6h_base import acertos, carrega_cenas, carrega_escolhas, resposta   # noqa: E402
from c6h_cotemp import faz as faz_cotemp                                  # noqa: E402
from c6h_item import _item_gateado, cena_com_valores                      # noqa: E402
from c6h_pool import isca, palavras_medianas, _nucleo                     # noqa: E402
from c6h_sombra import sombra_acertos                                     # noqa: E402

from scene_memory.eval.e2e import obj_match                               # noqa: E402
from scene_memory.scene import canon                                      # noqa: E402
from scene_memory.scene.query import (_coalesce_cotemporal, _coalesce_disjoint,  # noqa: E402
                                      _relation_sim, _COTEMPORAL_SEP, merged_pool)
from scene_memory.scene.scene import SlotValue                            # noqa: E402
from scene_memory.scene.value_repair import _stems                        # noqa: E402

FALANTES = {"user", "assistant"}


def _core(valor):
    nucleo = _nucleo(valor.obj)
    return valor if nucleo == valor.obj else SlotValue(obj=nucleo, unit=valor.unit)


def faz_irmao(admite, pelo_nucleo=True):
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
                pool.extend(_core(v) if pelo_nucleo else v for v in slot.values)
        chronological = sorted(pool, key=lambda value: value.unit.ts)
        return _coalesce_disjoint(_coalesce_cotemporal(chronological))
    return pool_fn


def _eco_rotulo(_subject, relation, obj, _texto):
    """O rótulo inteiro ecoa no valor quando traz radical de conteúdo NOVO —
    generaliza o eco do complemento preposicional do l3c3 (o referente que a
    extração deixou no RÓTULO em vez do valor)."""
    if not obj or not relation:
        return obj
    if _stems(relation) <= _stems(obj):
        return obj
    return f"{obj}{_COTEMPORAL_SEP}{relation.lower()}"


def _valor_e_pool(cenas, escolhas, transforma, pool_fn):
    saida, novas = {}, []
    for exemplo, scene in cenas:
        escolha = escolhas.get(exemplo.id)
        if escolha is None:
            continue
        cena = cena_com_valores(scene, transforma) if transforma else scene
        novas.append((exemplo, cena))
        resp = resposta(cena, escolha, exemplo.query, pool_fn)
        saida[exemplo.id] = bool(resp is not None
                                 and obj_match(resp, exemplo.gold_answer or ""))
    return saida, novas


COMBOS = {
    "E1_eco_rotulo": (_eco_rotulo, merged_pool),
    "S5_falante_overlap1_nucleo": (
        None, faz_irmao(lambda r, b, s: s in FALANTES and bool(r & b))),
    "U1_item+cotemp": (_item_gateado,
                       faz_cotemp(lambda r, b, s: bool(r & b))),
    "U2_item+falante_overlap1": (
        _item_gateado, faz_irmao(lambda r, b, s: s in FALANTES and bool(r & b))),
    "U3_item+eco": (lambda s, r, o, t: _eco_rotulo(s, r, _item_gateado(s, r, o, t), t),
                    merged_pool),
    "U4_item+eco+cotemp": (
        lambda s, r, o, t: _eco_rotulo(s, r, _item_gateado(s, r, o, t), t),
        faz_cotemp(lambda r, b, s: bool(r & b))),
}

if __name__ == "__main__":
    cenas = carrega_cenas()
    escolhas = carrega_escolhas()
    base = acertos(cenas, escolhas)
    for nome, (transforma, pool_fn) in COMBOS.items():
        novos, cenas_novas = _valor_e_pool(cenas, escolhas, transforma, pool_fn)
        ganhos = sorted(i for i, ok in novos.items() if ok and not base.get(i))
        perdas = sorted(i for i, ok in novos.items() if not ok and base.get(i))
        sombras = [sorted(i for i, ok in sombra_acertos(cenas_novas, escolhas, pool_fn, s).items()
                          if ok and not base.get(i)) for s in (1, 2, 3)]
        media = sum(len(g) for g in sombras) / 3
        exclusivos = set(ganhos) - set().union(*[set(g) for g in sombras])
        print(f"\n{nome}: +{len(ganhos)}/-{len(perdas)} sombra={media:.1f} "
              f"isca={isca(cenas_novas, escolhas, pool_fn):.4f} "
              f"mediana={palavras_medianas(cenas_novas, escolhas, pool_fn)}")
        print(f"  ganhos={ganhos}")
        print(f"  perdas={perdas}")
        print(f"  fora da sombra={sorted(exclusivos)}")
