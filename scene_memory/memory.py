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
    memoria.answer("onde eu moro?")               # -> Resposta: str + .fatos e .alertas
    memoria.scene                                 # inspeção: slots, histórico

LEITURA É UMA SÓ, e é `answer`. A resolução por slot (`_ask`) virou privada: ela
devolve UM slot, e a assinatura não dizia isso. Ver o docstring dela.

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

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .client import check_client
from .scene.answer import SYSTEM_CITED as SYSTEM_LEITOR_CITADO
from .scene.answer import SYSTEM_ENUMERATE as SYSTEM_LEITOR_ENUMERADO
from .scene.answer import (recompute_total, render_scene, resolve_citations,
                           scene_rows, split_citation, wants_assistant_facts)
from .scene.assembly import build_scene
from .scene.query import matching_slots, resolve_query_llm_select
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
DEFAULT_ASSISTANT_VERSION = "a1"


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
    """O que a memória responde, de onde isso veio, e o que ficou de fora."""
    value: str | None
    matched: str | None
    slot: str | None
    turn: int | None
    other_matching_slots: tuple[str, ...] = ()

    @property
    def abstained(self) -> bool:
        """A cena não tinha slot para a pergunta — distinto de 'não sei'."""
        return self.value is None

    @property
    def may_be_partial(self) -> bool:
        """A leitura devolve UM slot. Quando a pergunta casa outros, a resposta
        cobre só parte do que foi perguntado.

        "qual é meu nome completo?" casa `user|name` e `user|sobrenome` e volta
        com um deles. A biblioteca não compõe resposta entre slots (isso é o
        caminho multi-hop, experimento à parte); o mínimo honesto é DIZER que a
        resposta pode estar incompleta, em vez de entregá-la com cara de
        completa.
        """
        return bool(self.other_matching_slots)


