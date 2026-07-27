"""Fecho: variantes do portão de item, sombra honesta e as uniões finalistas."""
import re
import sys

sys.path.insert(0, "/tmp/claude-1000/-media-loterio-workspace-workspace-research/526f1153-7f7f-4165-a156-0f8a5de9dd53/scratchpad")
from c6h_base import acertos, carrega_cenas, carrega_escolhas, resposta   # noqa: E402
from c6h_cotemp import faz as faz_cotemp                                  # noqa: E402
from c6h_item import (_MARCADOR, _anexa, _item_gateado, _linha_de_origem,  # noqa: E402
                      cena_com_valores)
from c6h_pool import _coalesce_medidas, isca, palavras_medianas, _nucleo   # noqa: E402
from c6h_sombra import sombra_acertos                                     # noqa: E402

from scene_memory.eval.e2e import obj_match                               # noqa: E402
from scene_memory.scene.query import (_coalesce_cotemporal, _coalesce_disjoint,  # noqa: E402
                                      _relation_sim, merged_pool)
from scene_memory.scene import canon                                      # noqa: E402
from scene_memory.scene.scene import SlotValue                            # noqa: E402
from scene_memory.scene.value_repair import _coverage, _tokens            # noqa: E402

FALANTES = {"user", "assistant"}
INSTAVEIS = set(__import__("json").load(open(
    "/media/loterio/workspace/workspace/research/scene-memory/results/melhoria/"
    "variancia_seletor_l3.json"))["ids_instaveis"])

_CABECA_TRAVESSAO = re.compile(r"^(?P<cabeca>[^:—–-]{2,60})\s*[:—–-]\s+(?P<corpo>.+)$")


def _item_ou_cabecalho(_subject, _relation, obj, texto):
    """Item de enumeração (marcador) OU linha 'cabeçalho — corpo' cujo cabeçalho
    é o próprio núcleo do valor: em ambos o extrator guardou o título do item e
    descartou o corpo."""
    linha = _linha_de_origem(_nucleo(obj), texto)
    if linha is None:
        return obj
    if _MARCADOR.match(linha):
        return _anexa(obj, _MARCADOR.sub("", linha))
    partes = _CABECA_TRAVESSAO.match(linha)
    if partes and _coverage(partes.group("cabeca"), _tokens(_nucleo(obj))) >= 0.5:
        return _anexa(obj, partes.group("corpo"))
    return obj


def _core(valor):
    nucleo = _nucleo(valor.obj)
    return valor if nucleo == valor.obj else SlotValue(obj=nucleo, unit=valor.unit)


def pool_cotemp_falante(scene, best, merge_sim):
    """Irmão FALANTE co-temporal (mesmo ts) com sinal de relação entra pelo núcleo."""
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
        elif best_subject in FALANTES and relation & best_relation:
            pool.extend(_core(valor) for valor in slot.values
                        if valor.unit.ts in ts_do_best)
    chronological = sorted(pool, key=lambda value: value.unit.ts)
    return _coalesce_disjoint(_coalesce_cotemporal(chronological))


def pool_cotemp_falante_medidas(scene, best, merge_sim):
    return _coalesce_medidas(pool_cotemp_falante(scene, best, merge_sim))


def pool_medidas(scene, best, merge_sim):
    return _coalesce_medidas(merged_pool(scene, best, merge_sim))


def avalia(cenas, escolhas, base, nome, transforma, pool_fn):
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
    ganhos = sorted(i for i, ok in saida.items() if ok and not base.get(i))
    perdas = sorted(i for i, ok in saida.items() if not ok and base.get(i))
    # sombra contra a cena ORIGINAL: mede se o mesmo tanto de texto tirado de
    # slots sorteados recuperaria o mesmo (padding vs mecanismo)
    sombras = []
    for semente in (1, 2, 3):
        alvo_len = {}
        for exemplo, cena in novas:
            escolha = escolhas.get(exemplo.id)
            resp = resposta(cena, escolha, exemplo.query, pool_fn)
            alvo_len[exemplo.id] = len(resp.split()) if resp else 0
        sombras.append(_sombra(cenas, escolhas, base, alvo_len, semente))
    media = sum(len(s) for s in sombras) / 3
    exclusivos = sorted(set(ganhos) - set().union(*[set(s) for s in sombras]))
    print(f"\n{nome}: +{len(ganhos)}/-{len(perdas)}  "
          f"ESTAVEIS +{len([g for g in ganhos if g not in INSTAVEIS])}/"
          f"-{len([p for p in perdas if p not in INSTAVEIS])}  "
          f"sombra={media:.1f} isca={isca(novas, escolhas, pool_fn):.4f} "
          f"mediana={palavras_medianas(novas, escolhas, pool_fn)}")
    print(f"  ganhos={ganhos}")
    print(f"  perdas={perdas}")
    print(f"  fora da sombra={exclusivos}")


def _sombra(cenas, escolhas, base, alvo_len, semente):
    import random
    rng = random.Random(semente)
    ganhos = []
    for exemplo, scene in cenas:
        escolha = escolhas.get(exemplo.id)
        if escolha is None or base.get(exemplo.id):
            continue
        resp = resposta(scene, escolha, exemplo.query, merged_pool)
        if resp is None:
            continue
        partes, total = [resp], len(resp.split())
        outros = [valor.obj for chave, slot in scene.slots.items()
                  if chave != escolha.slot_key for valor in slot.values]
        rng.shuffle(outros)
        for obj in outros:
            if total >= alvo_len.get(exemplo.id, 0):
                break
            partes.append(obj)
            total += len(obj.split())
        if obj_match("; ".join(partes), exemplo.gold_answer or ""):
            ganhos.append(exemplo.id)
    return ganhos


if __name__ == "__main__":
    cenas = carrega_cenas()
    escolhas = carrega_escolhas()
    base = acertos(cenas, escolhas)
    avalia(cenas, escolhas, base, "V1_item", _item_gateado, merged_pool)
    avalia(cenas, escolhas, base, "W1_item_ou_cabecalho", _item_ou_cabecalho, merged_pool)
    avalia(cenas, escolhas, base, "H1_item+cotemp_falante", _item_gateado, pool_cotemp_falante)
    avalia(cenas, escolhas, base, "H1b_+medidas", _item_gateado, pool_cotemp_falante_medidas)
    avalia(cenas, escolhas, base, "H2_item+medidas", _item_gateado, pool_medidas)
    avalia(cenas, escolhas, base, "H2b_W1+medidas", _item_ou_cabecalho, pool_medidas)
    avalia(cenas, escolhas, base, "H3_W1+cotemp+medidas", _item_ou_cabecalho,
           pool_cotemp_falante_medidas)
