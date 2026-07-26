"""Paired bootstrap for scene-query vs top-1 on MAB FactConsolidation (Frente 3).

Per-scale AND pooled CI of the per-question delta (scene − top1), judge-free.
Uses cached triples (run `cli scene-query --dataset mab_fact_<v>` first).

    python3 eval/mab_bootstrap.py sh_6k sh_32k sh_64k
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory import datasets
from scene_memory.eval.e2e import substring_match
from scene_memory.reader.clients import make_client
from scene_memory.retrieve.base import make as make_retriever
from scene_memory.scene.query import resolve_query_heuristic
from scene_memory.scene.resolver_llm import extract_triples
from scene_memory.scene.scene import Scene


def per_question(variant: str) -> list[tuple[int, int, str]]:
    """[(scene_hit, top1_hit, category)] per question, same judge-free basis."""
    exs = datasets.load(f"mab_fact_{variant}")
    rclient = make_client("ollama:qwen2.5-coder:14b")
    triples = extract_triples(exs[0].units, rclient, variant,
                              batch_size=40, progress=False)     # cache hit
    scene = Scene.from_triples(exs[0].units, triples)
    ret = make_retriever("bm25")
    rows = []
    for ex in exs:
        gold = ex.gold_answer or ""
        slot = resolve_query_heuristic(scene, ex.query)
        cur = slot.current.unit if slot and slot.current else None
        s_hit = int(cur is not None and bool(gold) and substring_match(cur.text, gold))
        ranked = ret.retrieve(ex.units, ex.query, 1)
        t1 = {u.id: u for u in ex.units}[ranked[0].unit_id] if ranked else None
        t_hit = int(t1 is not None and bool(gold) and substring_match(t1.text, gold))
        rows.append((s_hit, t_hit, ex.category))
    return rows


def ci(deltas: list[int], b: int = 10000, seed: int = 0) -> tuple[float, float, float]:
    rng = random.Random(seed)
    n = len(deltas)
    means = sorted(sum(rng.choice(deltas) for _ in range(n)) / n for _ in range(b))
    return sum(deltas) / n, means[int(0.05 * b)], means[int(0.95 * b)]


def report(name: str, rows: list[tuple[int, int, str]]) -> None:
    for label, sub in (("conflict", [r for r in rows if r[2] == "conflict"]),
                       ("all", rows)):
        if not sub:
            continue
        deltas = [s - t for s, t, _ in sub]
        mean, lo, hi = ci(deltas)
        s_acc = sum(s for s, _, _ in sub) / len(sub)
        t_acc = sum(t for _, t, _ in sub) / len(sub)
        verdict = "SIGNIFICATIVO" if lo > 0 else ("negativo" if hi < 0 else "CI toca 0")
        print(f"  {name:14s} {label:8s} n={len(sub):3d}  top1={t_acc:.3f} "
              f"scene={s_acc:.3f}  Δ={mean:+.3f} CI90[{lo:+.3f},{hi:+.3f}]  {verdict}")


if __name__ == "__main__":
    variants = sys.argv[1:] or ["sh_6k", "sh_32k", "sh_64k"]
    pooled: list[tuple[int, int, str]] = []
    print("scene-query vs top1:bm25 — bootstrap pareado (judge-free)\n")
    for v in variants:
        rows = per_question(v)
        report(v, rows)
        pooled.extend(rows)
    if len(variants) > 1:
        print()
        report("POOLED", pooled)
    print("\nNota: perguntas correlacionadas dentro de cada escala (pool de fatos"
          "\ncompartilhado); o pooled assume independência entre escalas — leia o"
          "\nCI como aproximação, não como prova definitiva.")
