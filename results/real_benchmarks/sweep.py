#!/usr/bin/env python3
"""Full offline retrieval-recall sweep over the real datasets.

Judge-free primary metric (harness.evaluate): recall@k + MRR against the gold
unit ids derived by the dataset loaders. No LLM, no fabricated context, no
unconditional scoring — every number here comes from comparing a retriever's
ranked unit ids against the dataset's gold ids.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict
from pathlib import Path

from scene_memory import datasets, retrieve
from scene_memory.harness import evaluate

OUT = Path(__file__).resolve().parent
KS = (1, 3, 5)

DATASETS = [
    "lme_ku",           # oracle / no-drowning control (degenerate: gold == corpus)
    "lme_ku_s",         # full haystack, knowledge-update
    "lme_heldout_s",    # pre-registered held-out, 422 non-KU questions
    "mab_fact_sh_6k",
    "mab_fact_sh_32k",
    "mab_fact_sh_64k",
    "mab_fact_sh_262k",
    "mab_fact_mh_6k",   # multi-hop chain gold
]
RETRIEVERS = ["bm25", "grep", "vector", "scene_stub"]


def main() -> None:
    all_results = {}
    for ds_name in DATASETS:
        t0 = time.time()
        try:
            examples = datasets.load(ds_name)
        except Exception as exc:  # dataset missing / unreadable
            print(f"[SKIP] {ds_name}: {exc}", flush=True)
            all_results[ds_name] = {"error": str(exc)}
            continue

        n_units = len(examples[0].units) if examples else 0
        print(f"\n=== {ds_name}  n={len(examples)}  units/ex={n_units} ===", flush=True)
        ds_out = {"n": len(examples), "units_per_example": n_units, "reports": {}}

        for r_name in RETRIEVERS:
            t1 = time.time()
            try:
                report = evaluate(examples, retrieve.make(r_name), ds_name, KS)
            except Exception as exc:
                print(f"  {r_name:12s} ERROR: {exc}", flush=True)
                ds_out["reports"][r_name] = {"error": str(exc)}
                continue
            dt = time.time() - t1
            ov = report.overall
            print(f"  {r_name:12s} mrr={ov['mrr']:.3f} "
                  f"r@1={ov['recall@1']:.3f} r@3={ov['recall@3']:.3f} "
                  f"r@5={ov['recall@5']:.3f}  ({dt:.1f}s, {dt/len(examples)*1000:.1f}ms/q)",
                  flush=True)
            rep = asdict(report)
            rep["wall_seconds"] = dt
            rep["ms_per_query"] = dt / len(examples) * 1000
            ds_out["reports"][r_name] = rep

        ds_out["dataset_wall_seconds"] = time.time() - t0
        all_results[ds_name] = ds_out
        (OUT / "sweep_results.json").write_text(
            json.dumps(all_results, indent=2, default=str), encoding="utf-8")

    print("\nWrote", OUT / "sweep_results.json", flush=True)


if __name__ == "__main__":
    main()
