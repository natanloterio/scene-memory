#!/usr/bin/env python3
"""O FOCO POR DATA da rota temporal — ancora computavel + janela com cap.

Perguntas com ancora de data computavel por codigo ("N days/weeks/months ago",
dia de calendario nomeado) leem a memoria restrita as sessoes de +-10 dias da
data-alvo — desde que a janela encolha de verdade: cap de 90% das sessoes,
escolhido pelo instrumento SINTETICO de sonda_dev_janela.py (nunca pelo
held-out; resultados_dev_janela.json). Janela vazia ou acima do cap ->
memoria normal.

Integrado em 2026-08-04; a logica mora aqui num lugar so' porque montar a
string em dois lugares e' como se le o cache errado em silencio.
"""
from __future__ import annotations

import datetime
import re

NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
       "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
AGO = re.compile(r"\b(\d+|" + "|".join(NUM) + r") (day|week|month)s? ago\b",
                 re.I)
CAL = re.compile(r"\bon (valentine's? day|christmas( day)?|"
                 r"new year's?( day| eve)?|thanksgiving|halloween)\b", re.I)
RAIO_DIAS = 10
CAP_FRACAO = 0.9      # de resultados_dev_janela.json — instrumento sintetico


def _data(bruta) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(
            str(bruta).split(" (")[0].strip().replace("/", "-"))
    except ValueError:
        return None


def alvo(pergunta: str, question_date) -> datetime.date | None:
    hoje = _data(question_date)
    if hoje is None:
        return None
    m = AGO.search(pergunta)
    if m:
        n = int(m.group(1)) if m.group(1).isdigit() else NUM[m.group(1).lower()]
        dias = n * {"day": 1, "week": 7, "month": 30}[m.group(2).lower()]
        return hoje - datetime.timedelta(days=dias)
    m = CAL.search(pergunta)
    if m:
        t = m.group(1).lower()
        md = ((2, 14) if "valentine" in t else (12, 25) if "christmas" in t
              else (1, 1) if "new year" in t else (11, 26) if "thanksgiving" in t
              else (10, 31))
        cand = datetime.date(hoje.year, *md)
        return cand if cand <= hoje else datetime.date(hoje.year - 1, *md)
    return None


def memoria_focada(exemplo, cru_item) -> str | None:
    """a memoria da janela, ou None quando o foco nao se aplica (sem ancora,
    janela vazia, ou janela acima do cap)."""
    a = alvo(str(exemplo.query), cru_item.get("question_date", ""))
    if a is None:
        return None
    datas = cru_item.get("haystack_dates") or []
    if len(datas) != len(exemplo.units):
        return None
    idx = [i for i, u in enumerate(exemplo.units)
           if (d := _data(datas[u.ts])) is not None
           and abs((d - a).days) <= RAIO_DIAS]
    if not idx or len(idx) > CAP_FRACAO * len(exemplo.units):
        return None
    hoje = str(cru_item.get("question_date", "")).split(" (")[0]
    blocos = [f"Today: {hoje}"]
    for i in idx:
        u = exemplo.units[i]
        blocos.append(f"[{str(datas[u.ts]).split(' (')[0]}]\n{u.text}")
    return "\n\n".join(blocos)
