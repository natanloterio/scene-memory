"""O que um turno de conversa AFIRMA e o que ele PERGUNTA.

Pré-requisito de qualquer consumidor conversacional, e por muito tempo ausente
daqui porque o benchmark não precisa dele: no LongMemEval o corpus e a pergunta
chegam separados por construção. Num chat o mesmo texto é as duas coisas, e
ingerir a pergunta é destrutivo — o extrator inventa fato a partir dela.

Medido no chat de demo: `"e como que se chama meu nome?"` produziu a tripla
`(user, name, "não informado")`, que no turno seguinte era o valor CORRENTE do
slot, com o nome verdadeiro empurrado para o histórico. A memória passou a
responder "Você não informou o seu nome" com uma coisa que ela mesma inventou.

Dois níveis, e o barato resolve a maioria:

1. PONTUAÇÃO (`split_by_punctuation`) — frase terminada em '?' é pergunta, o
   resto é afirmação. Determinístico, sem custo, sem vocabulário. Deliberadamente
   não há lista de palavras interrogativas: tabela de keywords é overfit medido
   neste projeto (a ablação do walk), e sintaxe generaliza onde vocabulário não.

2. ÁRBITRO (`split_utterance` com um cliente) — a pontuação sozinha erra quando
   afirmação e pergunta dividem a MESMA frase: `"me mudei para porto, onde eu
   moro?"` não tem ponto final, termina em '?', e a mudança para o Porto se
   perde. Aí o próprio modelo separa, e só nos turnos que `needs_arbitration`
   marca como duvidosos.

Em toda falha do árbitro — resposta ilegível, texto inventado em vez de copiado,
modelo fora do ar — o resultado é "é só pergunta". É o lado seguro do erro:
perde-se uma afirmação, mas não se escreve fato inventado na memória.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# mantém o delimitador junto da frase que ele fecha
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")

# Uma frase só, terminando em '?', mas com vírgula ou comprida: a pontuação a lê
# como pergunta pura e pode estar perdendo o que ela afirma.
_WORDS_TO_ARBITRATE = 6

# O árbitro copia o turno em duas linhas; um cliente afinado para extração
# (num_predict=32) trunca a resposta e devolveria uma separação incompleta —
# silenciosamente. Falha alto em vez disso.
MIN_ARBITER_BUDGET = 96

_ARBITER_SYSTEM = (
    "Divida o texto do usuário em duas partes: o que ele AFIRMA (informação "
    "sobre ele mesmo ou sobre o mundo) e o que ele PERGUNTA. Copie as palavras "
    "do original, não reescreva. Se não houver afirmação, deixe AFIRMA vazio; "
    "se não houver pergunta, deixe PERGUNTA vazio. Responda exatamente em duas "
    "linhas:\nAFIRMA: <...>\nPERGUNTA: <...>")


@dataclass(frozen=True)
class Utterance:
    """As duas metades de um turno. Vazias quando a metade não existe."""
    asserted: str
    asked: str

    @property
    def is_question_only(self) -> bool:
        """Nada a escrever na memória."""
        return not self.asserted


def _sentences(text: str) -> list[str]:
    return [sentence.strip() for sentence in _SENTENCE_END.split(text or "") if sentence.strip()]


def split_by_punctuation(text: str) -> Utterance:
    """Separação determinística por pontuação — sem LLM, sem vocabulário."""
    sentences = _sentences(text)
    return Utterance(
        asserted=" ".join(s for s in sentences if not s.endswith("?")),
        asked=" ".join(s for s in sentences if s.endswith("?")),
    )


def needs_arbitration(text: str) -> bool:
    """True quando a pontuação pode estar engolindo uma afirmação.

    Só marca o caso duvidoso — uma frase única interrogativa com vírgula ou
    longa. Marcar à toa custa uma chamada ao modelo, nunca uma separação errada.
    """
    sentences = _sentences(text)
    if len(sentences) != 1 or not sentences[0].endswith("?"):
        return False
    return "," in sentences[0] or len(sentences[0].split()) >= _WORDS_TO_ARBITRATE


def _labelled_line(answer: str, label: str) -> str:
    for line in answer.splitlines():
        if line.strip().upper().startswith(label):
            return line.split(":", 1)[1].strip()
    return ""


def _arbitrate(text: str, client) -> Utterance:
    """Separação arbitrada pelo modelo, com o erro caindo para o lado seguro."""
    budget = getattr(client, "num_predict", None)
    if budget is not None and budget < MIN_ARBITER_BUDGET:
        raise ValueError(
            f"client with num_predict={budget} would truncate the split; the arbiter "
            f"copies the turn across two lines and needs at least "
            f"{MIN_ARBITER_BUDGET}. Pass a generation client, not the extraction one.")

    try:
        answer = client.complete(_ARBITER_SYSTEM, text) or ""
    except Exception:                       # noqa: BLE001 - qualquer falha do provedor
        return Utterance(asserted="", asked=text)

    asserted = _labelled_line(answer, "AFIRMA")
    asked = _labelled_line(answer, "PERGUNTA")
    if not asserted and not asked:
        return Utterance(asserted="", asked=text)
    # o árbitro deve COPIAR do original; se inventou texto, não é de confiança
    if asserted and asserted.lower() not in text.lower():
        return Utterance(asserted="", asked=text)
    return Utterance(asserted=asserted, asked=asked or text)


def split_utterance(text: str, client=None) -> Utterance:
    """O que o turno afirma e o que pergunta.

    Sem `client`, é só a pontuação — determinístico e grátis, correto na maioria
    dos turnos. Com `client`, os turnos ambíguos vão ao árbitro; o cliente
    precisa de orçamento de geração (ver MIN_ARBITER_BUDGET), não o de extração.
    """
    clean = (text or "").strip()
    if not clean:
        return Utterance(asserted="", asked="")
    if client is not None and needs_arbitration(clean):
        return _arbitrate(clean, client)
    return split_by_punctuation(clean)
