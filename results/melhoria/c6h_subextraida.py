"""Unidade SUB-EXTRAÍDA: muito texto, poucas triplas -> o resíduo volta ao valor."""
import sys

sys.path.insert(0, "/tmp/claude-1000/-media-loterio-workspace-workspace-research/526f1153-7f7f-4165-a156-0f8a5de9dd53/scratchpad")
from c6h_base import acertos, carrega_cenas, carrega_escolhas, resposta  # noqa: E402
from c6h_pool import isca, palavras_medianas                            # noqa: E402
from c6h_residuo import _cobertas, _frases                              # noqa: E402

from scene_memory.eval.e2e import obj_match                             # noqa: E402
from scene_memory.scene.query import merged_pool, _COTEMPORAL_SEP       # noqa: E402
from scene_memory.scene.scene import Scene, Slot, SlotValue             # noqa: E402
from scene_memory.scene.value_repair import _stems                      # noqa: E402

INSTAVEIS = set(__import__("json").load(open(
    "/media/loterio/workspace/workspace/research/scene-memory/results/melhoria/"
    "variancia_seletor_l3.json"))["ids_instaveis"])


def cena_com_residuo(scene: Scene, limiar: int) -> Scene:
    objs_por_unidade: dict[str, list[str]] = {}
    for slot in scene.slots.values():
        for valor in slot.values:
            objs_por_unidade.setdefault(valor.unit.id, []).append(valor.obj)
    residuo_por_unidade = {}
    for slot in scene.slots.values():
        for valor in slot.values:
            unidade = valor.unit
            if unidade.id in residuo_por_unidade:
                continue
            objetos = objs_por_unidade[unidade.id]
            if len(unidade.text) / max(1, len(objetos)) < limiar:
                residuo_por_unidade[unidade.id] = ""
                continue
            frases = _frases(unidade.text)
            cobertas = _cobertas(unidade.text, objetos)
            residuo_por_unidade[unidade.id] = " ".join(
                frase for indice, frase in enumerate(frases) if indice not in cobertas)
    nova = Scene()
    for chave, slot in scene.slots.items():
        valores = []
        for valor in slot.values:
            residuo = residuo_por_unidade.get(valor.unit.id, "")
            obj = valor.obj
            if residuo and not _stems(residuo) <= _stems(obj):
                obj = f"{obj}{_COTEMPORAL_SEP}{residuo.lower()}"
            valores.append(SlotValue(obj=obj, unit=valor.unit))
        nova.slots[chave] = Slot(subject=slot.subject, relation=slot.relation,
                                 key=chave, values=valores)
    return nova


if __name__ == "__main__":
    cenas = carrega_cenas()
    escolhas = carrega_escolhas()
    base = acertos(cenas, escolhas)
    for limiar in (400, 800, 1600, 3200):
        novas, saida = [], {}
        for exemplo, scene in cenas:
            escolha = escolhas.get(exemplo.id)
            cena = cena_com_residuo(scene, limiar)
            novas.append((exemplo, cena))
            resp = resposta(cena, escolha, exemplo.query)
            saida[exemplo.id] = bool(resp is not None
                                     and obj_match(resp, exemplo.gold_answer or ""))
        ganhos = sorted(i for i, ok in saida.items() if ok and not base.get(i))
        perdas = sorted(i for i, ok in saida.items() if not ok and base.get(i))
        print(f"\nlimiar={limiar} chars/tripla: +{len(ganhos)}/-{len(perdas)} "
              f"ESTAVEIS +{len([g for g in ganhos if g not in INSTAVEIS])}/"
              f"-{len([p for p in perdas if p not in INSTAVEIS])} "
              f"isca={isca(novas, escolhas, merged_pool):.4f} "
              f"mediana={palavras_medianas(novas, escolhas, merged_pool)}")
        print(f"  ganhos={ganhos}")
        print(f"  perdas={perdas}")
