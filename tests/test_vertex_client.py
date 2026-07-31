"""O cliente Vertex tem de FALHAR ALTO onde os anteriores falhavam calados.

Cada teste aqui corresponde a um defeito real desta base:
- conteudo vazio virando "unidade sem fatos" (4 de 5 unidades, 2026-07-30);
- capacidade de raciocinio adivinhada em vez de medida (`think` do Ollama);
- fallback silencioso trocando o que foi medido pelo que foi relatado.

Nenhum teste toca a rede: `_post` e `_access_token` sao substituidos.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.reader.clients import make_client, set_token_budget  # noqa: E402
from scene_memory.reader.vertex import VertexClient  # noqa: E402


def _cliente(respostas, **kwargs):
    """VertexClient que devolve `respostas` em sequencia, sem rede nem gcloud."""
    cliente = VertexClient(project="proj-de-teste", **kwargs)
    cliente._token = "token-de-teste"
    restantes = list(respostas)
    chamadas = []

    def _post(payload, token):
        chamadas.append((payload, token))
        return restantes.pop(0)

    cliente._post = _post
    cliente.chamadas = chamadas
    return cliente


def _ok(texto, **usage):
    return 200, {"candidates": [{"content": {"parts": [{"text": texto}]},
                                 "finishReason": "STOP"}],
                 "usageMetadata": usage}


# -- o defeito central: vazio nunca pode virar "sem fatos" --------------------

def test_conteudo_vazio_levanta_em_vez_de_devolver_string_vazia():
    """Candidato sem `parts` porque o raciocinio comeu o orcamento."""
    cliente = _cliente([(200, {
        "candidates": [{"finishReason": "MAX_TOKENS"}],
        "usageMetadata": {"thoughtsTokenCount": 512}})])
    with pytest.raises(RuntimeError) as erro:
        cliente.complete("s", "u")
    assert "VAZIO" in str(erro.value)
    assert "512" in str(erro.value)          # diz QUANTO foi pensado
    assert "aumente max_tokens" in str(erro.value)


def test_content_presente_mas_sem_parts_tambem_levanta():
    """A forma que o gemini-2.5-pro devolveu na sondagem: {'role': 'model'}."""
    cliente = _cliente([(200, {"candidates": [{"content": {"role": "model"},
                                               "finishReason": "MAX_TOKENS"}]})])
    with pytest.raises(RuntimeError, match="VAZIO"):
        cliente.complete("s", "u")


def test_lista_de_candidatos_vazia_SEM_motivo_levanta_generico():
    cliente = _cliente([(200, {"candidates": []})])
    with pytest.raises(RuntimeError, match="candidato algum"):
        cliente.complete("s", "u")


def test_prompt_bloqueado_levanta_TIPO_PROPRIO_com_o_motivo():
    """Bloqueio de conteudo e' uma falha diferente de "veio vazio sem razao".

    Tipo proprio porque a POLITICA e' do chamador: um pipeline de uma pergunta
    aborta; uma extracao de 2.450 unidades de conversa real registra e segue,
    senao uma unidade derruba as outras 2.449. O que o cliente nao pode fazer,
    em nenhum dos dois casos, e' devolver vazio — isso viraria "unidade sem
    fatos" e o bloqueio sumiria da medicao.
    """
    from scene_memory.reader.vertex import ConteudoBloqueado
    cliente = _cliente([(200, {"candidates": [], "promptFeedback": {
        "blockReason": "PROHIBITED_CONTENT",
        "blockReasonMessage": "sensitive words"}})])
    with pytest.raises(ConteudoBloqueado) as erro:
        cliente.complete("s", "u")
    assert erro.value.motivo == "PROHIBITED_CONTENT"
    assert "sensitive words" in str(erro.value)


def test_conteudo_bloqueado_ainda_e_RuntimeError():
    """Quem so' captura RuntimeError nao pode passar a deixar o bloqueio escapar."""
    from scene_memory.reader.vertex import ConteudoBloqueado
    assert issubclass(ConteudoBloqueado, RuntimeError)


# -- o segundo defeito: recusa do thinkingBudget=0 nao pode ser silenciosa -----

