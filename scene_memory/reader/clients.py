"""Real LLM clients via stdlib urllib (no SDK). Local Ollama is the default —
free and offline. OpenAI is opt-in (spends the user's credits).
"""
from __future__ import annotations

import hashlib
import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable

# generous: local models can be slow on first load
_HTTP_TIMEOUT_S = 120


class OllamaClient:
    name = "ollama"

    def __init__(self, model: str = "qwen2.5:0.5b", host: str = "http://localhost:11434",
                 num_predict: int = 32, temperature: float = 0.0, think: bool | None = None,
                 seed: int | None = 42):
        self.model = model
        self.host = host
        self.num_predict = num_predict
        self.temperature = temperature
        # fixed seed: re-extraction moved obj_acc by ±3 hits (0.577->0.538)
        # with identical code — pin sampling so runs are comparable. None
        # restores Ollama's default (0 = random). Not a full determinism
        # guarantee (GPU numerics/batching still vary) — measured, not assumed.
        self.seed = seed
        # Reasoning models (gemma4, gpt-oss, qwen3.5) spend num_predict
        # "thinking" and return an EMPTY response unless thinking is disabled.
        #
        # This used to key off `model.startswith("gemma")`, which covered only
        # one family: qwen3.5:27b returned an empty string in 39s during the
        # extractor experiment of 2026-07-30, and gpt-oss — named two lines up
        # as an example — was not covered either. A capability guessed from a
        # name prefix silently breaks every model the prefix does not match.
        #
        # Now off by default for ALL models. Measured against Ollama before
        # changing it: sending think:false to qwen2.5:0.5b and qwen2.5-coder:14b
        # — neither a reasoning model — returns a response IDENTICAL to omitting
        # the field, with no error. So the default fixes the models that think
        # and does not disturb the ones that do not. An explicit think=True is
        # still honoured.
        self.think = False if think is None else think
        self.name = f"ollama:{model}"

    def _build_payload(self, system: str, user: str) -> dict:
        # insertion order matters: json.dumps preserves it, keeping the request
        # bytes identical run-to-run (seed/think/num_predict contract)
        payload = {
            "model": self.model,
            "prompt": user,
            "system": system,
            "stream": False,
            "options": {"num_predict": self.num_predict, "temperature": self.temperature},
        }
        if self.seed is not None:
            payload["options"]["seed"] = self.seed
        if self.think is not None:
            payload["think"] = self.think
        return payload

    def complete(self, system: str, user: str) -> str:
        req = urllib.request.Request(
            f"{self.host}/api/generate",
            data=json.dumps(self._build_payload(system, user)).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        # OSError covers URLError, ConnectionRefusedError and socket timeouts
        # in one place, without masking JSON/KeyError bugs as "server down"
        try:
            with urllib.request.urlopen(req, timeout=_HTTP_TIMEOUT_S) as response:
                return json.load(response).get("response", "").strip()
        except OSError as err:
            raise RuntimeError(
                f"Ollama request to {self.host} failed for model {self.model!r}: {err}. "
                f"Is the daemon up? Start it with 'ollama serve' "
                f"(and 'ollama pull {self.model}' if the model is missing)."
            ) from err


class OpenAIClient:
    name = "openai"

    def __init__(self, model: str = "gpt-4o-mini", key_env: str = "OPENAI_KEY",
                 max_tokens: int = 32, temperature: float = 0.0):
        self.model = model
        self.key = os.environ.get(key_env) or os.environ.get("OPENAI_API_KEY")
        if not self.key:
            raise RuntimeError(f"no key in ${key_env} / $OPENAI_API_KEY")
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.name = f"openai:{model}"

    def _build_payload(self, system: str, user: str) -> dict:
        # Extraído de `complete` para o cliente cumprir o mesmo contrato dos
        # outros: `request_fingerprint` deriva a chave de cache do pedido real, e
        # um cliente que monta o pedido escondido dentro de `complete` não pode
        # ser cacheado com segurança — ficaria de fora da proteção.
        return {
            "model": self.model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "max_tokens": self.max_tokens, "temperature": self.temperature,
        }

    def complete(self, system: str, user: str) -> str:
        payload = self._build_payload(system, user)
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.key}"},
        )
        with urllib.request.urlopen(req, timeout=_HTTP_TIMEOUT_S) as response:
            body = json.load(response)
        return body["choices"][0]["message"]["content"].strip()


# Provedores registrados por esquema. Aberto de propósito: uma biblioteca de
# memória que só fala com dois provedores obriga todo mundo a contornar a
# fábrica. O contrato do que se registra está em scene_memory/client.py.
_PROVIDERS: dict[str, Callable[[str], object]] = {}


def register_client(scheme: str, factory) -> None:
    """Ensina `make_client` a construir 'scheme:<modelo>'.

    `factory` recebe o nome do modelo (string vazia quando o spec não traz um) e
    devolve um cliente que cumpra o contrato de LLMClient.
    """
    if not scheme or ":" in scheme:
        raise ValueError(f"invalid scheme: {scheme!r} (must be non-empty and contain no ':')")
    if not callable(factory):
        raise TypeError(f"factory for {scheme!r} must be callable")
    _PROVIDERS[scheme] = factory


