"""O que, num turno de conversa, é AFIRMAÇÃO — e portanto pode virar memória.

Uma pergunta não afirma nada. Ingerir uma faz o extrator inventar fato: medido
no demo, "e como que se chama meu nome?" produziu a tripla
`(user, name, não informado)`, que no turno seguinte virou o valor corrente do
slot e empurrou o nome verdadeiro para o histórico — a memória passou a
responder com o que ela própria inventou.

O corte é por pontuação, não por vocabulário: frase terminada em '?' é
interrogativa e sai; o resto do turno é preservado. Assim "Fui ao médico ontem.
O que você acha?" ainda escreve a ida ao médico.

Limite conhecido e assumido: pergunta sem ponto de interrogação ("me diz como
eu me chamo") passa por afirmação. A alternativa seria uma lista de palavras
interrogativas — exatamente o tipo de tabela de keywords que a pesquisa deste
repo já provou ser overfit. Fica a pontuação, que é sintaxe, não vocabulário.
"""
import re

# mantém o delimitador junto da frase que ele fecha
_FIM_DE_FRASE = re.compile(r"(?<=[.!?])\s+")


def partes_assertivas(texto: str) -> str:
    """O texto sem as frases interrogativas. String vazia se não sobrar nada."""
    frases = [frase.strip() for frase in _FIM_DE_FRASE.split(texto or "") if frase.strip()]
    assertivas = [frase for frase in frases if not frase.endswith("?")]
    return " ".join(assertivas)


def e_so_pergunta(texto: str) -> bool:
    """True quando o turno não afirma nada — nada a escrever na memória."""
    return bool((texto or "").strip()) and not partes_assertivas(texto)
