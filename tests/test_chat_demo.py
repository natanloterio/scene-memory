"""Tests: protocolo e inspeção do chat de demo (demo/chat/).

A mecânica de memória migrou para a biblioteca e é coberta em
test_scene_memory.py; aqui fica o que é do demo — o objeto de protocolo e a
classificação de mudanças que o painel mostra.

Run with `python3 tests/test_chat_demo.py` or pytest.
"""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "demo" / "chat"))

from inspecao import diferenca, instantaneo, resumo
from protocolo import PROTOCOLO_CONGELADO

from scene_memory.scene.scene import Scene, Slot, SlotValue
from scene_memory.types import MemoryUnit


def _cena(*valores_por_turno):
    """Cena de um slot só, com um SlotValue por (valor, turno)."""
    scene = Scene()
    chave = "ana|mora em"
    scene.slots[chave] = Slot(
        subject="ana", relation="mora em", key=chave,
        values=[SlotValue(obj=valor,
                          unit=MemoryUnit(id=f"t{turno}", text="", ts=turno))
                for valor, turno in valores_por_turno])
    return scene


def test_protocolo_com_devolve_copia_sem_mutar():
    rapido = PROTOCOLO_CONGELADO.com(passadas=1)
    assert rapido.passadas == 1
    assert PROTOCOLO_CONGELADO.passadas == 2
    assert rapido is not PROTOCOLO_CONGELADO


def test_protocolo_recusa_campo_desconhecido():
    """Erra alto: um typo em campo de protocolo mudaria silenciosamente nada e
    o usuário acharia que configurou."""
    try:
        PROTOCOLO_CONGELADO.com(passsadas=1)
    except ValueError as erro:
        assert "passsadas" in str(erro)
    else:
        raise AssertionError("esperava ValueError para campo desconhecido")


def test_instantaneo_traz_valor_atual_e_historico():
    foto = instantaneo(_cena(("Lisboa", 1), ("Porto", 3)))
    slot = foto["ana|mora em"]
    assert slot["valor_atual"] == "Porto"
    assert slot["turno_do_valor"] == 3
    assert [item["valor"] for item in slot["historico"]] == ["Lisboa"]


def test_diferenca_classifica_novo_atualizado_e_inalterado():
    antes = instantaneo(_cena(("Lisboa", 1)))
    depois = instantaneo(_cena(("Lisboa", 1), ("Porto", 3)))

    assert diferenca({}, antes) == {"ana|mora em": "novo"}
    assert diferenca(antes, depois) == {"ana|mora em": "atualizado"}
    assert diferenca(antes, antes) == {"ana|mora em": "inalterado"}


def test_resumo_conta_slots_e_atualizacoes():
    contadores = resumo(_cena(("Lisboa", 1), ("Porto", 3)))
    assert contadores["slots"] == 1
    assert contadores["com_valor"] == 1
    assert contadores["atualizados"] == 1


if __name__ == "__main__":
    for nome, funcao in sorted(dict(globals()).items()):
        if nome.startswith("test_"):
            funcao()
            print(f"ok {nome}")
    print("todos passaram")


def test_instantaneo_traz_valores_completos_para_inspecao():
    """O painel de inspeção precisa de TODOS os valores com origem: display,
    obj (o que o matcher vê), atual/superado, falante e texto da unidade."""
    scene = _cena(("lisboa", 1), ("porto", 7))
    registro = instantaneo(scene)["ana|mora em"]

    valores = registro["valores"]
    assert [v["display"] for v in valores] == ["lisboa", "porto"]
    assert [v["atual"] for v in valores] == [False, True]
    assert [v["turno"] for v in valores] == [1, 7]
    assert valores[0]["unidade"] == "t1"
    # todo valor carrega o obj — no helper não há reparo, então obj == display
    assert valores[1]["obj"] == "porto"
    assert "falante" in valores[0] and "texto_origem" in valores[0]


def test_instantaneo_serializa_metadata_do_slot():
    """Metadata vai para o painel; o que não for serializável vira str()."""
    scene = _cena(("porto", 1))
    slot = scene.slots["ana|mora em"]
    slot.metadata["type"] = "location"
    slot.metadata["fonte"] = object()

    registro = instantaneo(scene)["ana|mora em"]
    assert registro["metadata"]["type"] == "location"
    assert isinstance(registro["metadata"]["fonte"], str)

    import json
    json.dumps(instantaneo(scene))     # o instantâneo inteiro é serializável


# ---------------------------------------------------------------- achado 14
# O VAZAMENTO DA PERGUNTA (demo/chat/ACHADOS.md, achado 14). remember() guarda
# `spoken.asserted or clean` na unidade: num turno só-pergunta o fallback põe a
# PERGUNTA INTEIRA no texto da unidade. Naquele turno nada é extraído (o guard
# funciona), mas a unidade envenenada fica — e a re-extração POR CONVERSA do
# turno seguinte lê todas as unidades e extrai fato da pergunta. Observado em
# produção: t6 "Quando for que eu ligue o meu cão para passear?" virou o fato
# (user, action performed, "ligue o meu cão para passear") no cache v4x2.
# xfail(strict=True): quando o furo fechar, isto XPASSa e força remover a marca.
import pytest


@pytest.mark.xfail(
    strict=True,
    reason="achado 14: turno só-pergunta guarda a pergunta no texto da unidade "
           "(spoken.asserted or clean) e a re-extração por conversa a lê")
def test_turno_so_pergunta_nao_deixa_a_pergunta_na_unidade(tmp_path):
    from scene_memory import SceneMemory

    class ClienteMudo:
        """Nunca deve ser chamado: só-pergunta não extrai, e arbitrate=False
        separa por pontuação."""
        model = "mudo"

        def complete(self, system, user):
            raise AssertionError("turno só-pergunta não deveria chamar o modelo")

    memoria = SceneMemory(tmp_path, ClienteMudo(), conversation_id="t")
    memoria.remember("qual é o meu nome?", arbitrate=False)
    unidade = memoria._units[-1]
    assert "qual é o meu nome" not in unidade.text, (
        "a pergunta vazou para o texto da unidade — é o que a re-extração "
        "por conversa lê no turno seguinte")
