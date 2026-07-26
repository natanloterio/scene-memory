"""Avaliação multi-hop judge-free — as condições pareadas do prereg-mh.

Condições sobre o MESMO cache de triplas 14B (o pool mh_6k == sh_6k):
  chain_norm : resolve_chain sobre a cena NORMALIZADA (struct_norm) — o sistema
  chain_raw  : resolve_chain sobre a cena CRUA — a ablação característica
               (H-mh1b: o gargalo é write-side)
  bm25_top1  : o fato único top-1 do BM25 contém o gold? — baseline (H-mh1)

Métrica primária: acurácia POR-PERGUNTA do valor final via obj_match congelado
(e2e.py). Abstenções contam como erro mas são reportadas SEPARADAS dos erros
silenciosos. Atribuição por hop (diagnóstico, não claim): anchor-error |
path-divergence | stale-or-wrong-value | abstain.

    python3 eval/sq_chain.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scene_memory import datasets, retrieve  # noqa: E402
from scene_memory.datasets import mab  # noqa: E402
from scene_memory.eval.e2e import obj_match  # noqa: E402
from scene_memory.scene import chain as ch  # noqa: E402
from scene_memory.scene import struct_norm as sn  # noqa: E402
from scene_memory.scene import walk as wk  # noqa: E402
from scene_memory.scene.scene import Scene  # noqa: E402

TRIPLES = ROOT / "data" / "triples" / "sh_6k.qwen2.5-coder_14b.json"


def _attribution(result: ch.ChainResult, example) -> str:
    if result.value is None:
        return "abstain"
    gold_ids = example.gold_unit_ids
    got_ids = [hop.unit_id for hop in result.hops]
    if not got_ids or got_ids[0] != gold_ids[0]:
        return "anchor-error"
    if got_ids != gold_ids:
        return "path-divergence"
    return "stale-or-wrong-value"


def _eval_chain(examples, scene, resolver=None) -> dict:
    rows = {"correct": 0, "abstain": 0, "silent_wrong": 0}
    by_depth: dict[str, dict] = {}
    attribution: dict[str, int] = {}
    resolve = resolver or ch.resolve_chain
    for example in examples:
        result = resolve(scene, example.query)
        depth = by_depth.setdefault(example.category,
                                    {"correct": 0, "abstain": 0, "silent_wrong": 0})
        if result.value is None:
            rows["abstain"] += 1
            depth["abstain"] += 1
        elif obj_match(result.value, example.gold_answer):
            rows["correct"] += 1
            depth["correct"] += 1
            continue
        else:
            rows["silent_wrong"] += 1
            depth["silent_wrong"] += 1
        attribution[_attribution(result, example)] = \
            attribution.get(_attribution(result, example), 0) + 1
    rows["by_depth"] = by_depth
    rows["attribution"] = attribution
    return rows


def _eval_bm25_top1(examples) -> dict:
    retriever = retrieve.make("bm25")
    rows = {"correct": 0, "silent_wrong": 0, "abstain": 0, "by_depth": {}}
    for example in examples:
        ranked = retriever.retrieve(example.units, example.query, 1)
        depth = rows["by_depth"].setdefault(example.category,
                                            {"correct": 0, "abstain": 0,
                                             "silent_wrong": 0})
        text = ""
        if ranked:
            unit = {u.id: u for u in example.units}[ranked[0].unit_id]
            text = unit.text
        if text and obj_match(text, example.gold_answer):
            rows["correct"] += 1
            depth["correct"] += 1
        elif text:
            rows["silent_wrong"] += 1
            depth["silent_wrong"] += 1
        else:
            rows["abstain"] += 1
            depth["abstain"] += 1
    return rows


def _report(name: str, rows: dict, n: int) -> None:
    accuracy = rows["correct"] / n
    print(f"\n{name}: {rows['correct']}/{n} = {accuracy:.1%}  "
          f"(abstain {rows['abstain']}, erro silencioso {rows['silent_wrong']})")
    for depth in sorted(rows["by_depth"]):
        d = rows["by_depth"][depth]
        total = d["correct"] + d["abstain"] + d["silent_wrong"]
        print(f"    {depth}: {d['correct']}/{total}")
    if rows.get("attribution"):
        print(f"    atribuição de erro: {rows['attribution']}")


def main() -> None:
    examples = datasets.load("mab_fact_mh_6k")
    n = len(examples)
    print(f"mab_fact_mh_6k: {n} perguntas "
          f"(excluídas {mab.LAST_STATS['excluded_ids']} — "
          f"{mab.LAST_STATS['excluded_cause']})")
    raw_triples = {fid: tuple(t) for fid, t in
                   json.loads(TRIPLES.read_text()).items()}
    norm_triples, stats = sn.normalize_triples(raw_triples)
    print(f"struct_norm: {stats['subject_fixed']} sujeitos, "
          f"{stats['object_stripped']} objetos, "
          f"re-extração pendente: {stats['needs_reextraction']}")

    units = examples[0].units
    scene_raw = Scene.from_triples(units, raw_triples)
    scene_norm = Scene.from_triples(units, norm_triples)

    _report("chain_norm  (sistema)", _eval_chain(examples, scene_norm), n)
    _report("chain_raw   (ablação)", _eval_chain(examples, scene_raw), n)
    _report("walk_norm   (baseline estrutural)",
            _eval_chain(examples, scene_norm, resolver=wk.resolve_walk), n)
    _report("bm25_top1   (baseline lexical)", _eval_bm25_top1(examples), n)


if __name__ == "__main__":
    main()
