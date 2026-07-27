"""Tests: o contrato do cliente de LLM e a fábrica aberta a outros provedores.

Uma biblioteca de memória que só fala com dois provedores obriga todo mundo a
contornar a fábrica. E um contrato implícito obriga a engenharia reversa.

Run with `python3 tests/test_client_contract.py` or pytest.
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory import LLMClient, SceneMemory, check_client, register_client
from scene_memory.reader.clients import make_client


class _ClienteMinimo:
    """O mínimo do contrato: nem seed nem num_predict — como o OpenAIClient."""
    model = "meu-modelo"

    def complete(self, system, user):
        return ""


class _SemModel:
    def complete(self, system, user):
        return ""


class _SemComplete:
    model = "x"


def test_cliente_minimo_cumpre_o_contrato():
    """seed e num_predict são honrados se existirem, nunca exigidos."""
    assert isinstance(_ClienteMinimo(), LLMClient)
    check_client(_ClienteMinimo())          # não levanta


def test_falta_nomeada_em_vez_de_attributeerror_la_dentro():
    for classe, esperado in ((_SemModel, "model"), (_SemComplete, "complete")):
        try:
            check_client(classe())
        except TypeError as erro:
            assert esperado in str(erro)
        else:
            raise AssertionError(f"esperava TypeError citando {esperado}")


def test_scene_memory_valida_o_cliente_na_construcao():
    """Falhar aqui, e não no meio da montagem do nome do arquivo de cache."""
    try:
        SceneMemory(Path(tempfile.mkdtemp()), _SemModel())
    except TypeError as erro:
        assert "model" in str(erro)
    else:
        raise AssertionError("esperava TypeError para cliente incompleto")


def test_provedor_registrado_fica_disponivel_na_fabrica():
    register_client("meuprovedor", lambda modelo: _ClienteMinimo())
    cliente = make_client("meuprovedor:qualquer")
    assert isinstance(cliente, _ClienteMinimo)


def test_esquema_desconhecido_lista_os_conhecidos():
    try:
        make_client("inexistente:x")
    except ValueError as erro:
        assert "ollama" in str(erro) and "register_client" in str(erro)
    else:
        raise AssertionError("esperava ValueError para esquema desconhecido")


def test_registro_recusa_esquema_ou_factory_invalidos():
    for esquema in ("", "com:dois-pontos"):
        try:
            register_client(esquema, lambda modelo: None)
        except ValueError as erro:
            assert "esquema" in str(erro)
        else:
            raise AssertionError("esperava ValueError para esquema inválido")
    try:
        register_client("x", "não chamável")
    except TypeError as erro:
        assert "chamável" in str(erro)
    else:
        raise AssertionError("esperava TypeError para factory não chamável")


if __name__ == "__main__":
    for nome, funcao in sorted(dict(globals()).items()):
        if nome.startswith("test_"):
            funcao()
            print(f"ok {nome}")
    print("todos passaram")
