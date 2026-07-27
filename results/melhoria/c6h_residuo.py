"""Lente do RESÍDUO DE EXTRAÇÃO: frases da unidade que nenhuma tripla cobriu.

Dimensiona o padrão 1 do diagnóstico (o fato existe no texto e não virou valor).
Duas contas, a segunda é a que importa:
  (a) o gold vive numa frase não coberta de ALGUMA unidade da cena (lente de
      portador — já enganou o loop duas vezes);
  (b) o gold vive numa frase não coberta da unidade que sustenta o slot que o
      seletor REALMENTE escolheu (recuperável sem mudar a escolha).
"""
import sys

sys.path.insert(0, "/tmp/claude-1000/-media-loterio-workspace-workspace-research/526f1153-7f7f-4165-a156-0f8a5de9dd53/scratchpad")
from c6h_base import acertos, carrega_cenas, carrega_escolhas             # noqa: E402

from scene_memory.eval.e2e import obj_match                              # noqa: E402
from scene_memory.scene.value_repair import (_SENTENCE_END, _coverage,   # noqa: E402
                                             _tokens)


def _frases(texto: str) -> list[str]:
    saida = []
    for linha in (texto or "").split("\n"):
        saida.extend(frase.strip() for frase in _SENTENCE_END.split(linha) if frase.strip())
    return saida


def _cobertas(texto: str, objetos: list[str]) -> set[int]:
    frases = _frases(texto)
    cobertas = set()
    for obj in objetos:
        tokens = _tokens(obj)
        if not tokens:
            continue
        melhor, melhor_cob = None, 0.0
        for indice, frase in enumerate(frases):
            cob = _coverage(frase, tokens)
            if cob > melhor_cob:
                melhor, melhor_cob = indice, cob
        if melhor is not None and melhor_cob >= 0.5:
            cobertas.add(melhor)
    return cobertas


if __name__ == "__main__":
    cenas = carrega_cenas()
    escolhas = carrega_escolhas()
    base = acertos(cenas, escolhas)
    falhas = [(exemplo, scene) for exemplo, scene in cenas if not base.get(exemplo.id)]
    portador, no_slot_escolhido = [], []
    for exemplo, scene in falhas:
        gold = exemplo.gold_answer or ""
        escolha = escolhas.get(exemplo.id)
        objs_por_unidade: dict[str, list[str]] = {}
        unidade_por_id = {}
        for slot in scene.slots.values():
            for valor in slot.values:
                objs_por_unidade.setdefault(valor.unit.id, []).append(valor.obj)
                unidade_por_id[valor.unit.id] = valor.unit
        achou_qualquer = achou_escolhido = False
        unidades_do_escolhido = set()
        if escolha and escolha.slot_key and escolha.slot_key in scene.slots:
            unidades_do_escolhido = {v.unit.id for v in scene.slots[escolha.slot_key].values}
        for unit_id, objetos in objs_por_unidade.items():
            unidade = unidade_por_id[unit_id]
            frases = _frases(unidade.text)
            cobertas = _cobertas(unidade.text, objetos)
            residuo = [frase for indice, frase in enumerate(frases) if indice not in cobertas]
            if any(obj_match(frase, gold) for frase in residuo):
                achou_qualquer = True
                if unit_id in unidades_do_escolhido:
                    achou_escolhido = True
        if achou_qualquer:
            portador.append(exemplo.id)
        if achou_escolhido:
            no_slot_escolhido.append(exemplo.id)
    print(f"falhas={len(falhas)}")
    print(f"(a) gold em frase NAO COBERTA de alguma unidade: {len(portador)}")
    print(f"(b) ... da unidade do slot ESCOLHIDO: {len(no_slot_escolhido)}")
    print("    ids(b) =", sorted(no_slot_escolhido))
