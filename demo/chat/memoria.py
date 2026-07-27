"""Adaptador entre uma conversa ao vivo e o scene_memory.

Este arquivo é o INSTRUMENTO da investigação de API: ele consome a biblioteca
de fora, e cada import que precisa descer abaixo do topo `scene_memory` está
marcado com `# ACHADO n` e registrado em ACHADOS.md. A regra é: conveniência
aqui não se resolve com import profundo silencioso — vira achado.
"""
import hashlib
from dataclasses import dataclass
from pathlib import Path
from urllib.error import URLError

from protocolo import PROTOCOLO_CONGELADO, Protocolo

from scene_memory import Scene, extract_session_facts, split_utterance

# ACHADO 4: o cliente de LLM é duck-typed (basta .complete/.model/.seed), o que
# é um acerto — mas o protocolo é implícito e a única fábrica conhece apenas
# ollama/openai/echo.
from scene_memory.reader.clients import OllamaClient

# ACHADO 2: a LEITURA não é pública. A biblioteca exporta como construir a cena
# e nada sobre como interrogá-la — metade do ciclo.
from scene_memory.scene.query import resolve_query_llm_select

# ACHADO 3: os mecanismos write-side aceitos pela pesquisa (composição por
# falante, coalescências, reparo de oração, recomposição da enumeração) estão
# em repair_triples, chamado dentro de _retrieve_scene — função PRIVADA do
# harness de eval. Quem seguir a API pública documentada monta a cena sem
# nenhum deles e fica com o pipeline de antes da pesquisa toda.
from scene_memory.scene.value_repair import repair_triples

# ACHADO 1: o tipo de ENTRADA obrigatório não é exportado. Não existe forma de
# chamar extract_session_facts sem descer em scene_memory.types.
from scene_memory.types import MemoryUnit


@dataclass(frozen=True)
class Turno:
    """Um turno já ingerido, com o que ele escreveu na memória."""
    numero: int
    falante: str
    texto: str
    id_unidade: str
    fatos: tuple[tuple[str, str, str], ...]


@dataclass(frozen=True)
class Resposta:
    """O que a cena responde a uma pergunta, e de onde isso veio."""
    valor: str | None
    slot: str | None
    turno_de_origem: int | None
    abstencao: bool


