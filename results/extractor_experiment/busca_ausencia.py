#!/usr/bin/env python3
"""Verificar ausencia com BUSCA, nao com o modelo.

A hipotese: dos 48 falsos positivos do conferente v2, em 33 a coisa que ele diz
faltar esta escrita na memoria palavra por palavra. Se o modo de falha e' de
ACHAR e nao de raciocinar, uma busca literal deveria separar recusa boa de
recusa ruim melhor que o leitor.

Este modulo so' extrai entidade da pergunta e testa presenca no acervo. Zero
chamadas a modelo. A medicao esta em medir_busca_ausencia.py.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

import nltk

# ---------------------------------------------------------------- normalizacao

_APOSTROFOS = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"'})


def normaliza(texto: str) -> str:
    """minusculas, apostrofos unificados, pontuacao virando espaco."""
    t = unicodedata.normalize("NFKC", texto).translate(_APOSTROFOS).lower()
    t = re.sub(r"'s\b", "", t)          # possessivo: uncle's -> uncle
    t = re.sub(r"[^a-z0-9]+", " ", t)   # tudo o mais e' separador
    return f" {t.strip()} "


def singulariza(palavra: str) -> str:
    # o piso e' 2 letras no resultado: sem isso "EPs" nao vira "EP" e a pergunta
    # sobre EPs comprados dispara uma recusa falsa.
    for suf, corte in (("ies", 3), ("ses", 2), ("xes", 2), ("s", 1)):
        if palavra.endswith(suf) and len(palavra) - corte >= 2:
            return palavra[:-corte] + ("y" if suf == "ies" else "")
    return palavra


# ---------------------------------------------------------------- vocabularios

QUESTIONADORAS = {
    "what", "which", "when", "where", "who", "whom", "whose", "why", "how",
    "did", "do", "does", "is", "are", "was", "were", "have", "has", "had",
    "can", "could", "will", "would", "should", "am", "the", "a", "an", "my",
    "i", "in", "on", "at", "for", "to", "of", "and", "or", "if", "there",
}

MESES = {
    "january", "february", "march", "april", "may", "june", "july", "august",
    "september", "october", "november", "december", "jan", "feb", "mar", "apr",
    "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec",
}
DIAS = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
        "sunday", "today", "yesterday", "tomorrow"}

# palavras que nunca sao entidade util, mesmo capitalizadas ou apos determinante
GENERICAS = {
    "i", "me", "my", "mine", "we", "us", "our", "you", "your", "it", "its",
    "thing", "things", "stuff", "one", "ones", "time", "times", "day", "days",
    "week", "weeks", "month", "months", "year", "years", "hour", "hours",
    "minute", "minutes", "total", "number", "amount", "cost", "price", "name",
    "kind", "type", "sort", "way", "ways", "lot", "lots", "much", "many",
    "first", "last", "next", "same", "other", "others", "second", "third",
    "morning", "afternoon", "evening", "night", "weekend", "weekday",
    "date", "dates", "age", "long", "old", "far", "recent", "recently",
    "current", "currently", "past", "future", "present", "ago", "since",
    "before", "after", "during", "between", "about", "back", "left", "right",
    "information", "detail", "details", "question", "answer",
}

DETERMINANTES = {"the", "my", "a", "an", "our", "his", "her", "their", "this",
                 "that", "these", "those", "some", "any"}

# tags nltk que compoem um sintagma nominal
TAGS_NOME = {"NN", "NNS", "NNP", "NNPS"}
TAGS_MOD = {"JJ", "JJR", "JJS", "CD"}

CONTRACOES = re.compile(r"'(m|ve|ll|re|d|s|t)$", re.I)


# ---------------------------------------------------------------- extracao

@dataclass(frozen=True)
class Entidade:
    texto: str
    tipo: str        # "aspas" | "proprio" | "sintagma"
    n_tokens: int


def _apara(tok: str) -> str:
    """tira aspas coladas e contracao: \"This'\" -> \"This\", \"I've\" -> \"I\"."""
    return CONTRACOES.sub("", tok.strip("'-"))


def _limpa(frase: str) -> list[str]:
    return [_apara(p) for p in re.findall(r"[A-Za-z0-9'\-]+", frase)
            if _apara(p)]


def entre_aspas(query: str) -> list[str]:
    """aspas de verdade: a de abrir vem depois de espaco/inicio, a de fechar
    antes de espaco/pontuacao/fim. Sem isso o apostrofo de "I'm ... children's"
    vira uma citacao de trinta palavras."""
    q = query.translate(_APOSTROFOS)
    achados = (re.findall(r"(?:^|(?<=[\s(]))'([^']{2,60})'(?=$|[\s,.;:?!)])", q)
               + re.findall(r'"([^"]{2,60})"', q))
    return [a.strip() for a in achados if a.strip()]


def proprios(query: str) -> list[str]:
    """sequencias capitalizadas, fora do inicio de frase e fora do vocabulario."""
    q = query.translate(_APOSTROFOS)
    # qualquer pontuacao corta a sequencia: "Emma, Rachel and Alex" sao tres
    palavras = re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-]*|[^\sA-Za-z0-9]", q)
    saida, corrente, inicio = [], [], True
    for p in palavras:
        if not p[0].isalnum():
            if corrente:
                saida.append(" ".join(corrente))
            corrente = []
            inicio = p in ".?!"
            continue
        p = _apara(p)
        if not p:
            continue
        e_maiuscula = (p[:1].isupper() or any(c.isupper() for c in p[1:])
                       or (p[:1].isdigit() and bool(corrente)))
        baixo = p.lower()
        descartavel = (
            baixo in QUESTIONADORAS or baixo in GENERICAS
            or baixo in MESES or baixo in DIAS
            or (inicio and baixo in QUESTIONADORAS)
        )
        if e_maiuscula and not descartavel and not (inicio and len(p) < 3):
            corrente.append(p)
        else:
            if corrente:
                saida.append(" ".join(corrente))
            corrente = []
        inicio = False
    if corrente:
        saida.append(" ".join(corrente))
    return saida