class Resposta(str):
    """O texto da leitura, com a proveniência do que o compôs.

    Herda de `str` DE PROPÓSITO: `answer()` é consumido pelo eval e por testes
    que comparam, medem e serializam o retorno como string. Trocar por uma
    dataclass obrigaria a editar todos eles — e o eval é o artefato medido.

    ATENÇÃO: operação de string devolve `str` PURO e DESCARTA `fatos` e
    `alertas`. `resposta.strip()` perde a proveniência. Quem precisa dela
    guarda o objeto antes de mexer no texto.
    """

    def __new__(cls, texto: str, fatos: tuple = (), alertas: tuple = ()):
        obj = super().__new__(cls, texto)
        obj.fatos = tuple(fatos)
        obj.alertas = tuple(alertas)
        return obj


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
                 prev_aware: bool = True, strict: bool = True,
                 assistant_version: str | None = DEFAULT_ASSISTANT_VERSION,
                 assistant_gate: Callable[[str], bool] | None = None) -> None:
        """client: extrai fatos do texto. select_client: escolhe o slot na
        leitura (o mesmo cliente, se omitido). Ambos são duck-typed — ver
        `scene_memory.client.LLMClient`.

        assistant_version / assistant_gate: a composição por falante (§3c). Ver
        `_scene_for`. `assistant_version=None` desliga."""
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
        self._assistant_version = assistant_version
        self._assistant_gate = assistant_gate or wants_assistant_facts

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
        if self._cache_dir is None:
            raise RuntimeError(
                "esta memória é de leitura (`for_scene`): não há cache nem "
                "extração, então o turno não teria onde entrar")
        clean = (text or "").strip()
        if not clean:
            raise ValueError("turno vazio: não há o que extrair")
        if speaker not in ("user", "assistant"):
            raise ValueError(f"speaker deve ser 'user' ou 'assistant', não {speaker!r}")

        spoken = split_utterance(clean, self._client if arbitrate else None)
        number = len(self._turns) + 1

        # Turno só-pergunta NÃO cria unidade nenhuma. A versão anterior criava
        # a unidade com `spoken.asserted or clean` — e o fallback punha a
        # PERGUNTA INTEIRA no texto. O guard deste turno segurava a extração,
        # mas a unidade envenenada ficava em `units`, e a re-extração POR
        # CONVERSA do turno assertivo seguinte lia todas as unidades e extraía
        # fato da pergunta (achado 14 do demo: "Quando for que eu ligue o meu
        # cão para passear?" virou `(user, action performed, "ligue o meu cão
        # para passear")`). Pergunta não afirma nada; o turno fica registrado,
        # a memória não.
        if not spoken.asserted:
            turn = Turn(number=number, text=clean, speaker=speaker,
                        asserted="", facts=())
            self._turns = self._turns + (turn,)
            return turn

        # a unidade guarda o texto ASSERTIVO: é dele que o reparo de valor puxa
        # os modificadores da oração de origem, e a pergunta não pode entrar aí
        unit = MemoryUnit(id=f"t{number}", text=spoken.asserted,
                          session_id=self._conversation_id, ts=number, speaker=speaker)

        units = self._units + (unit,)
        facts = self._extract(units)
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

    def answer(self, question: str, *, gate_assistant: bool = False,
               enumerate_totals: bool = False) -> Resposta:
        """A leitura da biblioteca: lê a cena inteira e responde em texto.

        Método da MEMÓRIA, não da cena. A `Scene` é estrutura pura — nenhum
        método dela toca em rede — e é por isso que o eval e o caminho multi-hop
        constroem em cima dela. Além disso a cena sozinha não basta: os fatos do
        assistente vêm de uma segunda extração (`_scene_for`) que só roda para
        pergunta dirigida a ele, e ler a cena crua responderia "what did you
        recommend?" a partir de uma cena que nunca teve a recomendação dentro.
        Quem tem a cena, o portão e o cliente é este objeto.

        gate_assistant=True aplica o portão do lado da RENDERIZAÇÃO: os slots do
        assistente só aparecem quando a pergunta se dirige a ele. É o que o eval
        usa, porque lá a composição já foi feita à mão antes.

        CENA VAZIA CHAMA O MODELO ASSIM MESMO. Eu tinha posto um atalho aqui —
        sem slots, devolve "" sem gastar chamada — e ele quebrou três testes do
        eval no momento em que o eval passou a entrar por este método. O atalho
        não é neutro: com a cena vazia o leitor recebe a lista de fatos em branco
        e o que ele faz nessa situação É PARTE DA MEDIÇÃO (é a abstenção). Curto-
        circuitar isso mudaria calado todo número já publicado. Se um dia valer a
        pena poupar a chamada, é decisão de produto e vem com remedição junto.
        """
        clean = (question or "").strip()
        if not clean:
            raise ValueError("pergunta vazia")
        incluir = wants_assistant_facts(clean) if gate_assistant else True
        # `render_scene` e `scene_rows` têm de receber a MESMA cena e o MESMO
        # `include_assistant` — senão os índices citados apontam para fatos
        # errados, o defeito silencioso mais perigoso deste desenho. Por isso
        # `_scene_for` é chamado UMA vez e guardado, não repetido abaixo.
        cena_lida = self._scene_for(clean)
        fatos = render_scene(cena_lida, include_assistant=incluir)
        # enumerate_totals=True: pergunta agregativa — enumerar itens com o
        # valor CORRENTE de cada um e somar (achado 19 do demo: "orçamento
        # atual total?" respondia o slot 'inicial' com confiança). Opt-in:
        # o default segue byte-idêntico ao caminho medido. No caminho
        # enumerado, raciocínio LIGADO e orçamento de saída maior — a receita
        # medida da rota de contagem (enumerar sem raciocínio erra a soma;
        # foi o que a primeira rodada do achado 19 mostrou: somou 1.840.000
        # de linhas que não somam isso). Restaurados em seguida: o cliente é
        # compartilhado com as demais leituras.
        prompt = f"Facts:\n{fatos}\n\nQuestion: {clean}\nAnswer:"
        if not enumerate_totals:
            bruto = self._select_client.complete(SYSTEM_LEITOR_CITADO, prompt)
            # `scene_rows` só é preciso neste ramo, que resolve a citação. Usa
            # a MESMA `cena_lida` e o MESMO `incluir` de `render_scene` acima
            # (ver comentário acima) — é o que mantém o índice citado apontando
            # para o fato certo.
            linhas = scene_rows(cena_lida, include_assistant=incluir)
            return self._com_proveniencia(bruto, linhas)
        # SEM think aqui: gemma+think via Ollama devolve resposta VAZIA (a
        # armadilha do §2f da pesquisa — gasta o orçamento pensando). O modelo
        # enumera bem e SOMA mal; a soma é recomputada por CÓDIGO
        # (recompute_total), que é determinístico. Só o teto de saída sobe,
        # restaurado em seguida (o cliente é compartilhado).
        cliente = self._select_client
        tinha_teto = getattr(cliente, "num_predict", None)
        try:
            if hasattr(cliente, "num_predict"):
                cliente.num_predict = max(tinha_teto or 0, 1024)
            bruto = cliente.complete(SYSTEM_LEITOR_ENUMERADO, prompt)
            # SEM citação e SEM resolução no caminho enumerado: o
            # SYSTEM_ENUMERATE não pede citação, então rodar o parser aqui só
            # geraria um alerta `sem_citacao` em toda pergunta agregativa — e
            # arriscaria cortar uma linha que por acaso casasse o marcador.
            return Resposta(recompute_total(bruto))
        finally:
            if tinha_teto is not None:
                cliente.num_predict = tinha_teto

    def _com_proveniencia(self, bruto: str, linhas) -> "Resposta":
        """Separa a citação do texto e resolve os índices contra a cena."""
        texto, indices = split_citation(bruto)
        citados, alertas = resolve_citations(indices, linhas, texto)
        return Resposta(texto, citados, alertas)

    @classmethod
    def for_scene(cls, scene: Scene, client) -> "SceneMemory":
        """Memória de LEITURA sobre uma cena que alguém já montou.

        O eval monta cenas por outras rotas — recuperação sobre um dataset,
        cache de extração, composição por falante feita à mão — e precisa ler
        UMA delas. Sem este construtor, ou o eval reimplementa o prompt do
        leitor, ou a biblioteca volta a ter dois jeitos de responder. A primeira
        é pior: o prompt é o artefato medido, e duas cópias divergem em silêncio.

        Não escreve. `remember` levanta erro, porque aqui não há cache nem
        extração — devolver o turno como se tivesse entrado seria mentir.
        """
        memoria = cls.__new__(cls)
        memoria._cache_dir = None
        memoria._client = memoria._select_client = client
        memoria._conversation_id = "cena-pronta"
        memoria._version, memoria._passes = DEFAULT_VERSION, DEFAULT_PASSES
        memoria._merge_sim = DEFAULT_MERGE_SIM
        memoria._prev_aware = memoria._strict = True
        memoria._assistant_version = None      # a composição já veio pronta
        memoria._assistant_gate = wants_assistant_facts
        memoria._units, memoria._facts, memoria._turns = (), {}, ()
        memoria._scene = scene
        return memoria

    def _ask(self, question: str) -> Recollection:
        """Resolução por slot — PRIVADA, e é por causa do limite abaixo.

        `value` é o texto legível; `matched` é o valor enriquecido que o matcher
        veria. São diferentes porque o reparo de valor arrasta a oração de
        origem para dentro do objeto.

        LEITURA DE UM SLOT SÓ. A resolução escolhe o melhor slot e para aí:
        nenhuma pergunta cuja resposta atravesse dois fatos é respondida por
        inteiro. Quando outros slots também casam a pergunta,
        `may_be_partial` fica verdadeiro e `other_matching_slots` os nomeia —
        para o chamador poder dizer isso a quem perguntou.

        POR QUE SAIU DA API. Esse limite é a categoria inteira de multi-sessão
        do benchmark: "quantas aulas eu faço por semana", cuja resposta são
        quatro slots somados, não devolve 3 em vez de 5 por erro de leitura —
        devolve um slot, porque é o que o método faz. E ele estava exposto ao
        lado do leitor de cena inteira (hoje `answer`), que é o caminho de que
        saem TODOS os números medidos — `eval/` não chama nenhum outro. Quem
        usasse a biblioteca escolhia entre os dois sem nada na assinatura que
        dissesse qual foi medido.
        """
        clean = (question or "").strip()
        if not clean:
            raise ValueError("pergunta vazia")
        if not self._scene.slots:
            return Recollection(value=None, matched=None, slot=None, turn=None)

        scene = self._scene_for(clean)
        found = resolve_query_llm_select(
            scene, clean, self._select_client, merge_sim=self._merge_sim,
            prev_aware=self._prev_aware, strict=self._strict)
        if found is None:
            return Recollection(value=None, matched=None, slot=None, turn=None)
        answered = scene.slot_of(found.unit) or None
        outros = tuple(slot.key for slot in matching_slots(scene, clean)
                       if slot.key != answered)
        return Recollection(value=found.display, matched=found.obj,
                            slot=answered, turn=found.unit.ts,
                            other_matching_slots=outros)

    def _scene_for(self, question: str) -> Scene:
        """A cena que responde ESTA pergunta — com composição por falante quando
        a pergunta se dirige ao assistente.

        Espelha o `_retrieve_scene` do harness: o extrator mira fatos do USUÁRIO,
        e os do assistente entram por uma segunda extração (versão `a1`) unida à
        primeira. A união é de LEITURA e condicional à pergunta porque render
        assistente em toda cena triplicou o texto e diluiu as perguntas sobre o
        usuário (0.641 -> 0.590 medido). Sem isto, o SceneMemory rodaria um
        write-side diferente do que a pesquisa mede — a biblioteca prometeria o
        pipeline medido e entregaria outro.

        LIMITE DECLARADO: o portão default é um regex em INGLÊS
        ("you/your/yours/assistant"), portado verbatim da pesquisa e medido lá
        (0/336 ativações fora da classe alvo). Numa conversa em outra língua ele
        nunca dispara — passe `assistant_gate` para o seu idioma. Mudar o default
        mudaria a medição congelada, então ele fica.
        """
        if not self._assistant_version or not self._units:
            return self._scene
        if not self._assistant_gate(question):
            return self._scene

        units = list(self._units)
        assistant_facts = extract_session_facts(
            units, self._client, cache_key=self._conversation_id,
            version=self._assistant_version, passes=self._passes, progress=False,
            cache_dir=self._cache_dir)
        merged = {unit.id: list(self._facts.get(unit.id, ()))
                  + list(assistant_facts.get(unit.id, ()))
                  for unit in units}
        return build_scene(units, merged)
