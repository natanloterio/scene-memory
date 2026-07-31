"""A chave de cache tem de mudar quando QUALQUER coisa que muda a saida muda.

Este arquivo existe por causa de uma familia de defeito que apareceu CINCO
vezes em 2026-07-31, sempre igual: a chave de cache era uma lista de parametros
mantida a mao, alguem acrescentava um parametro novo e esquecia de inclui-lo na
chave. Cada esquecimento fez uma execucao reler em silencio respostas
produzidas com OUTRA configuracao, e publicar a mistura como resultado.

Os cinco: o teto de saida (num_predict), o nome do arquivo de prompt, o modo de
raciocinio (think), o numero de sessoes (--k), e por fim o texto de instrucao do
proprio juiz construido para conferir os outros.

`request_fingerprint` deriva a chave do PEDIDO REAL em vez de uma lista. O teste
que importa aqui e' o parametrizado: ele varre os parametros do cliente e exige
que cada um mova a chave. Um parametro novo que nao mova nao e' pego por ele —
por isso o outro teste, que compara a chave contra o payload inteiro: qualquer
campo novo no pedido entra na chave por construcao.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.reader.clients import (  # noqa: E402
    OllamaClient, request_fingerprint,
)

BASE = dict(model="gemma4:12b", num_predict=1024, temperature=0.0, seed=42)


def _fp(**mudanca) -> str:
    return request_fingerprint(OllamaClient(**{**BASE, **mudanca}),
                               mudanca.pop("_system", "instrucao"),
                               mudanca.pop("_user", "entrada"))


def _fp_texto(system: str, user: str) -> str:
    return request_fingerprint(OllamaClient(**BASE), system, user)


# -- o teste central: cada parametro move a chave ------------------------------

@pytest.mark.parametrize("rotulo,mudanca", [
    ("modelo", {"model": "outro:7b"}),
    ("teto de saida", {"num_predict": 2048}),
    ("temperatura", {"temperature": 0.7}),
    ("semente", {"seed": 7}),
    ("semente removida", {"seed": None}),
    ("raciocinio ligado", {"think": True}),
])
def test_parametro_do_cliente_muda_a_chave(rotulo, mudanca):
    assert _fp(**mudanca) != _fp(), f"{rotulo} nao mudou a chave de cache"


def test_texto_da_instrucao_muda_a_chave():
    """O quinto defeito: reescrevi o prompt do juiz e a chave nao se mexeu."""
    assert _fp_texto("instrucao", "entrada") != _fp_texto("outra", "entrada")


def test_texto_de_entrada_muda_a_chave():
    assert _fp_texto("instrucao", "entrada") != _fp_texto("instrucao", "outra")


def test_truncar_a_entrada_muda_a_chave():
    """UNIT_CHARS nunca precisou ser declarado: truncar muda os bytes enviados."""
    longo = "palavra " * 500
    assert _fp_texto("i", longo) != _fp_texto("i", longo[:200])


def test_mesma_configuracao_da_a_MESMA_chave():
    """Sem isto o cache nunca acertaria e todo trabalho seria refeito."""
    assert _fp() == _fp()


# -- o que protege contra o parametro AINDA nao inventado ----------------------

def test_qualquer_campo_novo_no_pedido_entra_na_chave():
    """A garantia estrutural, e a razao de a chave vir do pedido e nao de uma lista.

    Um parametro futuro que altere o corpo da requisicao muda a chave sem que
    ninguem precise lembrar de nada. Simulado aqui acrescentando um campo ao
    payload — e' o que um parametro novo faria.
    """
    cliente = OllamaClient(**BASE)
    antes = request_fingerprint(cliente, "i", "e")
    original = cliente._build_payload

    def _com_campo_novo(system, user):
        return {**original(system, user), "parametro_do_futuro": "x"}

    cliente._build_payload = _com_campo_novo
    assert request_fingerprint(cliente, "i", "e") != antes


def test_cliente_sem_build_payload_LEVANTA():
    """Aceitar em silencio reintroduziria a familia inteira de defeito."""
    class Improvisado:
        def complete(self, system, user):
            return ""

    with pytest.raises(TypeError, match="_build_payload"):
        request_fingerprint(Improvisado(), "i", "e")


def test_openai_tambem_cumpre_o_contrato(monkeypatch):
    """Cliente que monta o pedido escondido em `complete` ficaria de fora."""
    monkeypatch.setenv("OPENAI_KEY", "chave-de-teste")
    from scene_memory.reader.clients import OpenAIClient
    cliente = OpenAIClient(model="gpt-4o-mini")
    assert request_fingerprint(cliente, "i", "e") != request_fingerprint(cliente, "i", "outro")


def test_vertex_tambem_cumpre_o_contrato():
    from scene_memory.reader.vertex import VertexClient
    a = VertexClient(model="gemini-3-flash-preview", project="p")
    b = VertexClient(model="gemini-3-flash-preview", project="p", think=True)
    assert request_fingerprint(a, "i", "e") != request_fingerprint(b, "i", "e")
