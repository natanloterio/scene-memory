"""`scene-query` subcommand: index INTO the scene, judge-free.

Compares retrieve-top1 vs scene-query (pure / LLM query-side / hybrid
fallback) on the same "does the single returned fact contain gold?" basis.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict

from .. import datasets
from ._common import dump_json


def cmd_scene_query(args: argparse.Namespace) -> None:
    """Index INTO the scene: map query -> slot -> current value, judge-free."""
    from ..eval.scene_query import eval_retrieve_top1, eval_scene_query
    from ..reader.clients import make_client
    from ..scene.resolver_llm import extract_triples

    exs = datasets.load(args.dataset)
    variant = args.dataset.replace("mab_fact_", "")
    rclient = make_client(args.resolver_model)
    print(f"scene-query: dataset={args.dataset} n={len(exs)}")
    print(f"  indexing triples with {rclient.name} (cached)...")
    triples = extract_triples(exs[0].units, rclient, variant,
                              batch_size=args.batch, progress=not args.quiet)

    results = [eval_retrieve_top1(exs, retriever_name=args.retriever)]
    results.append(eval_scene_query(exs, triples))                      # pure, abstain=miss
    if args.llm_query:
        results.append(eval_scene_query(exs, triples, client=rclient))  # LLM query-side
    results.append(eval_scene_query(exs, triples, fallback_retriever=args.retriever))  # hybrid

    print()
    for r in results:
        conf = r.by_category.get("conflict", {})
        stab = r.by_category.get("stable", {})
        print(f"  {r.method:16s} overall={r.overall:.3f}  abstain={r.abstain:.3f}  "
              f"conflict={conf.get('acc', 0):.3f}(n={conf.get('n', 0)})  "
              f"stable={stab.get('acc', 0):.3f}(n={stab.get('n', 0)})")
    dump_json(args.out, [asdict(r) for r in results])


def add_scene_query_parser(sub) -> None:
    q = sub.add_parser("scene-query", help="index INTO the scene: query -> slot -> current (judge-free)")
    q.add_argument("--dataset", default="mab_fact_sh_6k")
    q.add_argument("--retriever", default="bm25", help="baseline + hybrid fallback retriever")
    q.add_argument("--resolver-model", default="ollama:qwen2.5-coder:14b")
    q.add_argument("--batch", type=int, default=40)
    q.add_argument("--llm-query", action="store_true", help="also run LLM query-side extraction")
    q.add_argument("--quiet", action="store_true")
    q.add_argument("--out", default=None)
    q.set_defaults(func=cmd_scene_query)
