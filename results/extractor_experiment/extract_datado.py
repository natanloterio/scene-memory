#!/usr/bin/env python3
"""A uniao v1+v5 com a data da conversa no pedido — o extrator DATA o fato.

A passada de resolucao (205322e) mediu o teto desta familia de conserto: 11,5%
das linhas tem qualifier de tempo, e resolver o valor delas rendeu +2 em
multi-sessao. O que ela nao pode fazer e' aumentar QUANTOS fatos carregam tempo.
Isso so' o extrator faz, e so' se ele souber a data.

MUDA DUAS COISAS DE UMA VEZ, E ISSO E' DELIBERADO AGORA. Com a data no prompt o
modelo pode extrair fatos diferentes, nao so' datar os mesmos. Por isso o braco
anterior existiu primeiro: ele isolou o efeito da data pura, e agora ha' um
prior medido contra o qual julgar a diferenca.

O QUALIFIER `when` NAO PASSA PELO PORTAO DO ATERRAMENTO, E TEM O SEU PROPRIO.
`extract_qwen.py:159` so' aceita qualifier cujo valor apareca LITERAL na
citacao — regra certa para o que foi COPIADO do texto. Uma data resolvida nao
foi copiada: ela e' derivada de (texto + metadado). Forcar a passar por aquele
portao a apagaria calada, que e' exatamente o defeito que este arquivo existe
para nao repetir. O portao dela e outro: formato AAAA / AAAA-MM / AAAA-MM-DD, e
janela plausivel em torno da conversa.

A CHAVE DE CACHE inclui a data, porque a data muda a saida. `texto_datado` e'
a UNICA definicao do texto enviado, e tanto o runner quanto o leitor pedem o
caminho por `caminho_datado` — nao ha' um segundo lugar montando a string.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import extract_qwen as _v1  # noqa: E402
import extract_v5 as _v5  # noqa: E402

from scene_memory.reader.clients import request_fingerprint  # noqa: E402

Extracted = _v1.Extracted
render = _v1.render
build_user = _v1.build_user

_PARTES = (_v1, _v5)

INSTRUCAO = (
    "\n"
    "The first line of the input gives the date the conversation happened.\n"
    "\n"
    "- Add ONE MORE key to every fact: \"when\", the date the fact's event "
    "happened, as YYYY-MM-DD, or YYYY-MM when only the month is determined, or "
    "YYYY when only the year is.\n"
    "- Resolve relative wording against the conversation date: 'yesterday' is "
    "the day before it, 'last month' is the month before it, 'three weeks ago' "
    "is twenty-one days before it.\n"
    "- A fact stated in the present about the moment of speaking ('I am "
    "training for a marathon', 'I bought this today') happens ON the "
    "conversation date.\n"
    "- Use null for \"when\" only when the fact has no time at all: a "
    "standing preference, a permanent trait, a definition. 'recently' and "
    "'lately' still place the event shortly BEFORE the conversation date — "
    "give that month.\n"
    "- \"when\" is the one field you may compute. Every other field, including "
    "the qualifiers, must still be copied verbatim from the conversation."
)

# Concatenacao para a chave, mesma razao de extract_uniao: sao DOIS pedidos, e a
# impressao digital precisa mudar quando qualquer um dos dois mudar.
SYSTEM = "\n\n=== E TAMBEM ===\n\n".join(p.SYSTEM + INSTRUCAO for p in _PARTES)

FORMATO = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")
ANO = re.compile(r"^(\d{4})")


def texto_datado(texto: str, data: str) -> str:
    """O texto exatamente como vai ao modelo. UMA definicao so'."""
    return f"Conversation date: {data}\n\n{texto}"


def caminho_datado(cache_dir: Path, qid: str, unit, cliente, data: str,
                   unit_chars: int = 24000) -> Path:
    fp = request_fingerprint(
        cliente, SYSTEM, build_user(texto_datado(unit.text[:unit_chars], data)))
    return Path(cache_dir) / f"{qid}.{unit.id}.{fp}.json"


def _when_valido(bruto, ano_da_conversa: int) -> str | None:
    """A data derivada, ou None. Portao proprio: formato e janela."""
    if bruto is None:
        return None
    valor = str(bruto).strip()
    if not FORMATO.match(valor):
        return None
    ano = int(ANO.match(valor).group(1))
    # janela larga de proposito: uma conversa fala de 1902 sem estar errada. O
    # que ela nao faz e' falar de 2400. So' o absurdo e' barrado.
    if not (1800 <= ano <= ano_da_conversa + 2):
        return None
    return valor


def extract_unit(texto_original: str, data: str, client
                 ) -> tuple[list[Extracted], list[tuple[dict, str]], bool, int]:
    """(fatos, rejeitados, cortado, quantos ganharam `when`).

    A citacao e' procurada no texto ORIGINAL, sem a linha da data: um `quote`
    que so' exista no cabecalho nao esta na conversa e nao vale como evidencia.
    """
    enviado = texto_datado(texto_original, data)
    ano_conversa = int(ANO.match(data).group(1)) if ANO.match(data) else 2100
    fatos: list[Extracted] = []
    rejeitados: list[tuple[dict, str]] = []
    cortado = False
    datados = 0
    vistos: set[tuple] = set()

    for parte in _PARTES:
        reply = client.complete(parte.SYSTEM + INSTRUCAO, parte.build_user(enviado))
        itens, truncado = parte._parse(reply)
        cortado = cortado or truncado
        for item in itens:
            quote = str(item.get("quote", ""))
            obj = str(item.get("object", ""))
            if not quote or not obj:
                rejeitados.append((item, "missing quote or object"))
                continue
            at = texto_original.find(quote)
            if at < 0:
                rejeitados.append((item, "quote not found verbatim in the source"))
                continue
            if obj.lower() not in quote.lower():
                rejeitados.append((item, "object not contained in its own quote"))
                continue
            quals = []
            for q in item.get("qualifiers") or []:
                if not isinstance(q, dict):
                    continue
                kind = str(q.get("kind", "")).strip()
                valor = str(q.get("value", "")).strip()
                if kind and valor and valor.lower() in quote.lower():
                    quals.append((kind, valor))
            when = _when_valido(item.get("when"), ano_conversa)
            if when:
                quals.append(("when", when))
            fato = Extracted(
                speaker=str(item.get("speaker", "")), subject=str(item.get("subject", "")),
                relation=str(item.get("relation", "")), object=obj, quote=quote,
                start=at, end=at + len(quote), qualifiers=tuple(quals))
            chave = (fato.subject.strip().lower(), fato.relation.strip().lower(),
                     fato.object.strip().lower())
            if chave in vistos:
                continue
            vistos.add(chave)
            if when:
                datados += 1
            fatos.append(fato)
    return fatos, rejeitados, cortado, datados
