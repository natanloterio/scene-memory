"""`run` and `search` subcommands: retrieval-recall table and config search.

Both are fully offline (no LLM client): `run` prints the judge-free
retrieval-recall table, `search` explores config variations with a noise
guard and reports the honest held-out number.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict

from .. import datasets, retrieve
from ..harness import DEFAULT_KS, Report, evaluate
from ._common import dump_json


def _fmt(x: float) -> str:
    return f"{x:5.3f}"


def _print_table(reports: list[Report], ks: tuple[int, ...]) -> None:
    metrics = ["mrr"] + [f"recall@{k}" for k in ks]
    name_w = max(len(report.retriever) for report in reports) + 2
    header = "retriever".ljust(name_w) + "".join(metric.rjust(11) for metric in metrics)
    print("\nOVERALL  (dataset=%s, n=%d)" % (reports[0].dataset, reports[0].n))
    print(header)
    print("-" * len(header))
    for report in reports:
        row = report.retriever.ljust(name_w) + "".join(
            _fmt(report.overall[metric]).rjust(11) for metric in metrics)
        print(row)

    categories = sorted(reports[0].by_category)
    for category in categories:
        print(f"\nBY CATEGORY: {category}")
        print(header)
        print("-" * len(header))
        for report in reports:
            row = report.retriever.ljust(name_w) + "".join(
                _fmt(report.by_category[category][metric]).rjust(11) for metric in metrics)
            print(row)


def cmd_run(args: argparse.Namespace) -> None:
    examples = datasets.load(args.dataset)
    ks = tuple(args.k) if args.k else DEFAULT_KS
    reports = [evaluate(examples, retrieve.make(name), args.dataset, ks) for name in args.retriever]
    _print_table(reports, ks)
    dump_json(args.out, [asdict(report) for report in reports])


def cmd_search(args: argparse.Namespace) -> None:
    from ..search import search
    from ..search.loop import crossval_loo

    search_result = search(
        dataset=args.dataset, space=args.space, target=args.target, guard=args.guard,
        k=args.k, margin=args.margin, bootstrap=args.bootstrap, seed=args.seed,
        budget=args.budget, verbose=not args.quiet,
    )
    print("\n" + "=" * 62)
    print("IN-SAMPLE search (searched over these examples — optimistic):")
    if search_result.winner:
        winner = search_result.winner
        print(f"  best: {winner.cfg}  {search_result.target} recall@{search_result.k} "
              f"{search_result.baseline_obj:.3f} -> {winner.obj:.3f}")
    else:
        best = search_result.best_within_noise
        print(f"  none beat noise; best {best.cfg} obj={best.obj:.3f}")

    # the honest headline: held-out
    crossval = crossval_loo(dataset=args.dataset, space=args.space, target=args.target,
                            guard=args.guard, k=args.k, bootstrap=args.bootstrap,
                            seed=args.seed, verbose=False)
    print("\nHELD-OUT leave-one-out (the honest number):")
    print(f"  baseline -> selected: {crossval['baseline_heldout']:.3f} -> {crossval['selected_heldout']:.3f} "
          f"(delta {crossval['delta_mean']:+.3f}, CI[{crossval['ci_lo']:+.3f},{crossval['ci_hi']:+.3f}])")
    verdict = ("SIGNIFICANT win" if crossval["clears_zero"]
               else "real direction but NOT significant (CI touches 0; n too small)")
    print(f"  verdict: {verdict}")
    print(f"  selection stability: {crossval['selection_stability']}")
    print("=" * 62)
    dump_json(args.out, {"in_sample": asdict(search_result), "held_out": crossval},
              leading_newline=False, default=str)


def add_run_parser(sub) -> None:
    run_parser = sub.add_parser("run", help="run retrieval-recall")
    run_parser.add_argument("--dataset", default="probe")
    run_parser.add_argument("--retriever", nargs="+", default=["bm25", "grep", "vector", "scene_stub"])
    run_parser.add_argument("--k", nargs="+", type=int, default=list(DEFAULT_KS))
    run_parser.add_argument("--out", default=None)
    run_parser.set_defaults(func=cmd_run)


def add_search_parser(sub) -> None:
    search_parser = sub.add_parser("search", help="search variations until one beats baseline (with noise guard)")
    search_parser.add_argument("--dataset", default="probe")
    search_parser.add_argument("--space", default="grid")
    search_parser.add_argument("--target", default="update", help="category to optimize")
    search_parser.add_argument("--guard", default="stable", help="category that must not regress")
    search_parser.add_argument("--k", type=int, default=1)
    search_parser.add_argument("--margin", type=float, default=0.0)
    search_parser.add_argument("--bootstrap", type=int, default=2000)
    search_parser.add_argument("--seed", type=int, default=0)
    search_parser.add_argument("--budget", type=int, default=None)
    search_parser.add_argument("--quiet", action="store_true", help="hide per-trial log")
    search_parser.add_argument("--out", default=None)
    search_parser.set_defaults(func=cmd_search)
