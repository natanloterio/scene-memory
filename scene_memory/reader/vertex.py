"""Cliente Vertex AI (Gemini) no mesmo contrato dos demais, por urllib puro.

Sem SDK, como o resto de `reader/clients.py`: arrastar
`google-cloud-aiplatform` para um experimento de referência custaria uma árvore
de dependências inteira. O token vem do ADC (`gcloud auth
application-default`), buscado na PRIMEIRA chamada — importar este módulo numa
máquina sem gcloud não pode quebrar nada.

Três decisões vêm de defeitos já pagos neste projeto, não de preferência:

1. **Conteúdo vazio é ERRO, nunca string vazia.** Modelo de raciocínio que gasta
   todo o `maxOutputTokens` pensando devolve um candidato sem `parts`. O
   `_parse` do extrator receberia `""`, devolveria `([], truncated=False)`, e a
   unidade entraria na medição como "não tinha fatos". É o modo de falha exato
   que fez 4 de 5 unidades darem zero fatos em 2026-07-30, e o que custou 40 min
   no `think` do Ollama. Aqui ele levanta.

2. **`think=False` que o modelo recusa é ERRO, nunca silêncio.** O
   `gemini-2.5-pro` rejeita `thinkingBudget=0` (mínimo 128). Cair num fallback
   calado faria a run medir um modelo pensando enquanto o relatório dissesse que
   não pensava. Levanta com o nome do modelo e o que fazer.

3. **`finishReason` é registrado.** O Ollama não diz se cortou; o Vertex diz. O
   extrator infere truncagem por heurística — aqui existe a resposta autoritativa
   e seria desperdício jogá-la fora. Fica em `last_finish_reason`.
"""
from __future__ import annotations

import json
import random
import subprocess
import threading
import time
import urllib.error
import urllib.request

from .clients import register_client

# 300s nao bastava: uma unidade de 20k chars COM raciocinio estoura, e o modelo
# pode pensar por minutos antes do primeiro byte.
_HTTP_TIMEOUT_S = 900
# 599 nao existe no HTTP; e' o codigo interno para falha de TRANSPORTE (timeout,
# conexao caida). Fica no conjunto retentavel porque e' a falha mais transitoria
# de todas — tratava-la pior que um 503 era o defeito.
_STATUS_TRANSPORTE = 599
_RETRY_STATUS = frozenset({429, 500, 502, 503, 504, _STATUS_TRANSPORTE})
_THINKING_ZERO_RECUSADO = "thinking_budget"


class ConteudoBloqueado(RuntimeError):
    """O filtro de seguranca recusou o PROMPT — nao ha resposta a interpretar.

    Tipo proprio porque a POLITICA e' do chamador, nao do cliente. Um pipeline
    de uma pergunta deve abortar; uma extracao de 2.450 unidades de conversa
    real precisa registrar o bloqueio e seguir, senao uma unidade derruba as
    outras 2.449. O que o cliente NAO pode fazer e' devolver vazio: isso viraria
    "unidade sem fatos" e o bloqueio sumiria da medicao.
    """

    def __init__(self, mensagem: str, motivo: str | None = None):
        super().__init__(mensagem)
        self.motivo = motivo

# Contador global de retentativas. Existe porque "subir a concorrência" é
# indistinguível de "gerar backoff" sem medir: passado o limite de requisições
# por minuto, mais threads não aceleram nada — só trocam espera por espera.
# Quem aumenta workers precisa ver este número para saber em qual dos dois
# regimes está. Separado por causa: 429 é quota nossa, 5xx é o servidor deles.
_RETRIES = {"429": 0, "5xx": 0, "transporte": 0}
_RETRIES_LOCK = threading.Lock()

# Teto de espera entre tentativas. Medido em 2026-07-31 no gemini-2.5-pro: a
# 6 threads a vazao foi 3 un/min com 40 retentativas; a 24 threads foi 13 un/min
# com 163. As retentativas sao DESPERDICIO VISIVEL, nao perda de vazao — reduzir
# a concorrencia olhando so' o contador de 429 piorou o tempo em 4x. O que
# precisa de limite e' quanto cada espera dura, nao quantas acontecem.
_BACKOFF_MAX_S = 45.0


def retry_stats() -> dict[str, int]:
    """Retentativas acumuladas no processo, por causa."""
    with _RETRIES_LOCK:
        return dict(_RETRIES)


