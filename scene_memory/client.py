"""O contrato do cliente de LLM — declarado, em vez de descoberto lendo o código.

A biblioteca sempre aceitou qualquer objeto que responda `complete`, o que é um
acerto de desenho: a bancada de replay (`eval/bancada_replay.py`) explora isso
com um cliente que RECUSA chamadas, para garantir que a reconstrução das cenas é
leitura de cache pura. Mas o contrato era folclore — quem quisesse plugar outro
provedor tinha de fazer engenharia reversa do extrator.

O contrato, agora explícito:

    OBRIGATÓRIO
      .model : str                  identifica o modelo; entra no nome do
                                    arquivo de cache, então trocar de modelo
                                    não reusa extração do anterior
      .complete(system, user) -> str   uma completude, sem streaming

    HONRADO SE EXISTIR (nunca exigido — o OpenAIClient não tem nenhum dos dois)
      .seed : int | None            a extração varia a semente entre passadas
                                    para unir triplas; sem ele as N passadas
                                    ficam idênticas e a união não rende nada
      .num_predict : int            a extração o levanta para caber as triplas;
                                    sem ele, um teto baixo do provedor corta a
                                    resposta no meio, em silêncio

Erros de rede devem virar `OSError` (ou subclasse) ou `RuntimeError`: é o que os
chamadores capturam para transformar em mensagem acionável.
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class LLMClient(Protocol):
    """O mínimo que a biblioteca exige de um provedor de LLM."""

    model: str

    def complete(self, system: str, user: str) -> str:
        """Uma completude para o par (system, user). Texto puro, sem streaming."""
        ...


def check_client(client: object, role: str = "cliente") -> None:
    """Valida o contrato na FRONTEIRA, com o que falta nomeado.

    Sem isto, um objeto quase-certo (sem `.model`, digamos) só falha lá dentro,
    no meio da montagem do nome do arquivo de cache, com um AttributeError que
    não diz o que fazer.
    """
    faltando = []
    if not callable(getattr(client, "complete", None)):
        faltando.append("complete(system, user) -> str")
    if not isinstance(getattr(client, "model", None), str):
        faltando.append("model: str")
    if faltando:
        raise TypeError(
            f"{role} não cumpre o contrato de LLMClient — falta: "
            f"{', '.join(faltando)}. Ver scene_memory/client.py; qualquer objeto "
            f"com esses dois membros serve, não é preciso herdar de nada.")
