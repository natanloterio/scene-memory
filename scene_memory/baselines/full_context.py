"""Full-context baseline (spec §4): stuff ALL units + the query into the prompt.

This is an *answerer*, not a retriever — for retrieval-recall it trivially
scores 1.0 (every unit is present), so it only matters on the end-to-end
answer-accuracy path, which needs a real LLM client. Wired now, meaningful
once `default_client()` returns a real provider (Stage 0.5).
"""
from __future__ import annotations

from ..reader.base import LLMClient, default_client
from ..types import Example

SYSTEM = (
    "Você é um assistente com acesso ao histórico completo do usuário. "
    "Responda à pergunta usando apenas o histórico. Se a informação foi "
    "atualizada, use o valor mais recente. Se não souber, diga 'não sei'."
)


def build_prompt(ex: Example) -> str:
    history = "\n".join(f"[{unit.session_id}] {unit.text}" for unit in ex.units)
    return f"HISTÓRICO:\n{history}\n\nPERGUNTA: {ex.query}\nRESPOSTA:"


def answer(ex: Example, client: LLMClient | None = None) -> str:
    client = client or default_client()
    return client.complete(SYSTEM, build_prompt(ex))
