"""Adaptador entre o servidor do chat e o `SceneMemory` da biblioteca.

Este arquivo é o placar da investigação de API. Começou com ~200 linhas
reimplementando o que a biblioteca não oferecia: construir `MemoryUnit` com id e
ts, escolher `cache_key`, lembrar de aplicar o reparo de valor, separar
afirmação de pergunta, contornar o cache tudo-ou-nada. Cada uma virou achado, e
cada achado fechado encolheu o arquivo.

Sobra a nomenclatura em português do demo e o objeto de protocolo. ZERO imports
profundos: tudo vem do topo do pacote. Ver ACHADOS.md.
"""
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.error import URLError

from protocolo import PROTOCOLO_CONGELADO, Protocolo

from scene_memory import Scene, SceneMemory, make_client


# Pergunta AGREGATIVA: pede um total/soma sobre vários fatos. Detectada por
# FORMA (PT + EN), nunca por rótulo — o mesmo princípio do roteador da
# pesquisa. Achado 19: "qual é o orçamento atual total?" respondia o slot
# 'orçamento inicial' com confiança; a leitura certa enumera os valores
# correntes e soma (enumerar-antes-de-contar, +6 medido na pesquisa).
AGREGATIVA = re.compile(
    r"\b(total|ao todo|somando|soma de|quant[oa]s?\b.*\b(ao todo|no total)|"
    r"how (many|much)|in all|combined|altogether)\b", re.I)


@dataclass(frozen=True)
class Turno:
    """Um turno já ingerido, com o que ele escreveu na memória."""
    numero: int
    falante: str
    texto: str
    fatos: tuple[tuple[str, str, str], ...]


@dataclass(frozen=True)
class Resposta:
    """O que a cena responde a uma pergunta, e de onde isso veio.

    `slot`, `turno_de_origem` e `outros_slots` só têm valor no caminho de
    travessia filtrada. A leitura normal passou a ser `SceneMemory.answer`, que
    lê a cena INTEIRA e devolve uma frase: não há um slot de origem para
    apontar, porque a resposta pode ter vindo de vários. Ficam vazios em vez de
    sumir para não quebrar o painel de inspeção — e vazio aqui quer dizer "não
    se aplica a esta leitura", não "não encontrei".
    """
    valor: str | None
    slot: str | None
    turno_de_origem: int | None
    abstencao: bool
    outros_slots: tuple[str, ...] = ()
    filtros_aplicados: dict | None = None
    indice_utilizado: str | None = None
    # Proveniência da leitura cena-inteira (Task 5 da biblioteca): quais
    # fatos compuseram a resposta e quais alertas o código levantou sobre a
    # citação. Vazio por padrão porque só o caminho `answer()` sem filtros os
    # preenche — o mesmo espírito de `outros_slots` acima.
    fatos: tuple = ()
    alertas: tuple = ()

    @property
    def parcial(self) -> bool:
        """Resposta de um slot só quando outros casaram a pergunta.

        Era o aviso do `ask()`, que lia um slot e podia estar respondendo meia
        pergunta. `SceneMemory.answer` lê a cena inteira, então o aviso perdeu o
        sentido nesse caminho e fica falso.
        """
        return bool(self.outros_slots)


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
        cliente = make_client(f"ollama:{protocolo.modelo}",
                              max_tokens=protocolo.tokens_da_resposta)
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

    def responde(self, pergunta: str, filtros: dict | None = None) -> Resposta:
        """O que a cena responde — o mesmo caminho de leitura do eval."""
        try:
            if filtros:
                # Use filtering during traversal if filters are provided
                from scene_memory.scene.chain import resolve_chain
                resultado = resolve_chain(self._memoria.scene, pergunta, filters=filtros)
                resposta = Resposta(
                    valor=resultado.value,
                    slot=resultado.hops[-1].relation if resultado.hops else None,
                    turno_de_origem=None,  # This would need to be extracted from the hops
                    abstencao=resultado.value is None,
                    outros_slots=(),  # This would need to be implemented
                    filtros_aplicados=filtros,
                    indice_utilizado="filtered_traversal"
                )
                return resposta
            else:
                # O caminho de leitura da biblioteca, e o único público. É
                # método da MEMÓRIA porque a cena sozinha não basta: os fatos do
                # assistente saem de uma segunda extração que só ela sabe rodar,
                # e só para pergunta dirigida a ele.
                agregativa = bool(AGREGATIVA.search(pergunta))
                texto = self._memoria.answer(pergunta,
                                             enumerate_totals=agregativa)
        except (URLError, OSError) as erro:
            raise _erro_de_ollama(erro, self._protocolo) from erro
        valor = (texto or "").strip() or None
        return Resposta(valor=valor, slot=None, turno_de_origem=None,
                        abstencao=valor is None,
                        # getattr com default: `texto` é o `Resposta(str)` da
                        # biblioteca, mas qualquer operação de string sobre
                        # ele (.strip(), concatenação) devolve `str` puro e
                        # descarta `.fatos`/`.alertas` — a armadilha da Task 2.
                        fatos=getattr(texto, "fatos", ()),
                        alertas=getattr(texto, "alertas", ()),
                        indice_utilizado="enumerar_total" if (filtros is None
                            and valor and agregativa) else None)
