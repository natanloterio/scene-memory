"""PADRÃO 1: o extrator guarda o CABEÇALHO do item enumerado e joga fora o corpo.

Candidatos de VALOR (chave de slot intacta, cena reconstruída com valores novos).
Todos medidos contra a escolha real do seletor + sombra + isca.
"""
import re
import sys

sys.path.insert(0, "/tmp/claude-1000/-media-loterio-workspace-workspace-research/526f1153-7f7f-4165-a156-0f8a5de9dd53/scratchpad")
from c6h_base import acertos, carrega_cenas, carrega_escolhas, resposta   # noqa: E402
from c6h_pool import isca, palavras_medianas, _nucleo                     # noqa: E402

from scene_memory.eval.e2e import obj_match                              # noqa: E402
from scene_memory.scene.query import merged_pool, _COTEMPORAL_SEP        # noqa: E402
from scene_memory.scene.scene import Scene, Slot, SlotValue              # noqa: E402
from scene_memory.scene.value_repair import _coverage, _stems, _tokens   # noqa: E402

# marcador de item de enumeração: bullet, "N." ou "N)" no início da linha
_MARCADOR = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")
_MIN_COBERTURA = 0.5


def _linha_de_origem(nucleo: str, texto: str) -> str | None:
    tokens = _tokens(nucleo)
    if not tokens:
        return None
    melhor, melhor_cob = None, 0.0
    for linha in (texto or "").split("\n"):
        cob = _coverage(linha, tokens)
        if cob > melhor_cob:
            melhor, melhor_cob = linha.strip(), cob
    return melhor if melhor_cob >= _MIN_COBERTURA else None


def _anexa(obj: str, trecho: str | None) -> str:
    if not trecho or _stems(trecho) <= _stems(obj):
        return obj
    return f"{obj}{_COTEMPORAL_SEP}{trecho.lower()}"


def _item_gateado(_subject, _relation, obj, texto):
    """Só quando a linha de origem é um ITEM DE ENUMERAÇÃO (marcador) — o
    extrator emitiu o cabeçalho do item e descartou o corpo."""
    linha = _linha_de_origem(_nucleo(obj), texto)
    if linha is None or not _MARCADOR.match(linha):
        return obj
    return _anexa(obj, _MARCADOR.sub("", linha))


def _linha_sempre(_subject, _relation, obj, texto):
    linha = _linha_de_origem(_nucleo(obj), texto)
    return _anexa(obj, _MARCADOR.sub("", linha)) if linha else obj


def _cabecalho_gateado(_subject, _relation, obj, texto):
    """Item de enumeração E o núcleo cobre só o COMEÇO do item (é o cabeçalho:
    o núcleo cabe nos primeiros tokens do corpo do item)."""
    linha = _linha_de_origem(_nucleo(obj), texto)
    if linha is None or not _MARCADOR.match(linha):
        return obj
    corpo = _MARCADOR.sub("", linha)
    nucleo_tokens = _tokens(_nucleo(obj))
    cabeca = " ".join(corpo.split()[: max(2, 2 * len(nucleo_tokens))])
    if _coverage(cabeca, nucleo_tokens) < _MIN_COBERTURA:
        return obj
    return _anexa(obj, corpo)


CANDIDATOS = {
    "V1_item_gateado": _item_gateado,
    "V2_linha_sempre": _linha_sempre,
    "V3_cabecalho_gateado": _cabecalho_gateado,
}


def cena_com_valores(scene, transforma):
    nova = Scene()
    for chave, slot in scene.slots.items():
        nova.slots[chave] = Slot(
            subject=slot.subject, relation=slot.relation, key=chave,
            values=[SlotValue(obj=transforma(slot.subject, slot.relation,
                                             valor.obj, valor.unit.text),
                              unit=valor.unit)
                    for valor in slot.values])
    return nova


def acertos_valor(cenas, escolhas, transforma):
    saida = {}
    for exemplo, scene in cenas:
        escolha = escolhas.get(exemplo.id)
        if escolha is None:
            continue
        resp = resposta(cena_com_valores(scene, transforma), escolha, exemplo.query)
        saida[exemplo.id] = bool(resp is not None
                                 and obj_match(resp, exemplo.gold_answer or ""))
    return saida


def relatorio(cenas, escolhas, base, nome, transforma):
    novos = acertos_valor(cenas, escolhas, transforma)
    ganhos = sorted(i for i, ok in novos.items() if ok and not base.get(i))
    perdas = sorted(i for i, ok in novos.items() if not ok and base.get(i))
    cenas_novas = [(exemplo, cena_com_valores(scene, transforma))
                   for exemplo, scene in cenas]
    print(f"\n{nome}: +{len(ganhos)}/-{len(perdas)} "
          f"isca={isca(cenas_novas, escolhas, merged_pool):.4f} "
          f"mediana={palavras_medianas(cenas_novas, escolhas, merged_pool)}")
    print(f"  ganhos={ganhos}")
    print(f"  perdas={perdas}")
    return cenas_novas, ganhos


if __name__ == "__main__":
    cenas = carrega_cenas()
    escolhas = carrega_escolhas()
    base = acertos(cenas, escolhas)
    print(f"BASE isca={isca(cenas, escolhas, merged_pool):.4f} "
          f"mediana={palavras_medianas(cenas, escolhas, merged_pool)}")
    for nome, transforma in CANDIDATOS.items():
        relatorio(cenas, escolhas, base, nome, transforma)
