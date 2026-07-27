"""Árbitro: separa, num turno ambíguo, o que AFIRMA do que PERGUNTA.

O corte por pontuação de `enunciado.py` resolve o caso comum e não custa nada,
mas quebra quando afirmação e pergunta dividem a mesma frase:

    "me mudei para porto, onde eu moro?"

Não há ponto final, então o turno inteiro termina em '?' e a mudança para o
Porto se perde. Nenhuma regra de pontuação conserta isso, e uma lista de
palavras interrogativas seria a tabela de keywords que a pesquisa deste repo já
provou ser overfit. Então quem arbitra é o próprio modelo — uma chamada curta,
só nos turnos que `parece_misturar_afirmacao` marca como duvidosos.

Isto é decisão de CONSUMIDOR, não do pipeline medido: o demo pode gastar uma
chamada de LLM à vontade; o write-side da pesquisa continua determinístico.

Em qualquer falha — modelo fora do ar, resposta ilegível — devolve "é só
pergunta". É o lado seguro do erro: perde-se uma afirmação, mas não se escreve
fato inventado na memória, que foi o defeito que originou tudo isto.
"""
from typing import NamedTuple
from urllib.error import URLError

from enunciado import partes_assertivas, partes_interrogativas

_SISTEMA = (
    "Divida o texto do usuário em duas partes: o que ele AFIRMA (informação "
    "sobre ele mesmo ou sobre o mundo) e o que ele PERGUNTA. Copie as palavras "
    "do original, não reescreva. Se não houver afirmação, deixe AFIRMA vazio; "
    "se não houver pergunta, deixe PERGUNTA vazio. Responda exatamente em duas "
    "linhas:\nAFIRMA: <...>\nPERGUNTA: <...>")


class Divisao(NamedTuple):
    afirma: str
    pergunta: str


def _linha(resposta: str, rotulo: str) -> str:
    for linha in resposta.splitlines():
        if linha.strip().upper().startswith(rotulo):
            return linha.split(":", 1)[1].strip()
    return ""


def divide(cliente, texto: str) -> Divisao:
    """Parte assertiva e parte interrogativa do turno, arbitradas pelo modelo."""
    try:
        resposta = cliente.complete(_SISTEMA, texto) or ""
    except (URLError, OSError):
        return Divisao(afirma="", pergunta=texto)

    afirma, pergunta = _linha(resposta, "AFIRMA"), _linha(resposta, "PERGUNTA")
    if not afirma and not pergunta:
        return Divisao(afirma="", pergunta=texto)
    # o árbitro deve COPIAR do original; se inventou texto, não é de confiança
    if afirma and afirma.lower() not in texto.lower():
        return Divisao(afirma="", pergunta=texto)
    return Divisao(afirma=afirma, pergunta=pergunta or texto)


def separa(cliente, texto: str, arbitra: bool) -> Divisao:
    """Corte por pontuação; só chama o árbitro quando ele foi marcado."""
    if not arbitra:
        return Divisao(afirma=partes_assertivas(texto),
                       pergunta=partes_interrogativas(texto))
    return divide(cliente, texto)