def test_modelo_que_recusa_thinking_zero_levanta_sem_fallback():
    cliente = _cliente([(400, {"error": {"message":
        "Unable to submit request because The model does not support setting "
        "thinking_budget to 0."}})], model="gemini-2.5-pro")
    with pytest.raises(RuntimeError) as erro:
        cliente.complete("s", "u")
    assert "gemini-2.5-pro" in str(erro.value)
    assert "Nao ha fallback silencioso" in str(erro.value)
    assert len(cliente.chamadas) == 1        # nao repetiu escondendo a config


def test_think_false_manda_thinking_budget_zero():
    cliente = _cliente([_ok("[]")])
    cliente.complete("s", "u")
    config = cliente.chamadas[0][0]["generationConfig"]
    assert config["thinkingConfig"] == {"thinkingBudget": 0}


def test_think_true_explicito_nao_manda_thinking_config():
    """Quem pediu raciocinio de proposito nao pode ser sequestrado pelo default."""
    cliente = _cliente([_ok("[]")], think=True)
    cliente.complete("s", "u")
    assert "thinkingConfig" not in cliente.chamadas[0][0]["generationConfig"]


def test_default_de_think_e_desligado_como_no_ollama():
    assert VertexClient(project="p").think is False


# -- finishReason: a informacao que o Ollama nao dava --------------------------

def test_finish_reason_e_usage_ficam_registrados():
    cliente = _cliente([(200, {
        "candidates": [{"content": {"parts": [{"text": '[{"a":1}]'}]},
                        "finishReason": "MAX_TOKENS"}],
        "usageMetadata": {"candidatesTokenCount": 7, "thoughtsTokenCount": 0}})])
    assert cliente.complete("s", "u") == '[{"a":1}]'
    assert cliente.last_finish_reason == "MAX_TOKENS"
    assert cliente.last_usage["candidatesTokenCount"] == 7


# -- transporte ----------------------------------------------------------------

def test_401_renova_o_token_e_repete():
    cliente = _cliente([(401, {"error": {"message": "expirado"}}), _ok("ok")])
    renovacoes = []
    cliente._access_token = lambda forcar=False: (renovacoes.append(forcar), "t")[1]
    assert cliente.complete("s", "u") == "ok"
    # Uma renovacao forcada, e a chamada repetida. A sequencia exata de acessos
    # ao cache nao e' contrato: depois do refresh o proximo acesso le o cache.
    assert renovacoes.count(True) == 1
    assert len(cliente.chamadas) == 2


def test_429_tenta_de_novo_e_acaba_passando(monkeypatch):
    monkeypatch.setattr("scene_memory.reader.vertex.time.sleep", lambda _: None)
    cliente = _cliente([(429, {"error": {"message": "cota"}}), _ok("ok")])
    assert cliente.complete("s", "u") == "ok"
    assert len(cliente.chamadas) == 2


def test_429_persistente_levanta_com_o_motivo(monkeypatch):
    monkeypatch.setattr("scene_memory.reader.vertex.time.sleep", lambda _: None)
    cliente = _cliente([(429, {"error": {"message": "cota estourada"}})] * 3,
                       max_retries=2)
    with pytest.raises(RuntimeError, match="cota estourada"):
        cliente.complete("s", "u")


def test_erro_nao_retentavel_nao_gasta_tentativas():
    cliente = _cliente([(404, {"error": {"message": "modelo nao existe"}})])
    with pytest.raises(RuntimeError, match="modelo nao existe"):
        cliente.complete("s", "u")
    assert len(cliente.chamadas) == 1


# -- integracao com a fabrica --------------------------------------------------

def test_make_client_constroi_pelo_esquema_vertex():
    cliente = make_client("vertex:gemini-3-flash-preview")
    assert isinstance(cliente, VertexClient)
    assert cliente.model == "gemini-3-flash-preview"
    assert cliente.name == "vertex:gemini-3-flash-preview"


def test_set_token_budget_alcanca_o_max_tokens_do_vertex():
    """run.py pede orcamento pela funcao, nao pelo nome do atributo do provedor."""
    cliente = set_token_budget(VertexClient(project="p"), 16384)
    assert cliente.max_tokens == 16384


def test_o_orcamento_chega_ao_payload():
    cliente = _cliente([_ok("[]")], max_tokens=16384)
    cliente.complete("s", "u")
    assert cliente.chamadas[0][0]["generationConfig"]["maxOutputTokens"] == 16384


