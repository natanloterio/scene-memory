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

    examples = datasets.load(args.dataset)
    variant = args.dataset.replace("mab_fact_", "")
    resolver_client = make_client(args.resolver_model)
    print(f"scene-query: dataset={args.dataset} n={len(examples)}")
    print(f"  indexing triples with {resolver_client.name} (cached)...")
    triples = extract_triples(examples[0].units, resolver_client, variant,
                              batch_size=args.batch, progress=not args.quiet)

    merge_sim = args.merge_sim if args.merged else None
    results = [eval_retrieve_top1(examples, retriever_name=args.retriever)]
    results.append(eval_scene_query(examples, triples, merge_sim=merge_sim))  # pure, abstain=miss
    if args.llm_query:
        results.append(eval_scene_query(examples, triples, client=resolver_client))  # LLM query-side
    results.append(eval_scene_query(examples, triples, fallback_retriever=args.retriever,
                                    merge_sim=merge_sim,
                                    blind_fallback=args.blind_fallback))  # hybrid

    print()
    for result in results:
        conflict_stats = result.by_category.get("conflict", {})
        stable_stats = result.by_category.get("stable", {})
        print(f"  {result.method:16s} overall={result.overall:.3f}  abstain={result.abstain:.3f}  "
              f"conflict={conflict_stats.get('acc', 0):.3f}(n={conflict_stats.get('n', 0)})  "
              f"stable={stable_stats.get('acc', 0):.3f}(n={stable_stats.get('n', 0)})")
    dump_json(args.out, [asdict(result) for result in results])


def add_scene_query_parser(sub) -> None:
    query_parser = sub.add_parser("scene-query", help="index INTO the scene: query -> slot -> current (judge-free)")
    query_parser.add_argument("--dataset", default="mab_fact_sh_6k")
    query_parser.add_argument("--retriever", default="bm25", help="baseline + hybrid fallback retriever")
    query_parser.add_argument("--resolver-model", default="ollama:qwen2.5-coder:14b")
    query_parser.add_argument("--batch", type=int, default=40)
    query_parser.add_argument("--llm-query", action="store_true", help="also run LLM query-side extraction")
    query_parser.add_argument("--merged", action="store_true",
                              help="S1: resolve via sibling-merged pool (split-slot repair)")
    query_parser.add_argument("--merge-sim", type=float, default=0.5,
                              help="relation-token Jaccard threshold for the sibling merge")
    query_parser.add_argument("--blind-fallback", action="store_true",
                              help="S4: hybrid answers blind-regime slots from the retriever top-1")
    query_parser.add_argument("--quiet", action="store_true")
    query_parser.add_argument("--out", default=None)
    query_parser.set_defaults(func=cmd_scene_query)
