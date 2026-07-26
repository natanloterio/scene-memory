"""PASSO ZERO do multi-hop — gate de decisão pré-registrado no duplo diamante.

Re-mede as premissas da travessia sobre as triplas REAIS do extrator
(qwen2.5-coder:14b), não sobre o parse de template. O cache sh_6k serve
porque mh_6k e sh_6k compartilham o MESMO contexto (verificado por igualdade
de string; ver também docs da pesquisa).

Métricas e gate:
  1. relação absorvida no sujeito (canon_relation vazia) — esperado ~11%
  2. taxa de âncora: o sujeito da tripla do hop 1 gold aparece na pergunta?
  3. taxa de ponte nos 142 hops gold: canon exato e exato+containment
GATE: ponte (exato+containment) < 85% por hop => inserir normalização de
alias antes de prosseguir com chain.py.

    python3 eval/mh_premises.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scene_memory.datasets import mh_templates as mt  # noqa: E402
from scene_memory.scene import canon  # noqa: E402

MH_RAW = ROOT / "data" / "mab_raw" / "conflict_mh_6k.json"
SH_RAW = ROOT / "data" / "mab_raw" / "conflict_sh_6k.json"
TRIPLES = ROOT / "data" / "triples" / "sh_6k.qwen2.5-coder_14b.json"

GATE_BRIDGE = 0.85


def _tokens(text: str) -> set[str]:
    return set(canon._TOK.findall(text.lower()))


def _containment(a: str, b: str) -> bool:
    ta, tb = _tokens(a), _tokens(b)
    return bool(ta and tb) and (ta <= tb or tb <= ta)


def main() -> int:
    raw = json.loads(MH_RAW.read_text())
    sh = json.loads(SH_RAW.read_text())
    if raw["context"] != sh["context"]:
        print("FATAL: contextos mh_6k e sh_6k divergem — cache de triplas não serve")
        return 2
    triples = json.loads(TRIPLES.read_text())
    facts = mt.parse_context(raw["context"])
    print(f"fatos: {len(facts)}  |  triplas 14B: {len(triples)}")

    # -- 1. relação absorvida no sujeito ------------------------------------
    absorbed = [fid for fid, (s, r, o) in triples.items()
                if not canon.canon_relation(r)]
    print(f"\n[1] relação canônica vazia (absorvida no sujeito): "
          f"{len(absorbed)}/{len(triples)} = {len(absorbed)/len(triples):.1%}")
    for fid in absorbed[:3]:
        print(f"      ex.: {fid} -> {triples[fid]}")

    # -- cadeias gold (derivadas das linhas cruas, nunca das triplas) -------
    chains, excluded = [], []
    for qi, (question, answers) in enumerate(zip(raw["questions"], raw["answers"])):
        chain = mt.derive_gold_chain(facts, question, answers[0] if answers else "")
        if chain is None:
            excluded.append(qi)
        else:
            chains.append((qi, question, chain))
    print(f"\ncadeias gold: {len(chains)}/100 (excluídas por id: {excluded})")

    # -- 2. taxa de âncora sobre as triplas reais ---------------------------
    anchor_exact = anchor_contain = 0
    anchor_miss: list[tuple[int, str]] = []
    for qi, question, chain in chains:
        fid = f"f{chain[0].idx}"
        subject = triples.get(fid, ["", "", ""])[0]
        if subject and canon.canon_subject(subject) in question.lower():
            anchor_exact += 1
        elif subject and _tokens(canon.canon_subject(subject)) & _tokens(question):
            anchor_contain += 1
        else:
            anchor_miss.append((qi, subject))
    n = len(chains)
    print(f"\n[2] âncora do hop 1 na pergunta (triplas 14B): "
          f"exato {anchor_exact}/{n} = {anchor_exact/n:.1%}  "
          f"(+overlap {anchor_contain} => {(anchor_exact+anchor_contain)/n:.1%})")
    for qi, subject in anchor_miss[:5]:
        print(f"      miss q{qi}: sujeito 14B = {subject!r}")

    # -- 3. taxa de ponte nos hops gold -------------------------------------
    hops = exact = contained = 0
    miss: list[tuple[int, str, str]] = []
    for qi, _question, chain in chains:
        for prev, nxt in zip(chain, chain[1:]):
            hops += 1
            obj_prev = triples.get(f"f{prev.idx}", ["", "", ""])[2]
            subj_next = triples.get(f"f{nxt.idx}", ["", "", ""])[0]
            if not obj_prev or not subj_next:
                miss.append((qi, obj_prev, subj_next))
            elif canon.canon_subject(obj_prev) == canon.canon_subject(subj_next):
                exact += 1
            elif _containment(canon.canon_subject(obj_prev), canon.canon_subject(subj_next)):
                contained += 1
            else:
                miss.append((qi, obj_prev, subj_next))
    rate_exact = exact / hops
    rate_total = (exact + contained) / hops
    print(f"\n[3] ponte objeto->sujeito nos {hops} hops gold (triplas 14B):")
    print(f"      canon exato:        {exact}/{hops} = {rate_exact:.1%}")
    print(f"      exato+containment:  {exact+contained}/{hops} = {rate_total:.1%}")
    for qi, obj_prev, subj_next in miss[:8]:
        print(f"      miss q{qi}: obj={obj_prev!r} vs subj={subj_next!r}")

    # -- gate ---------------------------------------------------------------
    verdict = "PASSA" if rate_total >= GATE_BRIDGE else "FALHA"
    print(f"\nGATE (ponte >= {GATE_BRIDGE:.0%}): {verdict} ({rate_total:.1%})")
    if verdict == "FALHA":
        print("  => inserir normalização de alias (struct_norm) ANTES de chain.py")
    return 0 if verdict == "PASSA" else 1


if __name__ == "__main__":
    sys.exit(main())