def _gcloud(*args: str) -> str:
    """Roda gcloud e devolve stdout limpo. Erro vira RuntimeError explicado."""
    try:
        done = subprocess.run(("gcloud", *args), capture_output=True,
                              text=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise RuntimeError(
            f"nao consegui rodar 'gcloud {' '.join(args)}': {err}. "
            f"O cliente vertex depende do gcloud CLI no PATH.") from err
    if done.returncode != 0:
        raise RuntimeError(
            f"'gcloud {' '.join(args)}' falhou: {done.stderr.strip()[:400]}\n"
            f"Se for reautenticacao, rode 'gcloud auth application-default login'.")
    return done.stdout.strip()


class VertexClient:
    name = "vertex"

    def __init__(self, model: str = "gemini-2.5-flash", *, project: str | None = None,
                 location: str = "global", max_tokens: int = 32,
                 temperature: float = 0.0, think: bool | None = None,
                 seed: int | None = 42, max_retries: int = 8):
        self.model = model or "gemini-2.5-flash"
        self._project = project
        self.location = location
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.seed = seed
        self.max_retries = max_retries
        # Mesmo default do OllamaClient, pela mesma razao: modelo de raciocinio
        # com orcamento de extracao devolve nada. Um think=True explicito vale.
        self.think = False if think is None else think
        self._token: str | None = None
        self.last_finish_reason: str | None = None
        self.last_usage: dict = {}
        self.name = f"vertex:{self.model}"

    # -- auth e endpoint: preguicosos, para o import nao exigir gcloud ---------

    @property
    def project(self) -> str:
        if not self._project:
            self._project = _gcloud("config", "get-value", "project")
            if not self._project or self._project == "(unset)":
                raise RuntimeError(
                    "nenhum projeto GCP configurado. Rode "
                    "'gcloud config set project <ID>' ou passe project=...")
        return self._project

    @project.setter
    def project(self, value: str) -> None:
        self._project = value

    def _endpoint(self) -> str:
        return (f"https://aiplatform.googleapis.com/v1/projects/{self.project}"
                f"/locations/{self.location}/publishers/google/models"
                f"/{self.model}:generateContent")

    def _access_token(self, *, forcar: bool = False) -> str:
        if forcar or not self._token:
            self._token = _gcloud("auth", "application-default", "print-access-token")
        return self._token

    # -- payload --------------------------------------------------------------

    def _build_payload(self, system: str, user: str) -> dict:
        config: dict = {"maxOutputTokens": self.max_tokens,
                        "temperature": self.temperature}
        if self.seed is not None:
            config["seed"] = self.seed
        if self.think is False:
            # Tokens de pensamento saem do MESMO orcamento de saida. Deixar
            # ligado com orcamento de extracao e' o bug do item 1 do docstring.
            config["thinkingConfig"] = {"thinkingBudget": 0}
        return {
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "systemInstruction": {"parts": [{"text": system}]},
            "generationConfig": config,
        }

    # -- transporte -----------------------------------------------------------

    def _post(self, payload: dict, token: str) -> tuple[int, dict]:
        """(status, corpo). Isolado para os testes nao tocarem a rede."""
        req = urllib.request.Request(
            self._endpoint(), data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {token}",
                     "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=_HTTP_TIMEOUT_S) as resposta:
                return resposta.status, json.load(resposta)
        except urllib.error.HTTPError as err:
            corpo = err.read().decode("utf-8", "replace")
            try:
                return err.code, json.loads(corpo)
            except json.JSONDecodeError:
                return err.code, {"error": {"message": corpo[:500]}}
        except OSError as err:
            # Timeout/queda de conexao vira status RETENTAVEL, nao excecao.
            # Antes isto levantava direto e o pool.map derrubava a run INTEIRA:
            # o arm 3-flash com raciocinio morreu assim depois de ~40 unidades
            # pagas, por um unico "read operation timed out". O laco de retry ja
            # sabia esperar 429 e 5xx — nao havia razao para tratar uma falha de
            # transporte, que e' ainda mais transitoria, com menos tolerancia.
            # Esgotadas as tentativas, `complete` levanta com a causa preservada.
            return _STATUS_TRANSPORTE, {"error": {"message": f"{type(err).__name__}: {err}"}}

    def complete(self, system: str, user: str) -> str:
        payload = self._build_payload(system, user)
        espera = 2.0
        ultimo: dict = {}
        semente_original = self.seed
        for tentativa in range(self.max_retries + 1):
            status, corpo = self._post(payload, self._access_token())
            if status == 200:
                texto = self._extrair(corpo)
                if not self._raciocinio_disparou() or tentativa >= 2:
                    self.seed = semente_original
                    return texto
                # DISPARADA DE RACIOCINIO: o modelo ignorou thinkingBudget=0 e
                # gastou quase todo o orcamento pensando, batendo em MAX_TOKENS
                # com uma resposta curta. Medido em 70 de 2.861 unidades: 31.455
                # tokens de pensamento contra 1.309 de saida, num teto de 32.768.
                # Aumentar o teto NAO conserta — ele consome o que houver (no
                # juiz: 512 -> pensou 490; 2048 -> pensou 1965). Trocar a semente
                # costuma tirar o modelo do buraco, e e' o que sobra.
                self.seed = (self.seed or 0) + 1_000 + tentativa
                payload = self._build_payload(system, user)
                continue          # sem isto cai no tratamento de erro e sai pelo break
            ultimo = corpo
            mensagem = str(corpo.get("error", {}).get("message", ""))
            if status == 401:
                self._access_token(forcar=True)      # ADC expirou; renova e repete
                continue
            if status == 400 and _THINKING_ZERO_RECUSADO in mensagem:
                raise RuntimeError(
                    f"{self.model} nao aceita thinkingBudget=0: {mensagem[:200]}\n"
                    f"Ele SEMPRE gasta parte do orcamento de saida pensando. "
                    f"Escolha explicita — outro modelo, ou think=True com "
                    f"max_tokens folgado e ciente de que o custo inclui os "
                    f"tokens de pensamento. Nao ha fallback silencioso aqui.")
            if status not in _RETRY_STATUS or tentativa == self.max_retries:
                break
            with _RETRIES_LOCK:
                _RETRIES["429" if status == 429
                         else "transporte" if status == _STATUS_TRANSPORTE
                         else "5xx"] += 1
            # Jitter: sem ele, N threads que levam 429 no mesmo instante dormem
            # o mesmo tempo e voltam JUNTAS — a manada reproduz o pico que
            # causou o 429. Medido em 2026-07-31: 24 threads no gemini-2.5-pro
            # geraram 163 retentativas em 50 unidades e a vazao caiu de 70 para
            # 13 un/min. Espalhar as voltas e' metade da correcao; a outra
            # metade e' menos threads, que o chamador escolhe.
            time.sleep(espera * (0.5 + random.random()))
            # Teto na espera. Dobrar 8 vezes a partir de 2s acumula ~510s por
            # unidade: com max_retries=8 eu troquei "a run morre" por "a run
            # dorme 8 minutos", que e' o mesmo defeito com outra cara. Mais
            # tentativas so' valem se cada uma voltar rapido.
            espera = min(espera * 2, _BACKOFF_MAX_S)
        raise RuntimeError(
            f"Vertex devolveu {status} para {self.model!r} apos "
            f"{self.max_retries + 1} tentativas: "
            f"{str(ultimo.get('error', {}).get('message', ultimo))[:400]}")

    def _raciocinio_disparou(self) -> bool:
        """O pensamento comeu o orcamento e a resposta saiu cortada."""
        if self.last_finish_reason != "MAX_TOKENS":
            return False
        pensou = (self.last_usage or {}).get("thoughtsTokenCount", 0)
        return pensou > self.max_tokens // 2

    def _extrair(self, corpo: dict) -> str:
        self.last_usage = corpo.get("usageMetadata", {}) or {}
        candidatos = corpo.get("candidates") or []
        if not candidatos:
            feedback = corpo.get("promptFeedback") or {}
            if feedback.get("blockReason"):
                raise ConteudoBloqueado(
                    f"{self.model} recusou o prompt: "
                    f"{feedback['blockReason']} — "
                    f"{str(feedback.get('blockReasonMessage', ''))[:160]}",
                    motivo=feedback["blockReason"])
            raise RuntimeError(
                f"{self.model} nao devolveu candidato algum "
                f"(promptFeedback={corpo.get('promptFeedback')}). "
                f"Resposta vazia nao pode virar 'unidade sem fatos'.")
        candidato = candidatos[0]
        self.last_finish_reason = candidato.get("finishReason")
        partes = (candidato.get("content") or {}).get("parts") or []
        texto = "".join(p.get("text", "") for p in partes).strip()
        if texto:
            return texto
        pensados = self.last_usage.get("thoughtsTokenCount", 0)
        raise RuntimeError(
            f"{self.model} devolveu conteudo VAZIO "
            f"(finishReason={self.last_finish_reason}, "
            f"tokens de pensamento={pensados}, max_tokens={self.max_tokens}).\n"
            f"Devolver '' aqui faria a unidade entrar na medicao como 'sem "
            f"fatos' — o defeito que este erro existe para impedir. "
            + (f"O modelo gastou {pensados} tokens pensando e nao sobrou "
               f"orcamento para responder: aumente max_tokens ou desligue o "
               f"raciocinio." if pensados else
               "Verifique filtros de seguranca e o finishReason."))


register_client("vertex", lambda model: VertexClient(model=model or "gemini-2.5-flash"))
