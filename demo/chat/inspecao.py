"""Cena -> estrutura serializável, com o que mudou de um turno para o outro.

A tabela do painel mostra `SlotValue.display` — o núcleo que o extrator
copiou. Para INSPEÇÃO, cada slot também carrega os valores completos: o
`display`, o `obj` (o valor enriquecido para casar com o matcher lexical, que
arrasta a oração de origem), o `core` cru, e a unidade que afirmou cada um —
falante, turno e o texto assertivo de onde o fato veio. É o que permite,
durante um teste da webui, responder "por que a cena diz isso?" sem abrir o
Python.

O ponto do demo é justamente este: ver a cena se formar. O eval só reporta
acerto agregado; aqui dá para acompanhar cada slot nascendo, recebendo valor
novo e sendo supersedido, e de qual turno cada coisa veio.
"""
from scene_memory import Scene


def _valor(slot_value, atual: bool) -> dict:
    """Um SlotValue serializado por inteiro, para o painel de inspeção."""
    unidade = slot_value.unit
    return {
        "display": slot_value.display,
        "obj": slot_value.obj,
        "core": slot_value.core,
        "atual": atual,
        "turno": unidade.ts,
        "falante": getattr(unidade, "speaker", "") or "",
        "unidade": unidade.id,
        "texto_origem": getattr(unidade, "text", "") or "",
    }


def _metadata(slot) -> dict:
    """Metadata do slot, com fallback para str() no que não for serializável."""
    saida = {}
    for chave, valor in (getattr(slot, "metadata", None) or {}).items():
        if isinstance(valor, (str, int, float, bool)) or valor is None:
            saida[chave] = valor
        else:
            saida[chave] = str(valor)
    return saida


def instantaneo(cena: Scene) -> dict:
    """Foto serializável da cena: um registro por slot, ordenado por chave.

    `valor_atual`/`turno_do_valor`/`historico` são a visão compacta da tabela
    (e o contrato de `diferenca`); `valores` é a visão completa da inspeção —
    todos os SlotValue em ordem cronológica, atual e superados, com origem.
    """
    slots = {}
    for chave, slot in sorted(cena.slots.items()):
        atual = slot.current
        valores = sorted(slot.values, key=lambda valor: valor.unit.ts)
        slots[chave] = {
            "sujeito": slot.subject,
            "relacao": slot.relation,
            "valor_atual": atual.display if atual else None,
            "turno_do_valor": atual.unit.ts if atual else None,
            "historico": [{"valor": anterior.display, "turno": anterior.unit.ts}
                          for anterior in sorted(slot.superseded,
                                                 key=lambda valor: valor.unit.ts)],
            "valores": [_valor(v, atual=(v is atual)) for v in valores],
            "metadata": _metadata(slot),
        }
    return slots


def diferenca(anterior: dict, atual: dict) -> dict:
    """Classifica cada slot do instantâneo novo contra o anterior.

    'novo'         — a chave não existia;
    'atualizado'   — existia com outro valor atual (supersessão);
    'inalterado'   — nada mudou.
    Slots que somem não são classificados: a cena é reconstruída a partir de
    todos os turnos, então desaparecimento indicaria bug, não evolução.
    """
    classificacao = {}
    for chave, registro in atual.items():
        if chave not in anterior:
            classificacao[chave] = "novo"
        elif anterior[chave]["valor_atual"] != registro["valor_atual"]:
            classificacao[chave] = "atualizado"
        else:
            classificacao[chave] = "inalterado"
    return classificacao


def resumo(cena: Scene) -> dict:
    """Contadores de uma linha, para o cabeçalho do painel."""
    return {
        "slots": len(cena.slots),
        "com_valor": sum(1 for slot in cena.slots.values() if slot.current),
        "atualizados": len(cena.conflicts()),
        "sem_valor": len(cena.open_slots()),
    }
