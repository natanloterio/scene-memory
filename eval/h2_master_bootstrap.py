"""H2 re-testado contra o master (EXPLORATÓRIO — o pré-registro já foi gasto).

Mesmo bootstrap pareado do eval/mab_bootstrap.py, mas com as duas
configurações do master: padrão (S2+S3 embutidos no código) e +merge (S1).
Triplas cacheadas, zero chamadas de LLM.
"""
import random
import sys

MASTER = "/media/loterio/workspace/workspace/research/scene-memory"
sys.path.insert(0, MASTER)

from scene_memory import datasets
from scene_memory.eval.e2e import substring_match
from scene_memory.retrieve.base import make as make_retriever
from scene_memory.scene.query import (merged_pool, pick_from_pool,
                                      resolve_query_heuristic)
from scene_memory.scene.resolver_llm import extract_triples
from scene_memory.scene.scene import Scene

BOOTSTRAP_SAMPLES = 10_000
MERGE_SIM = 0.5
H2_REQUIRED_DELTA = 0.119          # o Δ do 64k que o pré-registro exigia igualar


class CachedOnlyClient:
    model = "qwen2.5-coder:14b"

    def complete(self, system_prompt: str, prompt: str) -> str:
        raise RuntimeError("re-teste deve ler só o cache de triplas")


def per_question(variant: str, use_merge: bool) -> list[tuple[int, int, str]]:
    examples = datasets.load(f"mab_fact_{variant}")
    triples = extract_triples(examples[0].units, CachedOnlyClient(), variant,
                              progress=False)
    scene = Scene.from_triples(examples[0].units, triples)
    retriever = make_retriever("bm25")
    rows = []
    for example in examples:
        gold = example.gold_answer or ""
        slot = resolve_query_heuristic(scene, example.query)
        if slot is None:
            unit = None
        elif use_merge:
            value = pick_from_pool(merged_pool(scene, slot, MERGE_SIM))
            unit = value.unit if value else None
        else:
            unit = slot.current.unit if slot.current else None
        scene_hit = int(unit is not None and bool(gold)
                        and substring_match(unit.text, gold))
        ranked = retriever.retrieve(example.units, example.query, 1)
        top1 = {u.id: u for u in example.units}[ranked[0].unit_id] if ranked else None
        top1_hit = int(top1 is not None and bool(gold)
                       and substring_match(top1.text, gold))
        rows.append((scene_hit, top1_hit, example.category))
    return rows


def confidence_interval(deltas: list[int]) -> tuple[float, float, float]:
    rng = random.Random(0)
    size = len(deltas)
    means = sorted(sum(rng.choice(deltas) for _ in range(size)) / size
                   for _ in range(BOOTSTRAP_SAMPLES))
    return (sum(deltas) / size,
            means[int(0.05 * BOOTSTRAP_SAMPLES)],
            means[int(0.95 * BOOTSTRAP_SAMPLES)])


def report(name: str, rows: list[tuple[int, int, str]]) -> tuple[float, float]:
    conflict = [row for row in rows if row[2] == "conflict"]
    delta_conflict = (0.0, 0.0)
    for label, subset in (("conflict", conflict), ("all", rows)):
        if not subset:
            continue
        deltas = [scene - top1 for scene, top1, _ in subset]
        mean, low, high = confidence_interval(deltas)
        scene_acc = sum(scene for scene, _, _ in subset) / len(subset)
        top1_acc = sum(top1 for _, top1, _ in subset) / len(subset)
        verdict = ("SIGNIFICATIVO" if low > 0
                   else "negativo" if high < 0 else "CI toca 0")
        print(f"  {name:14s} {label:8s} n={len(subset):3d}  top1={top1_acc:.3f} "
              f"scene={scene_acc:.3f}  Δ={mean:+.3f} CI90[{low:+.3f},{high:+.3f}]  {verdict}")
        if label == "conflict":
            delta_conflict = (mean, low)
    return delta_conflict


SCALES = ["sh_6k", "sh_32k", "sh_64k", "sh_262k"]
for use_merge in (False, True):
    config = "master +merge (S1+S2+S3)" if use_merge else "master padrão (S2+S3)"
    print(f"\n{'=' * 72}\nH2 EXPLORATÓRIO — {config}\n{'=' * 72}")
    pooled = []
    delta_262k = (0.0, 0.0)
    for scale in SCALES:
        rows = per_question(scale, use_merge)
        result = report(scale, rows)
        if scale == "sh_262k":
            delta_262k = result
        pooled.extend(rows)
    print()
    report("POOLED", pooled)
    mean_262k, low_262k = delta_262k
    clause_ci = low_262k > 0
    clause_magnitude = mean_262k >= H2_REQUIRED_DELTA
    print(f"\n  critério H2 no 262k: CI90 acima de zero -> "
          f"{'PASSA' if clause_ci else 'FALHA'}"
          f" | Δ >= +{H2_REQUIRED_DELTA:.3f} -> "
          f"{'PASSA' if clause_magnitude else 'FALHA'}")
    print(f"  veredito (exploratório): "
          f"{'PASSARIA' if clause_ci and clause_magnitude else 'não passaria'}")
