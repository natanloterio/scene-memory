"""Real LLM clients via stdlib urllib (no SDK). Local Ollama is the default —
free and offline. OpenAI is opt-in (spends the user's credits).
"""
from __future__ import annotations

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
        # reasoning models (gemma4, gpt-oss) spend num_predict "thinking" and
        # return an EMPTY response unless thinking is disabled. Default off for
        # gemma; None leaves the field unset (non-thinking models ignore it).
        self.think = False if think is None and model.startswith("gemma") else think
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

    def complete(self, system: str, user: str) -> str:
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "max_tokens": self.max_tokens, "temperature": self.temperature,
        }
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
        raise ValueError(f"esquema inválido: {scheme!r} (sem ':' e não vazio)")
    if not callable(factory):
        raise TypeError(f"factory de {scheme!r} precisa ser chamável")
    _PROVIDERS[scheme] = factory


def make_client(spec: str):
    """spec: 'ollama:<model>' | 'openai:<model>' | 'echo' | qualquer esquema
    registrado por `register_client`."""
    if spec == "echo" or not spec:
        from .base import EchoClient
        return EchoClient()
    kind, _, model = spec.partition(":")
    if kind == "ollama":
        return OllamaClient(model=model or "qwen2.5:0.5b")
    if kind == "openai":
        return OpenAIClient(model=model or "gpt-4o-mini")
    if kind in _PROVIDERS:
        return _PROVIDERS[kind](model)
    conhecidos = ", ".join(sorted({"ollama", "openai", "echo", *_PROVIDERS}))
    raise ValueError(f"unknown client spec {spec!r} (conhecidos: {conhecidos}; "
                     f"registre o seu com register_client)")
