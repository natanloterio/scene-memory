"""Compara o run com citação contra a linha de base congelada, PAREADO.

Pareado por id da pergunta, dentro do mesmo cache de extração, como manda
docs/prereg-heldout.md. Média solta engana: as 150 primeiras deram 0.420 contra
uma base agregada de 0.2844, e o pareamento mostrou que a base nessas MESMAS
150 era 0.3733 — a diferença era a amostra, não o tratamento.
"""
import json
import sys
from collections import Counter
from math import comb

BASE = ("/media/loterio/workspace/workspace/research/scene-memory/"
        "results/frozen_sceneread_rows.json")


def mcnemar_exato(b: int, c: int) -> float:
    """p bicaudal do teste exato sobre os discordantes."""
    n = b + c
    if n == 0:
        return 1.0
    menor = min(b, c)
    return min(1.0, sum(comb(n, k) for k in range(menor + 1)) / 2 ** n * 2)


def main(caminho_novo: str) -> None:
    novo = json.load(open(caminho_novo, encoding="utf-8"))
    base = json.load(open(BASE, encoding="utf-8"))

    nr = {r["id"]: r["hit"] for r in novo["per_example"]}
    br = {r["id"]: r["hit"] for r in base["rows"]}
    cat = {r["id"]: r["category"] for r in base["rows"]}
    comuns = [i for i in nr if i in br]

    print(f"pareadas: {len(comuns)} de {len(nr)} do run novo "
          f"(base tem {len(br)})")
    if len(comuns) != len(nr):
        print(f"  AVISO: {len(nr) - len(comuns)} ids do run novo não estão na "
              f"base — não entram na comparação")
    print()

    b = sum(1 for i in comuns if br[i] and not nr[i])
    c = sum(1 for i in comuns if not br[i] and nr[i])
    ab, an = sum(br[i] for i in comuns), sum(nr[i] for i in comuns)
    p = mcnemar_exato(b, c)

    print(f"  base   (SYSTEM)       : {ab}/{len(comuns)} = {ab/len(comuns):.4f}")
    print(f"  citado (SYSTEM_CITED) : {an}/{len(comuns)} = {an/len(comuns):.4f}")
    print(f"  delta                 : {(an-ab)/len(comuns):+.4f}  "
          f"({an-ab:+d} perguntas)")
    print()
    print(f"  discordantes: {b} ACERTO->ERRO | {c} ERRO->ACERTO")
    print(f"  McNemar exato, p bicaudal = {p:.4f}  -> "
          f"{'SIGNIFICATIVO a 0.05' if p < 0.05 else 'nao significativo a 0.05'}")
    print()
    print("  por categoria (base -> citado, delta):")
    for k in sorted(set(cat[i] for i in comuns)):
        ids = [i for i in comuns if cat[i] == k]
        cb, cn = sum(br[i] for i in ids), sum(nr[i] for i in ids)
        marca = "" if cn >= cb else "   <<< REGRIDE"
        print(f"    {k:28} {cb:3} -> {cn:3}  ({cn-cb:+d}, n={len(ids)}){marca}")
    print()
    print(f"  palavras/cena: base {base['avg_words']:.1f} | "
          f"citado {novo['avg_words']:.1f}")
    faltando = Counter(cat[i] for i in br if i not in nr)
    if faltando:
        print(f"  categorias NAO cobertas por este run: {dict(faltando)}")


if __name__ == "__main__":
    main(sys.argv[1])