def sintagmas(query: str, so_apos_determinante: bool = False) -> list[str]:
    """sintagmas nominais (modificador* + nucleo+), via POS do nltk.

    `so_apos_determinante` reproduz o desenho sugerido no enunciado (o/meu/um);
    solto, pega tambem sintagma nu como 'vintage films'.
    """
    pedacos = re.split(r"[^\sA-Za-z0-9'\-]+", query)
    tags = []
    for pedaco in pedacos:
        toks = _limpa(pedaco)
        if toks:
            tags.extend(nltk.pos_tag(toks) + [("|", "|")])
    saida, corrente, armado = [], [], not so_apos_determinante
    for palavra, tag in tags:
        baixo = palavra.lower()
        if baixo in DETERMINANTES:
            if corrente:
                saida.append(" ".join(corrente))
            corrente, armado = [], True
            continue
        if armado and (tag in TAGS_NOME or tag in TAGS_MOD):
            corrente.append(palavra)
            continue
        if corrente:
            saida.append(" ".join(corrente))
        corrente = []
        armado = not so_apos_determinante
    if corrente:
        saida.append(" ".join(corrente))
    # descarta sintagma que e' so' palavra generica, e apara generica da borda
    limpos = []
    for s in saida:
        partes = s.split()
        while partes and partes[0].lower() in GENERICAS | QUESTIONADORAS:
            partes = partes[1:]
        while partes and partes[-1].lower() in GENERICAS | QUESTIONADORAS:
            partes = partes[:-1]
        if partes:
            limpos.append(" ".join(partes))
    return limpos


def extrai(query: str, usar_sintagma: bool = True,
           so_apos_determinante: bool = False) -> list[Entidade]:
    vistos, saida = set(), []

    def junta(itens, tipo):
        for it in itens:
            chave = normaliza(it).strip()
            if not chave or chave in vistos:
                continue
            vistos.add(chave)
            saida.append(Entidade(it, tipo, len(chave.split())))

    junta(entre_aspas(query), "aspas")
    junta(proprios(query), "proprio")
    if usar_sintagma:
        junta(sintagmas(query, so_apos_determinante), "sintagma")
    return saida


# ---------------------------------------------------------------- presenca

def presente(entidade: str, acervo_norm: str, modo: str = "frouxo") -> bool:
    """modo 'estrito' = sintagma inteiro literal; 'frouxo' = tolera plural."""
    alvo = normaliza(entidade).strip()
    if not alvo:
        return True
    if f" {alvo} " in acervo_norm:
        return True
    if modo == "estrito":
        return False
    toks = alvo.split()
    sing = " ".join(singulariza(t) for t in toks)
    if sing != alvo and f" {sing} " in acervo_norm:
        return True
    # plural do nucleo
    plural = " ".join(toks[:-1] + [toks[-1] + "s"])
    if f" {plural} " in acervo_norm:
        return True
    return False


def presente_por_token(entidade: str, acervo_norm: str) -> bool:
    """cada token da entidade aparece em ALGUM lugar do acervo (bem frouxo)."""
    for t in normaliza(entidade).split():
        if t in GENERICAS or t in QUESTIONADORAS:
            continue
        if f" {t} " not in acervo_norm and f" {singulariza(t)} " not in acervo_norm:
            return False
    return True


# ---------------------------------------------------------------- acervo

_TURNO_USUARIO = re.compile(r"(?ms)^user:(.*?)(?=^assistant:|^user:|\Z)")


def acervo_texto(unidades, so_usuario: bool = False) -> str:
    """acervo normalizado. `so_usuario` fica com os turnos do usuario.

    Importa: ~85% das palavras sao do ASSISTENTE, que fala de tudo. 'Korea'
    aparece 25 vezes num acervo em que o usuario nunca foi a Korea.
    """
    if not so_usuario:
        return normaliza("\n".join(u.text for u in unidades))
    partes = []
    for u in unidades:
        achou = _TURNO_USUARIO.findall(u.text)
        partes.extend(achou if achou else ([u.text] if u.speaker == "user" else []))
    return normaliza("\n".join(partes))


# ------------------------------------------------------- casamento por token

def _posicoes(token: str, acervo: str, tolerante: bool) -> list[int]:
    """indices de palavra em que o token ocorre; tolerante = casa por prefixo."""
    sufixo = r"[a-z0-9]*" if (tolerante and len(token) >= 4) else ""
    padrao = re.compile(rf" {re.escape(token)}{sufixo} ")
    # indice de palavra = quantos espacos antes
    return [acervo.count(" ", 0, m.start()) for m in padrao.finditer(acervo)]


def presente_janela(entidade: str, acervo: str, janela: int = 8,
                    tolerante: bool = True) -> bool:
    """todos os tokens da entidade ocorrem dentro de uma janela de `janela`
    palavras. Janela grande = 'aparecem em algum lugar'; janela 0 = literal."""
    toks = [t for t in normaliza(entidade).split()
            if t not in GENERICAS and t not in QUESTIONADORAS]
    if not toks:
        return True
    listas = []
    for t in toks:
        pos = _posicoes(t, acervo, tolerante)
        if not pos:
            pos = _posicoes(singulariza(t), acervo, tolerante)
        if not pos:
            return False
        listas.append(pos)
    if len(listas) == 1:
        return True
    # existe janela que cobre um indice de cada lista?
    for ancora in listas[0]:
        if all(any(abs(p - ancora) <= janela for p in lst) for lst in listas[1:]):
            return True
    return False
