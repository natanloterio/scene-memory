"""Tests: adaptador e inspeção do chat de demo (demo/chat/).

Nada aqui toca o Ollama: cobre validação de fronteira, imutabilidade do
protocolo e a classificação de mudanças da cena — que é o que o painel mostra.

Run with `python3 tests/test_chat_demo.py` or pytest.
"""
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "demo" / "chat"))

from enunciado import e_so_pergunta, partes_assertivas
from inspecao import diferenca, instantaneo, resumo
from memoria import MemoriaDeConversa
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


def _memoria():
    return MemoriaDeConversa(Path(tempfile.mkdtemp()), PROTOCOLO_CONGELADO)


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


def test_registra_turno_recusa_texto_vazio():
    for vazio in ("", "   "):
        try:
            _memoria().registra_turno(vazio)
        except ValueError as erro:
            assert "vazio" in str(erro)
        else:
            raise AssertionError("esperava ValueError para turno vazio")


def test_registra_turno_recusa_falante_invalido():
    try:
        _memoria().registra_turno("oi", falante="sistema")
    except ValueError as erro:
        assert "falante" in str(erro)
    else:
        raise AssertionError("esperava ValueError para falante inválido")


def test_pergunta_nao_afirma_nada():
    """Regressão do defeito visto ao vivo: 'e como que se chama meu nome?' fez
    o extrator escrever (user, name, 'não informado'), que no turno seguinte
    virou o valor corrente e empurrou o nome verdadeiro para o histórico."""
    assert partes_assertivas("e como que se chama meu nome?") == ""
    assert e_so_pergunta("como que eu me chamo?") is True


def test_turno_misto_preserva_a_parte_afirmada():
    """Cortar o turno inteiro por conter '?' perderia o fato que ele afirma."""
    assert partes_assertivas("Fui ao médico ontem. O que você acha?") == "Fui ao médico ontem."
    assert e_so_pergunta("Fui ao médico ontem. O que você acha?") is False


def test_registra_turno_de_pergunta_nao_escreve_fato():
    """E não chega a chamar o modelo: sem parte assertiva, não há extração."""
    turno = _memoria().registra_turno("como que eu me chamo?")
    assert turno.fatos == ()


def test_responde_abstem_com_cena_vazia():
    """Sem cena não há a quem perguntar — e isso não pode virar chamada ao LLM
    nem exceção: o primeiro turno de qualquer conversa passa por aqui."""
    resposta = _memoria().responde("onde eu moro?")
    assert resposta.abstencao is True
    assert resposta.valor is None


def test_responde_recusa_pergunta_vazia():
    try:
        _memoria().responde("  ")
    except ValueError as erro:
        assert "vazia" in str(erro)
    else:
        raise AssertionError("esperava ValueError para pergunta vazia")


if __name__ == "__main__":
    for nome, funcao in sorted(dict(globals()).items()):
        if nome.startswith("test_"):
            funcao()
            print(f"ok {nome}")
    print("todos passaram")
