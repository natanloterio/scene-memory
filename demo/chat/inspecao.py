"""Cena -> estrutura serializável, com o que mudou de um turno para o outro.

Mostra `SlotValue.display` — o núcleo que o extrator copiou —, não `obj`, que é
o valor enriquecido para casar com o matcher lexical e arrasta a oração de
origem inteira.

O ponto do demo é justamente este: ver a cena se formar. O eval só reporta
acerto agregado; aqui dá para acompanhar cada slot nascendo, recebendo valor
novo e sendo supersedido, e de qual turno cada coisa veio.
"""
from scene_memory import Scene


def instantaneo(cena: Scene) -> dict:
    """Foto serializável da cena: um registro por slot, ordenado por chave."""
    slots = {}
    for chave, slot in sorted(cena.slots.items()):
        atual = slot.current
        slots[chave] = {
            "sujeito": slot.subject,
            "relacao": slot.relation,
            "valor_atual": atual.display if atual else None,
            "turno_do_valor": atual.unit.ts if atual else None,
            "historico": [{"valor": anterior.display, "turno": anterior.unit.ts}
                          for anterior in sorted(slot.superseded,
                                                 key=lambda valor: valor.unit.ts)],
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