def test_system_vai_como_system_instruction_e_nao_colado_no_user():
    cliente = _cliente([_ok("[]")])
    cliente.complete("REGRAS", "CONVERSA")
    payload = cliente.chamadas[0][0]
    assert payload["systemInstruction"]["parts"][0]["text"] == "REGRAS"
    assert payload["contents"][0]["parts"][0]["text"] == "CONVERSA"


def test_seed_fixo_entra_no_payload_para_runs_comparaveis():
    cliente = _cliente([_ok("[]")])
    cliente.complete("s", "u")
    assert cliente.chamadas[0][0]["generationConfig"]["seed"] == 42


# -- falha de transporte: retentavel, nunca fatal na primeira ------------------

def test_timeout_de_transporte_vira_status_retentavel(monkeypatch):
    """A regressao: um 'read operation timed out' matava a run inteira.

    O laco de retry so' olhava codigo HTTP; OSError levantava direto de _post e
    o pool.map derrubava todas as unidades restantes. O arm 3-flash com
    raciocinio morreu assim depois de ~40 unidades ja pagas.
    """
    import urllib.request
    cliente = VertexClient(project="p")
    cliente._token = "t"
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda *a, **k: (_ for _ in ()).throw(
                            TimeoutError("The read operation timed out")))
    status, corpo = cliente._post({"x": 1}, "t")
    assert status == 599
    assert "TimeoutError" in corpo["error"]["message"]


def test_599_esta_no_conjunto_retentavel():
    from scene_memory.reader.vertex import _RETRY_STATUS, _STATUS_TRANSPORTE
    assert _STATUS_TRANSPORTE in _RETRY_STATUS


def test_transporte_persistente_levanta_com_a_causa(monkeypatch):
    monkeypatch.setattr("scene_memory.reader.vertex.time.sleep", lambda _: None)
    cliente = _cliente([(599, {"error": {"message": "TimeoutError: read timed out"}})] * 4,
                       max_retries=3)
    with pytest.raises(RuntimeError, match="TimeoutError"):
        cliente.complete("s", "u")
    assert len(cliente.chamadas) == 4       # tentou, nao desistiu na primeira


# -- disparada de raciocinio: repetir com outra semente ------------------------

def _cortado_por_pensar(texto="[]", pensou=31455, saida=1309):
    return 200, {"candidates": [{"content": {"parts": [{"text": texto}]},
                                 "finishReason": "MAX_TOKENS"}],
                 "usageMetadata": {"thoughtsTokenCount": pensou,
                                   "candidatesTokenCount": saida}}


def test_raciocinio_disparado_repete_com_outra_semente():
    """70 de 2.861 unidades: 31.455 tokens pensando, 1.309 de resposta, teto
    32.768. Aumentar o teto nao conserta — o modelo consome o que houver."""
    cliente = _cliente([_cortado_por_pensar(), _ok("resposta boa")],
                       max_tokens=32768)
    assert cliente.complete("s", "u") == "resposta boa"
    assert len(cliente.chamadas) == 2
    sementes = [c[0]["generationConfig"]["seed"] for c in cliente.chamadas]
    assert sementes[0] != sementes[1], "repetiu com a MESMA semente"


def test_semente_volta_ao_valor_original_depois():
    """Sem isto a proxima chamada herdaria a semente da tentativa anterior e as
    execucoes deixariam de ser comparaveis."""
    cliente = _cliente([_cortado_por_pensar(), _ok("ok")], max_tokens=32768)
    cliente.complete("s", "u")
    assert cliente.seed == 42


def test_max_tokens_sem_pensamento_nao_repete():
    """Cortado por gerar fato demais e' outro caso: a saida vale, o _parse
    salva o que deu, e repetir so' gastaria dinheiro."""
    cliente = _cliente([_cortado_por_pensar(texto="[{}]", pensou=0, saida=32768)],
                       max_tokens=32768)
    assert cliente.complete("s", "u") == "[{}]"
    assert len(cliente.chamadas) == 1


def test_desiste_depois_de_duas_repeticoes():
    """Nao insistir para sempre: devolve o que veio e o chamador ve o
    finishReason gravado."""
    cliente = _cliente([_cortado_por_pensar(texto="parcial")] * 3, max_tokens=32768)
    assert cliente.complete("s", "u") == "parcial"
    assert len(cliente.chamadas) == 3
