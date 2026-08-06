"""Scene-reader (Stage 2i) — a small reader over the COMPRESSED scene.

The pure structural resolver picks one slot and returns slot.current (obj_acc
0.513). It caps out on two things: multi-faceted queries (picks the wrong slot)
and free-form gold (a single value can't be "Yes" or a sentence — the §2h
inextraível ceiling of ~0.83). This module instead renders the whole scene as a
few hundred words — every slot's values in time order — and lets a small LLM
answer the question, told that the most recent value wins.

Why it beats reading the raw sessions (measured, same model, same top-5
evidence — only the representation changes): the scene is a deconflicted,
entity-grouped, recency-ordered COMPRESSION of ~123k tokens into ~550 words.
The reader over the scene (0.615) beats the reader over the raw top-5 sessions
(0.513, same gemma) by +0.102 at ~16x less input — the noise the scene strips
out is exactly what confuses a reader on raw conversation. It also generates
free-form answers, cracking the obj-match ceiling.

Honest caveat, from §2i: this does NOT beat a strong raw reader, it MATCHES one
at 16x less input — qwen2.5-coder:14b on the same raw sessions also reaches
0.615. The claim is "levels a cheap reader up to a strong one on far less
input", not "beats every raw reader". And the scene-reader oscillated 0.615 ->
0.641 between extraction caches (§2l), so fine comparisons only hold within the
SAME cache.

The full value history (not just `current`) is shown, so a "what was my PREVIOUS
X" question can still be answered — the forgetting-aware axis, for free.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .scene import Scene

# v5 extracts BOTH speakers (write-side complete), but rendering assistant slots
# into every scene tripled it (~592 -> ~1886 words) and diluted the user-fact
# questions (KU 0.641 -> 0.590 measured) — hence the read-side gate below.
#
# Addressing gate for assistant-fact composition (§3c, ported verbatim from
# the assistant-facts branch): assistant facts enter the pipeline only when
# the question addresses the assistant ("you/your/assistant"). Generic by
# construction — it keys on WHO the question addresses, not on any specific
# question — and measured surgical there: 0/336 activations outside the
# assistant-fact target class.
_ASKS_ASSISTANT = re.compile(r"\byou\b|\byour\b|\byours\b|\bassistant\b", re.IGNORECASE)


def wants_assistant_facts(query: str) -> bool:
    return bool(_ASKS_ASSISTANT.search(query))


SYSTEM = (
    "You answer a question from a list of facts about the user, shown in time "
    "order (later = more recent). Some facts were updated — when facts about the "
    "SAME thing conflict, use the MOST RECENT one, unless the question asks about "
    "a past/previous state. Answer with ONLY the value, no explanation."
)

# A variante para pergunta AGREGATIVA ("qual o total?", "how many ao todo") —
# a receita do enumerar-antes-de-contar, o único mecanismo de prompt que pagou
# grande na pesquisa (+6 nas 113 de contagem): trocar SÓ a última frase pelo
# procedimento, sem empilhar instruções e sem licença de abstenção (empilhar
# as duas custou -15 em 156 — lição registrada). Opt-in: o caminho default de
# answer() segue byte-idêntico ao medido.
SYSTEM_ENUMERATE = SYSTEM.replace(
    "Answer with ONLY the value, no explanation.",
    "The question asks for a TOTAL or an aggregate. Do not answer at once. "
    "First write one line per item, each as 'name: current value'. List ONLY "
    "the individual parts the question sums over — a line that already "
    "represents the whole (an overall or initial total) is the answer to "
    "recompute, never an item to list. Use the MOST RECENT value of each "
    "part; when the facts say an amount was added to or taken from a part, "
    "the value you list must already reflect that. Then add up what you "
    "listed. Finish with a single last line, exactly: Total: <the value>")

# A variante que pede PROVENIÊNCIA. Troca a última frase do SYSTEM, como o
# SYSTEM_ENUMERATE faz — não empilha instrução nova por cima, porque empilhar
# já custou -15 em 156 aqui (ver o comentário do SYSTEM_ENUMERATE).
#
# O marcador é `Used:`, nunca `Facts:`: o prompt do leitor já começa com
# "Facts:\n…" e reusar a palavra faria o marcador de saída colidir com o
# cabeçalho de entrada.
SYSTEM_CITED = SYSTEM.replace(
    "Answer with ONLY the value, no explanation.",
    "Answer with ONLY the value, no explanation. Then add one final line, "
    "nothing after it, listing the numbers of the facts you used, exactly "
    "in this form: Used: 3, 7")

# Âncora no FIM (`\Z`): só a ÚLTIMA linha conta como citação. Com `^` em
# MULTILINE e `\Z`, um "Used: 1" no meio do texto não casa — e não deve casar,
# senão o parser mutila uma resposta que por acaso contenha a palavra.
_LINHA_CITACAO = re.compile(r"^[ \t]*used[ \t]*:[ \t]*([0-9][0-9 ,\t]*?)[ \t]*\Z",
                            re.IGNORECASE | re.MULTILINE)


def split_citation(bruto: str) -> tuple[str, tuple[int, ...]]:
    """Separa o texto da resposta da linha final de citação.

    Devolve `(texto, indices)`. Quando a linha não existe ou não casa o
    formato, devolve o bruto INTEIRO e nenhum índice: mutilar a resposta por
    causa de uma citação malformada seria trocar um defeito por outro pior.
    """
    # rstrip ANTES de casar: saída de modelo quase sempre termina em \n, e
    # `\Z` não perdoa. Sem isto, toda citação real seria lida como ausente.
    bruto = (bruto or "").rstrip()
    achado = _LINHA_CITACAO.search(bruto)
    if achado is None:
        return bruto.strip(), ()
    indices = tuple(int(n) for n in re.findall(r"\d+", achado.group(1)))
    return bruto[:achado.start()].strip(), indices


@dataclass(frozen=True)
class FatoCitado:
    """Um fato que o leitor disse ter usado, resolvido contra a cena."""
    indice: int
    slot: str
    sujeito: str
    relacao: str
    valor: str
    corrente: bool
    turno: int
    unidade: str


@dataclass(frozen=True)
class Alerta:
    """O que o CÓDIGO contestou na citação do leitor.

    `codigo` é estável para teste asseverar; `detalhe` é para humano ler.
    """
    codigo: str
    detalhe: str


def resolve_citations(indices, rows, texto):
    """Resolve os números citados contra as linhas da cena, e confere.

    Confere só o que é estrutural — se o índice existe e se o valor citado é
    o corrente do slot. NÃO tenta julgar se o fato citado é o fato certo para
    a pergunta: isso exige semântica que o código não tem, e fingir que tem
    seria cometer aqui o mesmo erro que este verificador existe para expor.
    """
    por_indice = {linha.index: linha for linha in rows}
    correntes = {linha.slot_key: linha.display
                 for linha in rows if linha.current}
    fatos, alertas, vistos = [], [], set()

    if not indices:
        alertas.append(Alerta("sem_citacao",
                              "the reader cited no fact at all"))

    for indice in indices:
        if indice in vistos:
            continue
        vistos.add(indice)
        linha = por_indice.get(indice)
        if linha is None:
            alertas.append(Alerta(
                "indice_invalido",
                f"cited #{indice}; the scene has {len(rows)} lines"))
            continue
        fatos.append(FatoCitado(
            indice=linha.index, slot=linha.slot_key, sujeito=linha.subject,
            relacao=linha.relation, valor=linha.display,
            corrente=linha.current, turno=linha.ts, unidade=linha.unit_id))
        if not linha.current:
            # A ressalva não é decoração. Medido (2026-08-05, gemma4:12b): à
            # pergunta "qual ERA o orçamento inicial?", o modelo citou o valor
            # superado — e citá-lo estava CERTO, porque o SYSTEM autoriza
            # ("unless the question asks about a past/previous state"). Sem a
            # ressalva, o alerta acusa a resposta correta. Distinguir presente
            # de passado é a semântica que este verificador recusa ter, então
            # o conserto é dizer o que se sabe, não adivinhar o resto.
            alertas.append(Alerta(
                "valor_superado",
                f"#{linha.index} '{linha.relation}' = {linha.display}; "
                f"the current one is {correntes.get(linha.slot_key)!r}. "
                f"Expected when the question is about a previous state."))
        if linha.display.lower() not in (texto or "").lower():
            alertas.append(Alerta(
                "valor_ausente_no_texto",
                f"#{linha.index} = {linha.display!r} does not appear in the answer "
                f"(paraphrase is legitimate; this is information, not an error)"))
    return tuple(fatos), tuple(alertas)


_LINHA_ITEM = re.compile(r"^(?!total\b).*?:\s*.*?([\d][\d.,]*)\s*$",
                         re.I | re.M)
_LINHA_TOTAL = re.compile(r"^(total\s*:\s*)(.*)$", re.I | re.M)


def _numero(bruto: str) -> float | None:
    """'450.000' (milhar BR) / '450,000' (milhar EN) / '26.5' -> float."""
    limpo = bruto.strip().rstrip(".,")
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", limpo):
        return float(limpo.replace(".", ""))
    if re.fullmatch(r"\d{1,3}(,\d{3})+", limpo):
        return float(limpo.replace(",", ""))
    try:
        return float(limpo.replace(",", "."))
    except ValueError:
        return None


def recompute_total(texto: str) -> str:
    """Soma por código a enumeração do leitor e corrige a linha Total.

    A receita da leitura agregativa: o modelo ENUMERA bem e SOMA mal (medido:
    listou linhas que somam 1.790.000 e escreveu 'Total: 1.840.000'). Quando a
    resposta tem >= 2 linhas-item numéricas e uma linha 'Total:', o total é
    recomputado deterministicamente. Sem esse formato, o texto volta intacto.
    """
    if not texto or not _LINHA_TOTAL.search(texto):
        return texto
    corpo = _LINHA_TOTAL.split(texto)[0]
    valores = [_numero(m.group(1)) for m in _LINHA_ITEM.finditer(corpo)]
    valores = [v for v in valores if v is not None]
    if len(valores) < 2:
        return texto
    soma = sum(valores)
    novo = f"{soma:,.0f}".replace(",", ".") if soma == int(soma) else f"{soma:.2f}"
    return _LINHA_TOTAL.sub(lambda m: f"{m.group(1)}{novo}", texto, count=1)


@dataclass(frozen=True)
class SceneRow:
    """Uma linha da cena como o LEITOR a vê, com a origem preservada.

    `index` é 1-based e casa com a numeração do prompt: é o que torna a
    citação do modelo resolvível de volta para um fato concreto.
    """
    index: int
    slot_key: str
    subject: str
    relation: str
    obj: str
    display: str
    current: bool
    ts: int
    unit_id: str


def scene_rows(scene: Scene, include_assistant: bool = True) -> tuple[SceneRow, ...]:
    """A cena como registros numerados, na ordem em que o leitor os recebe.

    `render_scene` formata ISTO. Ter as duas coisas saindo da mesma função é o
    que garante que o número citado pelo modelo e o número renderizado sejam o
    mesmo número.
    """
    brutas = []
    for slot in scene.slots.values():
        if not include_assistant and slot.subject == "assistant":
            continue
        atual = slot.current
        for value in slot.values:
            brutas.append((value.unit.ts, slot, value, value is atual))
    # ordena SÓ por ts, como sempre: sort estável, empate mantém a ordem de
    # extração. Ordenar pela tupla inteira compararia Slot no desempate e
    # quebraria (ou reordenaria) — o teste-ouro existe por causa disto.
    brutas.sort(key=lambda bruta: bruta[0])
    return tuple(
        SceneRow(index=indice + 1, slot_key=slot.key, subject=slot.subject,
                 relation=slot.relation, obj=value.obj, display=value.display,
                 current=corrente, ts=ts, unit_id=value.unit.id)
        for indice, (ts, slot, value, corrente) in enumerate(brutas))


def render_scene(scene: Scene, include_assistant: bool = True) -> str:
    """The scene as compact numbered lines, every value in chronological order.

    include_assistant=False drops slots whose subject is the assistant — the
    read-side gate for user-fact questions (§3c). Default True keeps every
    published render byte-identical for v1-v4 scenes (which have no assistant
    slots anyway)."""
    return "\n".join(f"{row.index}. {row.subject} {row.relation}: {row.obj}"
                     for row in scene_rows(scene, include_assistant))


# O leitor vive em `SceneMemory.answer`. Estava aqui como `answer_from_scene` e
# o método apenas delegava — duas portas para o mesmo quarto, e a de fora
# recebia uma `Scene`, que não basta: os fatos do assistente vêm de uma segunda
# extração que só a memória sabe rodar. `SYSTEM` e `render_scene` ficam neste
# módulo porque são as PEÇAS do leitor, usadas também pelo eval e pelo
# leitor-de-slot abaixo.


# --- slot-reader: a micro-reader over ONE resolved slot's history -----------
#
# Between "pure structure" (return slot.current verbatim, obj_acc) and the
# scene-reader (read the WHOLE ~550-word scene) there is a cheaper point on the
# cost-accuracy curve: read only the winning slot's merged pool (~10-50 words)
# and GENERATE the answer. This cracks the inextraível ceiling honestly —
# yes/no and phrase golds come from evidence, not from a presence->yes rule —
# and keeps the input ~10x smaller than the scene-reader's.

SLOT_SYSTEM = (
    "You answer ONE question from the history of a single fact, shown in time "
    "order (later = more recent). Prefer the MOST RECENT value, unless the "
    "question asks about a past/previous state. If the fact history cannot "
    "answer the question, reply exactly: unknown. Answer with ONLY the value "
    "or a short phrase, no explanation."
)


def render_pool(pool, label: str = "") -> str:
    """A merged slot pool (list[SlotValue], chronological) as numbered lines.
    `label` is the winning slot's "subject | relation" — without it the reader
    sees bare values ("1. three / 2. four") with no idea what fact they are
    (measured: -4 hits vs structure on the same cache)."""
    head = f"Fact: {label}\n" if label else ""
    return head + "\n".join(f"{index + 1}. {value.obj}"
                            for index, value in enumerate(pool))


def answer_from_pool(pool, query: str, client, label: str = "") -> str:
    """Generate an answer by reading ONE slot's labeled value history."""
    return client.complete(
        SLOT_SYSTEM,
        f"Fact history:\n{render_pool(pool, label)}\n\nQuestion: {query}\nAnswer:")
