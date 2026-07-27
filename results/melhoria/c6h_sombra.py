"""Controle de SOMBRA: quanto do ganho de um candidato é só 'mais texto'?

Para cada pergunta, monta uma resposta-sombra = resposta da baseline + valores de
slots SORTEADOS da mesma cena, até o mesmo número de palavras da resposta do
candidato. Se a sombra recupera tanto quanto o candidato, o mecanismo não está
escolhendo o slot certo — está diluindo o valor até conter a resposta.
"""
import random
import sys

sys.path.insert(0, "/tmp/claude-1000/-media-loterio-workspace-workspace-research/526f1153-7f7f-4165-a156-0f8a5de9dd53/scratchpad")
from c6h_base import acertos, carrega_cenas, carrega_escolhas, resposta   # noqa: E402
from c6h_irmaos import CANDIDATOS as IRMAOS                               # noqa: E402
from c6h_pool import CANDIDATOS as POOLS                                  # noqa: E402

from scene_memory.eval.e2e import obj_match                               # noqa: E402
from scene_memory.scene.query import merged_pool, _COTEMPORAL_SEP         # noqa: E402


def sombra_acertos(cenas, escolhas, pool_fn, semente):
    rng = random.Random(semente)
    saida = {}
    for exemplo, scene in cenas:
        escolha = escolhas.get(exemplo.id)
        if escolha is None:
            continue
        base_resp = resposta(scene, escolha, exemplo.query, merged_pool)
        cand_resp = resposta(scene, escolha, exemplo.query, pool_fn)
        if base_resp is None or cand_resp is None:
            saida[exemplo.id] = False
            continue
        alvo = len(cand_resp.split())
        partes = [base_resp]
        total = len(base_resp.split())
        outros = [valor.obj for chave, slot in scene.slots.items()
                  if chave != escolha.slot_key for valor in slot.values]
        rng.shuffle(outros)
        for obj in outros:
            if total >= alvo:
                break
            partes.append(obj)
            total += len(obj.split())
        sombra = _COTEMPORAL_SEP.join(partes)
        saida[exemplo.id] = obj_match(sombra, exemplo.gold_answer or "")
    return saida


if __name__ == "__main__":
    cenas = carrega_cenas()
    escolhas = carrega_escolhas()
    base = acertos(cenas, escolhas)
    todos = {**POOLS, **IRMAOS}
    alvos = sys.argv[1:] or ["S1_cobertura", "S2_l3c5", "S4n_overlap1_nucleo",
                             "S0b_teto_overlap1", "S3_numeral", "P1_medidas"]
    for nome in alvos:
        pool_fn = todos[nome]
        novos = acertos(cenas, escolhas, pool_fn)
        ganhos = sorted(i for i, ok in novos.items() if ok and not base.get(i))
        sombras = []
        for semente in (1, 2, 3):
            s = sombra_acertos(cenas, escolhas, pool_fn, semente)
            sombras.append(sorted(i for i, ok in s.items() if ok and not base.get(i)))
        media = sum(len(g) for g in sombras) / len(sombras)
        print(f"{nome}: candidato +{len(ganhos)} | sombra media +{media:.1f} "
              f"({[len(g) for g in sombras]})")
        exclusivos = set(ganhos) - set().union(*[set(g) for g in sombras])
        print(f"  ganhos que a sombra NAO alcanca: {sorted(exclusivos)}")
