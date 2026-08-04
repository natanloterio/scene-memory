#!/usr/bin/env python3
"""O JUIZ OFICIAL nos dois tetos das 133 multi-session — zero leitor.

Os bracos 28 e 29 (teto_multi_133 e teto_multi_licenca) mediram o teto de
oraculo das 133 sob o corretor V3; o sistema canonico (118/133) esta na regua
OFICIAL. '118 vs 117' atravessa reguas. As respostas do oraculo ja estao
pagas; este script passa o juiz oficial nelas — a MESMA config recuperada por
impressao digital em teto_oficial.py: system vazio, user=prompt, 256 tokens,
think=False, template por CATEGORIA com o de abstencao nas _abs.

BARRA (previsao commitada antes): a leitura 'multi-session fechada' REABRE na
regua oficial apenas se o teto oficial da licenca passar de 121. Guardas:
zero chamada de leitor (braco invalido se qualquer resposta for re-gerada);
viradas V3-vs-oficial reportadas por pergunta, nunca so o saldo.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_juiz_oficial_teto_multi.py [--dry]
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import corretor_oficial as CO  # noqa: E402
import leitor as L  # noqa: E402
import sistema as S  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402

BRACOS = {"base": "resultados_teto_multi_133.json",
          "licenca": "resultados_teto_multi_licenca.json"}
CANONICO = HERE / "resultados_estado_atual.json"


def main() -> None:
    dry = "--dry" in sys.argv
    exemplos, _, _ = carregar()
    juiz = S.cliente(256, False)
    canonico = json.loads(CANONICO.read_text(encoding="utf-8"))["perguntas"]

    saida = {}
    for nome, arquivo in BRACOS.items():
        d = json.loads((HERE / arquivo).read_text(encoding="utf-8"))
        qids = sorted(d["respostas"])
        prompts = {q: CO.prompt_oficial("multi-session",
                                        str(exemplos[q].query),
                                        str(exemplos[q].gold_answer),
                                        d["respostas"][q],
                                        abstention=q.endswith("_abs"))
                   for q in qids}
        if dry:
            hits = sum(1 for q in qids if L._cache(
                L.CACHE_NOTA, juiz, "", prompts[q]).exists())
            print(f"{nome}: {len(qids)} gradings, {hits} ja em cache")
            continue

        with ThreadPoolExecutor(12) as pool:
            notas = dict(zip(qids, pool.map(
                lambda q: CO.nota_oficial(
                    L._chamar(L.CACHE_NOTA, juiz, "", prompts[q])), qids)))

        v3 = {q: bool(d["certo"][q]) for q in qids}
        t_of = sum(notas.values())
        t_v3 = sum(v3.values())
        ganhou = sorted(q for q in qids if notas[q] and not v3[q])
        perdeu = sorted(q for q in qids if v3[q] and not notas[q])
        print(f"\n{nome}: teto V3 {t_v3}/133  ->  teto OFICIAL {t_of}/133 "
              f"({t_of - t_v3:+d})")
        print(f"  viradas V3->oficial: oficial ganha {len(ganhou)}, "
              f"perde {len(perdeu)}")
        for q in ganhou:
            print(f"    +{q}{' _abs' if q.endswith('_abs') else ''}")
        for q in perdeu:
            print(f"    -{q}{' _abs' if q.endswith('_abs') else ''}")
        saida[nome] = {"teto_v3": t_v3, "teto_oficial": t_of,
                       "certo_oficial": {q: bool(n) for q, n in notas.items()},
                       "ganhou": ganhou, "perdeu": perdeu}

    if dry:
        return

    hoje = sum(1 for q, v in canonico.items()
               if v["categoria"] == "multi-session" and v["certo"])
    lic = saida["licenca"]["teto_oficial"]
    print(f"\nMESMA REGUA, enfim: canonico {hoje}/133  vs  teto oficial "
          f"(licenca) {lic}/133   folga {lic - hoje:+d}")
    print("BARRA: reabre so se teto oficial (licenca) > 121 -> "
          + ("REABRE" if lic > 121 else "segue FECHADA"))

    (HERE / "resultados_juiz_oficial_teto_multi.json").write_text(
        json.dumps({**saida, "canonico_multi": hoje,
                    "barra": "reabre se licenca > 121",
                    "reabre": lic > 121},
                   indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nescrito em resultados_juiz_oficial_teto_multi.json")


if __name__ == "__main__":
    main()
