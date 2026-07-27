"""Adaptador entre o servidor do chat e o `SceneMemory` da biblioteca.

Este arquivo é o placar da investigação de API. Começou com ~200 linhas
reimplementando o que a biblioteca não oferecia: construir `MemoryUnit` com id e
ts, escolher `cache_key`, lembrar de aplicar o reparo de valor, separar
afirmação de pergunta, contornar o cache tudo-ou-nada. Cada uma virou achado, e
cada achado fechado encolheu o arquivo.

Sobra o que ainda não é da biblioteca: a nomenclatura em português do demo e o
objeto de protocolo (achado 10). Um único import profundo, do achado 4.
Ver ACHADOS.md.
"""
from dataclasses import dataclass
from pathlib import Path
from urllib.error import URLError

from protocolo import PROTOCOLO_CONGELADO, Protocolo

from scene_memory import Scene, SceneMemory

# ACHADO 4: o cliente é duck-typed (basta .complete/.model/.seed), o que é um
# acerto — mas o protocolo é implícito e a única fábrica conhece só
# ollama/openai/echo, então o demo instancia a classe concreta na mão.
from scene_memory.reader.clients import OllamaClient


@dataclass(frozen=True)
class Turno:
    """Um turno já ingerido, com o que ele escreveu na memória."""
    numero: int
    falante: str
    texto: str
    fatos: tuple[tuple[str, str, str], ...]


@dataclass(frozen=True)
class Resposta:
    """O que a cena responde a uma pergunta, e de onde isso veio."""
    valor: str | None
    slot: str | None
    turno_de_origem: int | None
    abstencao: bool


def _erro_de_ollama(erro: Exception, protocolo: Protocolo) -> RuntimeError:
    return RuntimeError(
        f"não consegui falar com o Ollama em {protocolo.host}: {erro}. "
        f"Suba com `ollama serve` e garanta que o modelo {protocolo.modelo} "
        f"está disponível.")


class MemoriaDeConversa:
    """Fachada fina sobre `SceneMemory`, com os nomes do demo."""

    def __init__(self, diretorio_cache: Path | str,
                 protocolo: Protocolo = PROTOCOLO_CONGELADO,
                 chave_da_conversa: str = "chat") -> None:
        self._protocolo = protocolo
        cliente = OllamaClient(model=protocolo.modelo, host=protocolo.host,
                               num_predict=protocolo.tokens_da_resposta)
        self._memoria = SceneMemory(
            diretorio_cache, cliente, conversation_id=chave_da_conversa,
            version=protocolo.versao_extrator, passes=protocolo.passadas,
            merge_sim=protocolo.similaridade_de_merge,
            prev_aware=protocolo.consciente_do_anterior,
            strict=protocolo.abstencao_estrita)

    @property
    def cena(self) -> Scene:
        return self._memoria.scene

    @property
    def protocolo(self) -> Protocolo:
        return self._protocolo

    def registra_turno(self, texto: str, falante: str = "user") -> Turno:
        """Ingere um turno; só a parte assertiva vira memória."""
        try:
            turno = self._memoria.remember(texto, speaker=falante)
        except (URLError, OSError) as erro:
            raise _erro_de_ollama(erro, self._protocolo) from erro
        return Turno(numero=turno.number, falante=turno.speaker,
                     texto=turno.text, fatos=turno.facts)

    def responde(self, pergunta: str) -> Resposta:
        """O que a cena responde — o mesmo caminho de leitura do eval."""
        try:
            recordacao = self._memoria.ask(pergunta)
        except (URLError, OSError) as erro:
            raise _erro_de_ollama(erro, self._protocolo) from erro
        return Resposta(valor=recordacao.value, slot=recordacao.slot,
                        turno_de_origem=recordacao.turn,
                        abstencao=recordacao.abstained)
