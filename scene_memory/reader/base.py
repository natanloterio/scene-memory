"""LLM client seam for the end-to-end (answer-accuracy) path.

Kept behind a tiny protocol so the offline retrieval-recall harness needs no
key, and the E2E path can plug OpenAI/Anthropic/local later WITHOUT changing
callers. `EchoClient` lets the pipeline run in tests without a network.
"""
from __future__ import annotations

import os
from typing import Protocol


class LLMClient(Protocol):
    name: str
    def complete(self, system: str, user: str) -> str: ...


class EchoClient:
    """No-op client for offline wiring/tests. Returns empty (i.e. abstains)."""
    name = "echo"

    def complete(self, system: str, user: str) -> str:  # noqa: ARG002
        return ""


def default_client() -> LLMClient:
    """Return a real client if a key is present, else Echo (offline).

    Real providers are added in Stage 0.5; today this documents the seam and
    keeps the harness runnable without credentials.
    """
    # prefer a local (free) Ollama model if the daemon is up
    try:
        import urllib.request
        urllib.request.urlopen("http://localhost:11434/api/tags", timeout=1)
    except OSError:            # daemon down/refused/timeout -> the free stub;
        return EchoClient()    # an ImportError below is a real bug and surfaces
    from .clients import OllamaClient
    return OllamaClient()
