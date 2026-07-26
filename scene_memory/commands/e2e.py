"""`e2e` subcommand: end-to-end answer accuracy (the real MAB-style metric).

Lazy imports on purpose: the eval/reader/scene modules are only pulled in
when this subcommand actually runs, keeping `python -m scene_memory.cli list`
fast and side-effect free.
"""
from __future__ import annotations

import argparse

from .. import datasets
from ._common import dump_json


def cmd_e2e(args: argparse.Namespace) -> None:
    from ..eval.e2e import evaluate_e2e
    from ..reader.clients import make_client

    # NOTE: no up-front --limit slice here. limit is passed through to
    # evaluate_e2e; triple extraction below must see the FULL corpus
    # (exs[0].units) and the header prints the effective n — slicing exs
    # would change published numbers.
    exs = datasets.load(args.dataset)
    client = make_client(args.model)
    print(f"e2e: dataset={args.dataset} model={client.name} k={args.k} "
          f"n={len(exs) if not args.limit else args.limit}\n")

    needs_triples = any(c in ("topk_resolved_llm", "topk_resolved_scene") for c in args.conditions)
    llm_slot_fn = scene_slot_fn = None
    if needs_triples:
        from ..scene.resolver_llm import extract_triples, slot_of
        from ..scene.scene import Scene
        variant = args.dataset.replace("mab_fact_", "")
        rclient = make_client(args.resolver_model)
        print(f"  indexing triples with {rclient.name} (cached)...")
        triples = extract_triples(exs[0].units, rclient, variant,
                                  batch_size=args.batch, progress=not args.quiet)
        llm_slot_fn = lambda u: slot_of(u, triples)  # noqa: E731
        scene = Scene.from_triples(exs[0].units, triples)
        scene_slot_fn = scene.slot_of
        print(f"  scene: {scene.stats()}\n")

    from ..eval.e2e import substring_match_relaxed
    matcher = substring_match_relaxed if args.dataset.startswith("lme") else None

    results = []
    for cond in args.conditions:
        sf = (llm_slot_fn if cond == "topk_resolved_llm"
              else scene_slot_fn if cond == "topk_resolved_scene" else None)
        r = evaluate_e2e(exs, client, cond, k=args.k, retriever_name=args.retriever,
                         limit=args.limit, progress=not args.quiet, slot_fn=sf, matcher=matcher)
        results.append(r)
        cats = " ".join(f"{c}={r.by_category[c]:.3f}" for c in sorted(r.by_category))
        print(f"  {cond:10s} overall={r.overall:.3f}   {cats}")
    if args.out:
        from dataclasses import asdict
        dump_json(args.out, [asdict(r) for r in results])


def add_e2e_parser(sub) -> None:
    e = sub.add_parser("e2e", help="end-to-end answer accuracy (real MAB-style metric)")
    e.add_argument("--dataset", default="mab_fact_sh_6k")
    e.add_argument("--model", default="ollama:qwen2.5:0.5b")
    e.add_argument("--conditions", nargs="+", default=["full", "topk", "topk_rec"])
    e.add_argument("--k", type=int, default=8)
    e.add_argument("--retriever", default="grep")
    e.add_argument("--resolver-model", default="ollama:qwen2.5-coder:14b",
                   help="model used to extract triples for topk_resolved_llm")
    e.add_argument("--batch", type=int, default=40, help="facts per extraction call")
    e.add_argument("--limit", type=int, default=None)
    e.add_argument("--quiet", action="store_true")
    e.add_argument("--out", default=None)
    e.set_defaults(func=cmd_e2e)
