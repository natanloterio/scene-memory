#!/usr/bin/env python3
"""Paired bootstrap: does scene_stub actually beat bm25 on retrieval recall?

The prereg (docs/prereg-heldout.md) fixes alpha=0.10 and CI90 by paired
bootstrap. We reuse that discipline for the offline retrieval metric so the
"scene vs bm25" claim gets a significance test instead of an eyeball diff.

Paired = the same example is scored by both retrievers, and we resample
examples (not scores) with a fixed seed, so the comparison controls for
per-question difficulty.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

from scene_memory import datasets, retrieve
from scene_memory.harness import evaluate

OUT = Path(__file__).resolve().parent
KS = (1, 3, 5)
B = 10_000
SEED = 42
ALPHA = 0.10  # -> CI90

PAIRS = [("scene_stub", "bm25"), ("bm25", "grep"), ("bm25", "vector")]
DATASETS = ["lme_ku_s", "lme_heldout_s", "mab_fact_sh_6k",
            "mab_fact_sh_32k", "mab_fact_sh_64k", "mab_fact_sh_262k"]


def per_example_rows(examples, retriever_name):
    """Retrieve once; recall for every k comes from the same ranked list."""
    rep = evaluate(examples, retrieve.make(retriever_name), "x", KS)
    return {row.id: row.recall for row in rep.per_example}


def paired_ci(a_vals: list[float], b_vals: list[float]):
    """CI on mean(a - b) by resampling example indices."""
    diffs = [a - b for a, b in zip(a_vals, b_vals)]
    n = len(diffs)
    point = sum(diffs) / n
    rng = random.Random(SEED)
    means = []
    for _ in range(B):
        s = 0.0
        for _ in range(n):
            s += diffs[rng.randrange(n)]
        means.append(s / n)
    means.sort()
    lo = means[int((ALPHA / 2) * B)]
    hi = means[int((1 - ALPHA / 2) * B) - 1]
    return point, lo, hi


def main() -> None:
    out = {}
    for ds in DATASETS:
        try:
            examples = datasets.load(ds)
        except Exception as exc:
            print(f"[SKIP] {ds}: {exc}", flush=True)
            continue
        print(f"\n=== {ds} (n={len(examples)}) ===", flush=True)
        out[ds] = {}
        cache = {}
        for name in {n for pair in PAIRS for n in pair}:
            cache[name] = per_example_rows(examples, name)
        for k in (1, 5):
            for a_name, b_name in PAIRS:
                a_map, b_map = cache[a_name], cache[b_name]
                ids = sorted(a_map)
                point, lo, hi = paired_ci([a_map[i][k] for i in ids],
                                          [b_map[i][k] for i in ids])
                sig = "SIGNIFICANT" if (lo > 0 or hi < 0) else "not significant (CI spans 0)"
                label = f"{a_name} - {b_name}  recall@{k}"
                print(f"  {label:34s} delta={point:+.4f}  CI90[{lo:+.4f},{hi:+.4f}]  {sig}",
                      flush=True)
                out[ds][f"{a_name}-{b_name}@{k}"] = {
                    "delta": point, "ci90_lo": lo, "ci90_hi": hi, "significant": sig.startswith("SIG")}
        (OUT / "paired_bootstrap.json").write_text(
            json.dumps(out, indent=2), encoding="utf-8")
    print("\nWrote", OUT / "paired_bootstrap.json", flush=True)


if __name__ == "__main__":
    main()
