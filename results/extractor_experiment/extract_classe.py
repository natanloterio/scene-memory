#!/usr/bin/env python3
"""A uniao v1+v5 com ALVO DE EVENTO CONTAVEL — o fato nasce com uma classe.

Tres intervencoes do lado da LEITURA falharam seguidas na contagem: escopo limpo
deu 0, ranquear pela frase de origem deu -6, varrer em duas passadas deu -5. O
unico que pagou foi enumerar, +3. Sobra o lado da ESCRITA, e ele tem um caso
que abre o balde: 13 das 27 subcontagens tinham TUDO na memoria sem serem
contadas, e uma delas e' a consulta medica de 15 de marco extraida assim:

    user noticed: numbness in my left hand [time: March 15th]

O fato veio da sessao certa, com a data certa, e nao e' contavel como consulta.
Nenhum rearranjo de leitura torna aquilo contavel. Uma CLASSE, sim.

O QUE MUDA: cada fato ganha `class`, um substantivo curto que nomeia o TIPO de
coisa contavel que ele instancia — "doctor appointment", "museum visit",
"purchase", "workout" — ou null quando o fato nao e' instancia de nada
(preferencia, traco permanente, definicao).

`class` NAO PASSA PELO PORTAO DO ATERRAMENTO, pela mesma razao que `when` em
extract_datado: aquele portao exige o valor LITERAL na citacao, o que esta certo
para o que foi copiado e apaga em silencio o que foi derivado. O portao proprio
da classe: nao vazia, ate quatro palavras, normalizada em minusculas.

CUSTO DECLARADO: `[class: ...]` gasta ~3 palavras por linha do orcamento de
2000, entao cabem menos linhas. Se a classe ganhar apesar disso, o numero e' um
piso.

A data NAO entra aqui. Em multi-sessao datar foi negativo (-3 e -9), e juntar as
duas mudancas mediria as duas de uma vez.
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
    "- Add ONE MORE key to every fact: \"class\", a short noun phrase naming "
    "the kind of countable thing the fact is an instance of. Two facts that a "
    "person would count together must get the SAME class string.\n"
    "- Use the everyday category, not the wording of the sentence. A follow-up "
    "with a specialist, a check-up and noticing a symptom at a clinic are all "
    "\"doctor appointment\". A gallery, a museum and an exhibition visit are "
    "all \"museum visit\".\n"
    "- Four words at most, lower case, singular.\n"
    "- Use null when the fact is not an instance of anything countable: a "
    "standing preference, a permanent trait, a definition, an opinion."
)

SYSTEM = "\n\n=== E TAMBEM ===\n\n".join(p.SYSTEM + INSTRUCAO for p in _PARTES)

_PALAVRAS = re.compile(r"^[a-z0-9][a-z0-9 '\-]{0,60}$")


def caminho_classe(cache_dir: Path, qid: str, unit, cliente,
                   unit_chars: int = 24000) -> Path:
    fp = request_fingerprint(cliente, SYSTEM, build_user(unit.text[:unit_chars]))
    return Path(cache_dir) / f"{qid}.{unit.id}.{fp}.json"


def _classe_valida(bruto) -> str | None:
    """A classe derivada, ou None. Portao proprio: curta, limpa, minuscula."""
    if bruto is None:
        return None
    valor = " ".join(str(bruto).strip().lower().split())
    if not valor or valor in {"null", "none", "n/a"}:
        return None
    if len(valor.split()) > 4 or not _PALAVRAS.match(valor):
        return None
    return valor


def extract_unit(texto: str, client) -> tuple[list[Extracted], list, bool, int]:
    """(fatos, rejeitados, cortado, quantos ganharam classe)."""
    fatos: list[Extracted] = []
    rejeitados: list[tuple[dict, str]] = []
    cortado = False
    classificados = 0
    vistos: set[tuple] = set()

    for parte in _PARTES:
        reply = client.complete(parte.SYSTEM + INSTRUCAO, parte.build_user(texto))
        itens, truncado = parte._parse(reply)
        cortado = cortado or truncado
        for item in itens:
            quote = str(item.get("quote", ""))
            obj = str(item.get("object", ""))
            if not quote or not obj:
                rejeitados.append((item, "missing quote or object"))
                continue
            at = texto.find(quote)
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
            classe = _classe_valida(item.get("class"))
            if classe:
                quals.append(("class", classe))
            fato = Extracted(
                speaker=str(item.get("speaker", "")),
                subject=str(item.get("subject", "")),
                relation=str(item.get("relation", "")), object=obj, quote=quote,
                start=at, end=at + len(quote), qualifiers=tuple(quals))
            chave = (fato.subject.strip().lower(), fato.relation.strip().lower(),
                     fato.object.strip().lower())
            if chave in vistos:
                continue
            vistos.add(chave)
            if classe:
                classificados += 1
            fatos.append(fato)
    return fatos, rejeitados, cortado, classificados
