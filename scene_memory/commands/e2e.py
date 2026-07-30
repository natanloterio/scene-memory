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
    # (examples[0].units) and the header prints the effective n — slicing
    # examples would change published numbers.
    examples = datasets.load(args.dataset)
    client = make_client(args.model)
    # Opt-in only. Left unset the client keeps its own default (32), which is
    # what every published e2e number was run at — _common.py warns against
    # swapping the floors between commands. Set it to match scene-read's 64
    # when the two arms are being compared to each other.
    if args.num_predict:
        from ._common import bump_num_predict
        bump_num_predict(client, args.num_predict)
    print(f"e2e: dataset={args.dataset} model={client.name} k={args.k} "
          f"n={len(examples) if not args.limit else args.limit}\n")

    needs_triples = any(condition in ("topk_resolved_llm", "topk_resolved_scene")
                        for condition in args.conditions)
    llm_slot_fn = scene_slot_fn = None
    if needs_triples:
        from ..scene.resolver_llm import extract_triples, slot_of
        from ..scene.scene import Scene
        variant = args.dataset.replace("mab_fact_", "")
        resolver_client = make_client(args.resolver_model)
        print(f"  indexing triples with {resolver_client.name} (cached)...")
        triples = extract_triples(examples[0].units, resolver_client, variant,
                                  batch_size=args.batch, progress=not args.quiet)
        llm_slot_fn = lambda unit: slot_of(unit, triples)
        scene = Scene.from_triples(examples[0].units, triples)
        scene_slot_fn = scene.slot_of
        print(f"  scene: {scene.stats()}\n")

    from ..eval.e2e import substring_match_relaxed
    matcher = substring_match_relaxed if args.dataset.startswith("lme") else None

    results = []
    for cond in args.conditions:
        slot_fn = (llm_slot_fn if cond == "topk_resolved_llm"
                   else scene_slot_fn if cond == "topk_resolved_scene" else None)
        result = evaluate_e2e(examples, client, cond, k=args.k, retriever_name=args.retriever,
                              limit=args.limit, progress=not args.quiet, slot_fn=slot_fn,
                              matcher=matcher)
        results.append(result)
        cats = " ".join(f"{category}={result.by_category[category]:.3f}"
                        for category in sorted(result.by_category))
        print(f"  {cond:10s} overall={result.overall:.3f}   {cats}")
    if args.out:
        from dataclasses import asdict
        dump_json(args.out, [asdict(result) for result in results])


def add_e2e_parser(sub) -> None:
    e2e_parser = sub.add_parser("e2e", help="end-to-end answer accuracy (real MAB-style metric)")
    e2e_parser.add_argument("--dataset", default="mab_fact_sh_6k")
    e2e_parser.add_argument("--model", default="ollama:qwen2.5:0.5b")
    e2e_parser.add_argument("--conditions", nargs="+", default=["full", "topk", "topk_rec"])
    e2e_parser.add_argument("--k", type=int, default=8)
    # bm25, matching scene-read: a grep default silently gave the two H1 arms
    # different retrieval quality (recall@5 0.882 vs 0.960) and confounded it.
    e2e_parser.add_argument("--retriever", default="bm25")
    # Unset by default: every published e2e number ran at the client default of
    # 32, while scene-read bumps to READER_MIN_PREDICT=64. Pass 64 to compare
    # the two H1 arms at one output budget; leave unset to reproduce the record.
    e2e_parser.add_argument("--num-predict", type=int, default=None,
                            help="floor for the reader's output budget (64 matches scene-read; "
                                 "unset keeps the client default of 32, as published)")
    e2e_parser.add_argument("--resolver-model", default="ollama:qwen2.5-coder:14b",
                            help="model used to extract triples for topk_resolved_llm")
    e2e_parser.add_argument("--batch", type=int, default=40, help="facts per extraction call")
    e2e_parser.add_argument("--limit", type=int, default=None)
    e2e_parser.add_argument("--quiet", action="store_true")
    e2e_parser.add_argument("--out", default=None)
    e2e_parser.set_defaults(func=cmd_e2e)
