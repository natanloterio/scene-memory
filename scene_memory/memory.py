"""`SceneMemory` — memória de uma conversa: entra texto, a cena se atualiza.

Até aqui a biblioteca entregava peças e deixava a montagem com quem chamasse:
construir `MemoryUnit` com id e ts próprios, escolher `cache_key`, lembrar de
aplicar o reparo de valor, separar o que o turno afirma do que ele pergunta.
Todo consumidor refaria isso, e o chat de demo mostrou que refazer errado é
fácil e silencioso — questão ingerida virando fato inventado, cache devolvendo
a conversa anterior, cena montada sem os mecanismos que a pesquisa mediu.

O ciclo inteiro, agora:

    memoria = SceneMemory(cache_dir=..., client=cliente_ollama)
    memoria.remember("me mudei para o Porto")     # extrai e atualiza a cena
    memoria.ask("onde eu moro?")                  # -> Recollection
    memoria.scene                                 # inspeção: slots, histórico

`Scene` continua sendo estrutura pura, sem cache nem rede — é ela que o eval
usa e que o caminho multi-hop pré-registra. Quem carrega o mundo externo é este
objeto.

ORDEM IMPORTA. A extração v3/v4 é guiada: cada unidade recebe um menu dos
rótulos já vistos, para que "nome" não vire um slot separado de "name". Os
turnos entram em ordem cronológica e o `extract_session_facts` reconstrói esse
menu a partir do cache antes de extrair os novos — por isso os turnos
compartilham UMA chave de cache, e não uma por turno.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .client import check_client
from .scene.assembly import build_scene
from .scene.query import resolve_query_llm_select
from .scene.scene import Scene
from .scene.session_facts import extract_session_facts
from .scene.utterance import split_utterance
from .types import MemoryUnit

Triple = tuple[str, str, str]

# Defaults = protocolo congelado da pesquisa (docs/prereg-heldout.md). Mudar
# qualquer um torna a medição incomparável, então mudar é decisão explícita de
# quem chama, não conveniência.
DEFAULT_VERSION = "v4"
DEFAULT_PASSES = 2
DEFAULT_MERGE_SIM = 0.5


@dataclass(frozen=True)
class Turn:
    """Um turno já ingerido e o que ele escreveu na memória."""
    number: int
    text: str
    speaker: str
    asserted: str
    facts: tuple[Triple, ...]

    @property
    def wrote_nothing(self) -> bool:
        return not self.facts


@dataclass(frozen=True)
class Recollection:
    """O que a memória responde, e de onde isso veio."""
    value: str | None
    matched: str | None
    slot: str | None
    turn: int | None

    @property
    def abstained(self) -> bool:
        """A cena não tinha slot para a pergunta — distinto de 'não sei'."""
        return self.value is None


class SceneMemory:
    """Memória conversacional: recebe texto, extrai e mantém a cena.

    Um objeto por conversa. O estado interno é sempre SUBSTITUÍDO, nunca mutado:
    cada turno produz coleções novas e uma cena nova, então um erro no meio de
    um turno não deixa a memória num estado parcial.
    """

    def __init__(self, cache_dir: Path | str, client, *,
                 conversation_id: str = "conversation",
                 select_client=None, version: str = DEFAULT_VERSION,
                 passes: int = DEFAULT_PASSES, merge_sim: float = DEFAULT_MERGE_SIM,
                 prev_aware: bool = True, strict: bool = True) -> None:
        """client: extrai fatos do texto. select_client: escolhe o slot na
        leitura (o mesmo cliente, se omitido). Ambos são duck-typed — basta
        `.complete(system, user)`, `.model` e `.seed`."""
        if client is None:
            raise ValueError("SceneMemory precisa de um cliente de extração")
        check_client(client, "client")
        if select_client is not None:
            check_client(select_client, "select_client")
        self._cache_dir = Path(cache_dir)
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._client = client
        self._select_client = select_client or client
        self._conversation_id = conversation_id
        self._version, self._passes = version, passes
        self._merge_sim, self._prev_aware, self._strict = merge_sim, prev_aware, strict

        self._units: tuple[MemoryUnit, ...] = ()
        self._facts: dict[str, list[Triple]] = {}
        self._turns: tuple[Turn, ...] = ()
        self._scene = Scene()

    @property
    def scene(self) -> Scene:
        """A cena atual — slots, valor corrente, histórico supersedido."""
        return self._scene

    @property
    def turns(self) -> tuple[Turn, ...]:
        return self._turns

    def remember(self, text: str, speaker: str = "user", *,
                 arbitrate: bool = True) -> Turn:
        """Ingere um turno: extrai o que ele AFIRMA e atualiza a cena.

        Pergunta não afirma nada, e ingerir uma faz o extrator inventar fato
        (medido: "e como que se chama meu nome?" produziu `(user, name, "não
        informado")`, que no turno seguinte era o valor corrente do slot). Só a
        parte assertiva entra; um turno que seja só pergunta nem chama o modelo.

        arbitrate=False usa apenas a separação por pontuação, sem a chamada
        extra de LLM que desempata "me mudei para porto, onde eu moro?".
        """
        clean = (text or "").strip()
        if not clean:
            raise ValueError("turno vazio: não há o que extrair")
        if speaker not in ("user", "assistant"):
            raise ValueError(f"speaker deve ser 'user' ou 'assistant', não {speaker!r}")

        spoken = split_utterance(clean, self._client if arbitrate else None)
        number = len(self._turns) + 1
        # a unidade guarda o texto ASSERTIVO: é dele que o reparo de valor puxa
        # os modificadores da oração de origem, e a pergunta não pode entrar aí
        unit = MemoryUnit(id=f"t{number}", text=spoken.asserted or clean,
                          session_id=self._conversation_id, ts=number, speaker=speaker)

        units = self._units + (unit,)
        facts = self._extract(units) if spoken.asserted else dict(self._facts)
        facts.setdefault(unit.id, [])
        scene = build_scene(list(units), facts)

        turn = Turn(number=number, text=clean, speaker=speaker,
                    asserted=spoken.asserted, facts=tuple(facts.get(unit.id, ())))
        self._units, self._facts, self._scene = units, facts, scene
        self._turns = self._turns + (turn,)
        return turn

    def _extract(self, units: tuple[MemoryUnit, ...]) -> dict[str, list[Triple]]:
        """Fatos de TODOS os turnos, com uma chave de cache só.

        Uma chave por conversa, não por turno: a extração guiada ancora os
        rótulos novos nos já vistos, e `extract_session_facts` reconstrói esse
        menu a partir do cache antes de extrair os que faltam. Chave por turno
        extrairia cada um com o menu vazio e "nome" viraria um slot separado de
        "name".
        """
        return extract_session_facts(
            list(units), self._client, cache_key=self._conversation_id,
            version=self._version, passes=self._passes, progress=False,
            cache_dir=self._cache_dir)

    def ask(self, question: str) -> Recollection:
        """O que a memória responde — o mesmo caminho de leitura que o eval mede.

        `value` é o texto legível; `matched` é o valor enriquecido que o matcher
        veria. São diferentes porque o reparo de valor arrasta a oração de
        origem para dentro do objeto.
        """
        clean = (question or "").strip()
        if not clean:
            raise ValueError("pergunta vazia")
        if not self._scene.slots:
            return Recollection(value=None, matched=None, slot=None, turn=None)

        found = resolve_query_llm_select(
            self._scene, clean, self._select_client, merge_sim=self._merge_sim,
            prev_aware=self._prev_aware, strict=self._strict)
        if found is None:
            return Recollection(value=None, matched=None, slot=None, turn=None)
        return Recollection(value=found.display, matched=found.obj,
                            slot=self._scene.slot_of(found.unit) or None,
                            turn=found.unit.ts)