def request_fingerprint(client, system: str, user: str) -> str:
    """Impressão digital do pedido que ESTE cliente faria com ESTA entrada.

    Serve de chave de cache. A razão de existir é um defeito que se repetiu
    CINCO vezes em 2026-07-31: a chave era uma lista de parâmetros mantida à
    mão, e a cada parâmetro novo alguém esquecia de incluí-lo. Esqueceram o teto
    de saída (`num_predict`), o nome do arquivo de prompt, o modo de raciocínio
    (`think`), o número de sessões, e por fim o texto de instrução do próprio
    juiz — cada esquecimento fez uma execução reler silenciosamente respostas
    produzidas com outra configuração, e publicar a mistura como resultado.

    A correção não é lembrar melhor: é derivar a chave do PEDIDO REAL. Se um
    parâmetro muda a saída, ele está no corpo da requisição; se está no corpo,
    está na impressão digital. Um parâmetro novo passa a entrar sozinho.

    Cobre de graça o que as chaves manuais precisavam declarar uma a uma:
    o modelo, o teto de saída, temperatura, semente, raciocínio ligado ou não,
    o texto de instrução, e o texto de entrada — inclusive truncagens, porque
    truncar muda os bytes que vão no pedido.

    Cliente sem `_build_payload` LEVANTA em vez de cair num esquema pior: um
    cache com chave incompleta é justamente o defeito que isto elimina, e
    aceitá-lo em silêncio para "funcionar" reintroduziria a família inteira.
    """
    construir = getattr(client, "_build_payload", None)
    if not callable(construir):
        raise TypeError(
            f"{type(client).__name__} does not expose `_build_payload`, so there is no "
            f"way to derive a cache key from the real request. Expose it — caching "
            f"under a hand-built key is exactly the defect this function exists "
            f"to prevent.")
    corpo = {
        # O nome do modelo nem sempre está no corpo (no Vertex ele vai na URL).
        "modelo": getattr(client, "name", None) or getattr(client, "model", ""),
        "pedido": construir(system, user),
    }
    canonico = json.dumps(corpo, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha1(canonico.encode("utf-8")).hexdigest()[:20]


# Cada provedor chama o teto de saída pelo seu nome. A biblioteca honra o que
# existir, e é isso que `set_token_budget` faz — em vez de o chamador ter de
# saber que Ollama diz num_predict e OpenAI diz max_tokens.
_TOKEN_BUDGET_ATTRS = ("num_predict", "max_tokens")


def set_token_budget(client, max_tokens: int):
    """Ajusta o teto de saída do cliente, seja qual for o nome que ele usa.

    O default dos clientes é dimensionado para EXTRAÇÃO (devolver triplas, ~32
    tokens). Reusá-los para gerar uma frase corta a resposta no meio, sem erro
    nenhum — o modo de falha que este ajuste existe para evitar. Por isso, pedir
    orçamento a um provedor que não modela teto é ERRO, não no-op silencioso.
    """
    if max_tokens is None:
        return client
    if not isinstance(max_tokens, int) or max_tokens <= 0:
        raise ValueError(f"max_tokens must be a positive integer, not {max_tokens!r}")
    for atributo in _TOKEN_BUDGET_ATTRS:
        if hasattr(client, atributo):
            setattr(client, atributo, max_tokens)
            return client
    raise TypeError(
        f"{type(client).__name__} exposes no output ceiling "
        f"({' nor '.join(_TOKEN_BUDGET_ATTRS)}), so max_tokens={max_tokens} "
        f"would be silently ignored — and a truncated answer with no warning is "
        f"the defect this parameter prevents. Expose one of the two or omit it.")


def make_client(spec: str, *, max_tokens: int | None = None):
    """spec: 'ollama:<model>' | 'openai:<model>' | 'echo' | qualquer esquema
    registrado por `register_client`.

    max_tokens: teto de saída. Omitido, vem o default do provedor — dimensionado
    para EXTRAÇÃO. Para gerar texto, peça o teto explicitamente; sem ele a frase
    volta cortada e nada avisa.
    """
    if spec == "echo" or not spec:
        from .base import EchoClient
        return EchoClient()
    kind, _, model = spec.partition(":")
    if kind == "ollama":
        client = OllamaClient(model=model or "qwen2.5:0.5b")
    elif kind == "openai":
        client = OpenAIClient(model=model or "gpt-4o-mini")
    elif kind in _PROVIDERS:
        client = _PROVIDERS[kind](model)
    else:
        conhecidos = ", ".join(sorted({"ollama", "openai", "echo", *_PROVIDERS}))
        raise ValueError(f"unknown client spec {spec!r} (known: {conhecidos}; "
                         f"register yours with register_client)")
    return set_token_budget(client, max_tokens)
