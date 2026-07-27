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


def _frases(texto: str) -> list[str]:
    return [frase.strip() for frase in _FIM_DE_FRASE.split(texto or "") if frase.strip()]


def partes_assertivas(texto: str) -> str:
    """O texto sem as frases interrogativas. String vazia se não sobrar nada."""
    return " ".join(frase for frase in _frases(texto) if not frase.endswith("?"))


def partes_interrogativas(texto: str) -> str:
    """Só as frases interrogativas — é com elas que se consulta a memória.

    Perguntar com o turno inteiro faria o seletor ler também o que o turno
    afirma, e a afirmação costuma casar com o slot errado.
    """
    return " ".join(frase for frase in _frases(texto) if frase.endswith("?"))


def e_so_pergunta(texto: str) -> bool:
    """True quando o turno não afirma nada — nada a escrever na memória."""
    return bool((texto or "").strip()) and not partes_assertivas(texto)


def pergunta_alguma_coisa(texto: str) -> bool:
    """True quando há o que consultar. Turno puramente assertivo não consulta:
    responder uma afirmação com uma busca na memória produz diálogo absurdo —
    'meu nome é natan' foi respondido com 'O fato não foi informado.'"""
    return bool(partes_interrogativas(texto))


# Uma frase só, terminando em '?', mas comprida ou com vírgula: o corte por
# pontuação a lê como pergunta pura e perde o que ela afirma. Medido ao vivo:
# "me mudei para porto, onde eu moro?" — a mudança para o Porto sumiu. Casos
# assim vão para o árbitro (arbitro.py); disparo à toa só custa uma chamada,
# nunca uma classificação errada.
_PALAVRAS_PARA_ARBITRAR = 6


def parece_misturar_afirmacao(texto: str) -> bool:
    """True quando o corte por pontuação pode estar perdendo uma afirmação."""
    frases = _frases(texto)
    if len(frases) != 1 or not frases[0].endswith("?"):
        return False
    return "," in frases[0] or len(frases[0].split()) >= _PALAVRAS_PARA_ARBITRAR
