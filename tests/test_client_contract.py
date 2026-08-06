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
    register_client("semteto", lambda modelo: _SemTeto())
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
            assert "invalid scheme" in str(erro)
        else:
            raise AssertionError("esperava ValueError para esquema inválido")
    try:
        register_client("x", "não chamável")
    except TypeError as erro:
        assert "must be callable" in str(erro)
    else:
        raise AssertionError("esperava TypeError para factory não chamável")


class _SemTeto:
    """Provedor que não modela teto de saída."""
    model = "sem-teto"

    def complete(self, system, user):
        return ""


def test_teto_de_saida_e_pedido_explicitamente():
    """O default é dimensionado para EXTRAÇÃO (~32 tokens) e cortaria uma frase."""
    from scene_memory.reader.clients import OllamaClient

    extracao = make_client("ollama:gemma4:12b")
    geracao = make_client("ollama:gemma4:12b", max_tokens=160)
    assert isinstance(extracao, OllamaClient)
    assert extracao.num_predict == 32
    assert geracao.num_predict == 160


def test_teto_encontra_o_nome_que_o_provedor_usa():
    """Ollama diz num_predict, OpenAI diz max_tokens — quem chama não devia
    precisar saber disso."""
    from scene_memory import set_token_budget

    class SoMaxTokens:
        model = "x"
        max_tokens = 32
        def complete(self, system, user): return ""

    assert set_token_budget(SoMaxTokens(), 200).max_tokens == 200


def test_provedor_sem_teto_erra_em_vez_de_ignorar():
    """Ignorar em silêncio devolveria a frase cortada — o defeito que o
    parâmetro existe para evitar."""
    try:
        make_client("semteto:x", max_tokens=200)
    except TypeError as erro:
        assert "truncated" in str(erro) or "silently ignored" in str(erro)
    else:
        raise AssertionError("esperava TypeError para provedor sem teto")


def test_teto_invalido_e_recusado():
    from scene_memory import set_token_budget
    for invalido in (0, -1, "muitos"):
        try:
            set_token_budget(_ClienteMinimo(), invalido)
        except (ValueError, TypeError):
            pass
        else:
            raise AssertionError(f"esperava erro para max_tokens={invalido!r}")


if __name__ == "__main__":
    for nome, funcao in sorted(dict(globals()).items()):
        if nome.startswith("test_"):
            funcao()
            print(f"ok {nome}")
    print("todos passaram")