class MemoriaDeConversa:
    """Memória de uma conversa, reconstruída a cada turno.

    Estado interno é sempre SUBSTITUÍDO, nunca mutado: cada turno produz novas
    coleções e uma cena nova. Assim um erro no meio de um turno não deixa a
    memória num estado parcial.
    """

    def __init__(self, diretorio_cache: Path | str,
                 protocolo: Protocolo = PROTOCOLO_CONGELADO,
                 chave_da_conversa: str = "chat") -> None:
        self._protocolo = protocolo
        self._chave = chave_da_conversa
        self._cache = Path(diretorio_cache)
        self._cache.mkdir(parents=True, exist_ok=True)
        self._extrator = OllamaClient(model=protocolo.modelo, host=protocolo.host)
        self._seletor = OllamaClient(model=protocolo.modelo, host=protocolo.host)
        self._unidades: tuple[MemoryUnit, ...] = ()
        self._fatos: dict[str, list[tuple[str, str, str]]] = {}
        self._turnos: tuple[Turno, ...] = ()
        self._cena = Scene()
        # A cena como estava antes do último turno — só para inspeção e para
        # quem quiser perguntar "o que você sabia antes de eu dizer isto?".
        self._cena_anterior = Scene()

    @property
    def cena(self) -> Scene:
        return self._cena

    @property
    def turnos(self) -> tuple[Turno, ...]:
        return self._turnos

    @property
    def protocolo(self) -> Protocolo:
        return self._protocolo

    def registra_turno(self, texto: str, falante: str = "user",
                       afirmado: str | None = None) -> Turno:
        """Ingere um turno: extrai os fatos AFIRMADOS nele e reconstrói a cena.

        Só a parte assertiva vira memória. Pergunta não afirma nada, e ingerir
        uma faz o extrator inventar fato — ver scene_memory.split_utterance.
        Turno que é só pergunta não chega a chamar o modelo.

        afirmado: a parte assertiva já separada pelo chamador (o servidor passa
        um cliente ao split_utterance para arbitrar os turnos que a pontuação
        não resolve). None = separar aqui, sem árbitro; string vazia = o
        chamador decidiu que nada é afirmado.
        """
        texto_limpo = (texto or "").strip()
        if not texto_limpo:
            raise ValueError("turno vazio: não há o que extrair")
        if falante not in ("user", "assistant"):
            raise ValueError(f"falante deve ser 'user' ou 'assistant', não {falante!r}")

        numero = len(self._turnos) + 1
        if afirmado is None:
            afirmado = split_utterance(texto_limpo).asserted
        # a unidade guarda o texto ASSERTIVO: é dele que o reparo de valor puxa
        # os modificadores da oração de origem, e a pergunta não pode entrar aí
        unidade = MemoryUnit(id=f"t{numero}", text=afirmado or texto_limpo,
                             session_id=self._chave, ts=numero, speaker=falante)
        fatos_do_turno = self._extrai(unidade) if afirmado else {unidade.id: []}

        # coleções novas a cada turno — sem mutação do estado anterior
        unidades = self._unidades + (unidade,)
        fatos = {**self._fatos, **fatos_do_turno}
        cena = Scene.from_multi(list(unidades), repair_triples(list(unidades), fatos))
        turno = Turno(numero=numero, falante=falante, texto=texto_limpo,
                      id_unidade=unidade.id,
                      fatos=tuple(fatos_do_turno.get(unidade.id, [])))

        self._cena_anterior = self._cena
        self._unidades, self._fatos, self._cena = unidades, fatos, cena
        self._turnos = self._turnos + (turno,)
        return turno

    def _extrai(self, unidade: MemoryUnit) -> dict[str, list[tuple[str, str, str]]]:
        """Extração de UM turno, com cache endereçado pelo conteúdo.

        ACHADO 5: extract_session_facts é tudo-ou-nada por arquivo de cache — se
        o arquivo existe ele é devolvido inteiro e as unidades novas são
        IGNORADAS, sem erro. Passar a lista crescente com uma chave fixa daria
        um chat cuja memória congela no primeiro turno e não avisa. Daí uma
        chave por turno: correto e incremental, mas é contorno de consumidor,
        não desenho da biblioteca.

        A chave é o HASH DO TEXTO, não o número do turno: numerar faria a
        conversa seguinte reusar os fatos da anterior no turno de mesmo número,
        silenciosamente. Como o conteúdo do cache vem chaveado pelo unit.id de
        quando foi extraído, as triplas são re-chaveadas para a unidade atual.
        """
        digest = hashlib.sha1(unidade.text.encode("utf-8")).hexdigest()[:12]
        try:
            cacheado = extract_session_facts(
                [unidade], self._extrator,
                cache_key=f"{self._chave}_{digest}",
                version=self._protocolo.versao_extrator,
                passes=self._protocolo.passadas,
                progress=False,
                cache_dir=self._cache)
        except (URLError, OSError) as erro:
            raise RuntimeError(
                f"não consegui falar com o Ollama em {self._protocolo.host}: {erro}. "
                f"Suba com `ollama serve` e garanta que o modelo "
                f"{self._protocolo.modelo} está disponível.") from erro

        triplas = [tripla for lista in cacheado.values() for tripla in lista]
        return {unidade.id: triplas}

    def responde(self, pergunta: str, contra_cena_anterior: bool = False) -> Resposta:
        """O que a cena responde — o mesmo caminho de leitura do eval.

        Responde contra a cena ATUAL: como pergunta não escreve mais nada
        (registra_turno só ingere a parte assertiva), um turno misto do tipo
        "me mudei para o Porto. onde eu moro?" precisa enxergar o que ele mesmo
        acabou de afirmar.

        contra_cena_anterior=True responde com o que a memória sabia antes do
        último turno — útil para inspecionar, não para conversar.
        """
        pergunta_limpa = (pergunta or "").strip()
        if not pergunta_limpa:
            raise ValueError("pergunta vazia")
        cena = self._cena_anterior if contra_cena_anterior else self._cena
        if not cena.slots:
            return Resposta(valor=None, slot=None, turno_de_origem=None, abstencao=True)

        try:
            valor = resolve_query_llm_select(
                cena, pergunta_limpa, self._seletor,
                merge_sim=self._protocolo.similaridade_de_merge,
                prev_aware=self._protocolo.consciente_do_anterior,
                strict=self._protocolo.abstencao_estrita)
        except (URLError, OSError) as erro:
            raise RuntimeError(
                f"não consegui falar com o Ollama em {self._protocolo.host}: {erro}") from erro

        if valor is None:
            return Resposta(valor=None, slot=None, turno_de_origem=None, abstencao=True)
        return Resposta(valor=valor.display,
                        slot=cena.slot_of(valor.unit) or None,
                        turno_de_origem=valor.unit.ts,
                        abstencao=False)
