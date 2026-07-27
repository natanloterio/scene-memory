"""Base da fase de hipóteses do ciclo 6: carrega a bancada e reproduz a baseline."""
import json
import sys
from pathlib import Path

RAIZ = Path("/media/loterio/workspace/workspace/research/scene-memory")
sys.path.insert(0, str(RAIZ))

from eval.bancada_replay import (BANCADA_DIR, MERGE_SIM, Escolha, carrega_cenas,  # noqa: E402
                                 valida_bancada)
from scene_memory.eval.e2e import obj_match                                        # noqa: E402
from scene_memory.scene.query import merged_pool, pick_from_pool, resolve_query_merged  # noqa: E402


def carrega_escolhas(semente: int = 42) -> dict[str, Escolha]:
    salvo = json.loads((BANCADA_DIR / f"escolhas.seed{semente}.json").read_text())
    return {registro["id_questao"]: Escolha(**registro)
            for registro in salvo["escolhas"]}


def resposta(scene, escolha, query, pool_fn=merged_pool, pick_fn=pick_from_pool):
    if escolha.slot_key is not None:
        slot = scene.slots.get(escolha.slot_key)
        if slot is None:
            raise KeyError(escolha.slot_key)
        escolhido = pick_fn(pool_fn(scene, slot, MERGE_SIM), query, True)
        return escolhido.obj if escolhido else None
    if escolha.none_explicito:
        return None
    escolhido = resolve_query_merged(scene, query, merge_sim=MERGE_SIM, prev_aware=True)
    return escolhido.obj if escolhido else None


def acertos(cenas, escolhas, pool_fn=merged_pool, pick_fn=pick_from_pool):
    saida = {}
    for exemplo, scene in cenas:
        escolha = escolhas.get(exemplo.id)
        if escolha is None:
            continue
        resp = resposta(scene, escolha, exemplo.query, pool_fn, pick_fn)
        saida[exemplo.id] = bool(resp is not None
                                 and obj_match(resp, exemplo.gold_answer or ""))
    return saida


if __name__ == "__main__":
    cenas = carrega_cenas()
    escolhas = carrega_escolhas()
    base = acertos(cenas, escolhas)
    conc = valida_bancada(base, RAIZ / "results/melhoria/l3c3_conv_rows.json")
    print(f"cenas={len(cenas)} escolhas={len(escolhas)} acertos={sum(base.values())} "
          f"concordancia={conc:.4f}")
