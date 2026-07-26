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
    name_w = max(len(r.retriever) for r in reports) + 2
    header = "retriever".ljust(name_w) + "".join(m.rjust(11) for m in metrics)
    print("\nOVERALL  (dataset=%s, n=%d)" % (reports[0].dataset, reports[0].n))
    print(header)
    print("-" * len(header))
    for r in reports:
        row = r.retriever.ljust(name_w) + "".join(_fmt(r.overall[m]).rjust(11) for m in metrics)
        print(row)

    cats = sorted(reports[0].by_category)
    for c in cats:
        print(f"\nBY CATEGORY: {c}")
        print(header)
        print("-" * len(header))
        for r in reports:
            row = r.retriever.ljust(name_w) + "".join(_fmt(r.by_category[c][m]).rjust(11) for m in metrics)
            print(row)


def cmd_run(args: argparse.Namespace) -> None:
    exs = datasets.load(args.dataset)
    ks = tuple(args.k) if args.k else DEFAULT_KS
    reports = [evaluate(exs, retrieve.make(name), args.dataset, ks) for name in args.retriever]
    _print_table(reports, ks)
    dump_json(args.out, [asdict(r) for r in reports])


def cmd_search(args: argparse.Namespace) -> None:
    from ..search import search
    from ..search.loop import crossval_loo

    res = search(
        dataset=args.dataset, space=args.space, target=args.target, guard=args.guard,
        k=args.k, margin=args.margin, bootstrap=args.bootstrap, seed=args.seed,
        budget=args.budget, verbose=not args.quiet,
    )
    print("\n" + "=" * 62)
    print("IN-SAMPLE search (searched over these examples — optimistic):")
    if res.winner:
        w = res.winner
        print(f"  best: {w.cfg}  {res.target} recall@{res.k} {res.baseline_obj:.3f} -> {w.obj:.3f}")
    else:
        b = res.best_within_noise
        print(f"  none beat noise; best {b.cfg} obj={b.obj:.3f}")

    # the honest headline: held-out
    cv = crossval_loo(dataset=args.dataset, space=args.space, target=args.target,
                      guard=args.guard, k=args.k, bootstrap=args.bootstrap,
                      seed=args.seed, verbose=False)
    print("\nHELD-OUT leave-one-out (the honest number):")
    print(f"  baseline -> selected: {cv['baseline_heldout']:.3f} -> {cv['selected_heldout']:.3f} "
          f"(delta {cv['delta_mean']:+.3f}, CI[{cv['ci_lo']:+.3f},{cv['ci_hi']:+.3f}])")
    verdict = ("SIGNIFICANT win" if cv["clears_zero"]
               else "real direction but NOT significant (CI touches 0; n too small)")
    print(f"  verdict: {verdict}")
    print(f"  selection stability: {cv['selection_stability']}")
    print("=" * 62)
    dump_json(args.out, {"in_sample": asdict(res), "held_out": cv},
              leading_newline=False, default=str)


def add_run_parser(sub) -> None:
    r = sub.add_parser("run", help="run retrieval-recall")
    r.add_argument("--dataset", default="probe")
    r.add_argument("--retriever", nargs="+", default=["bm25", "grep", "vector", "scene_stub"])
    r.add_argument("--k", nargs="+", type=int, default=list(DEFAULT_KS))
    r.add_argument("--out", default=None)
    r.set_defaults(func=cmd_run)


def add_search_parser(sub) -> None:
    s = sub.add_parser("search", help="search variations until one beats baseline (with noise guard)")
    s.add_argument("--dataset", default="probe")
    s.add_argument("--space", default="grid")
    s.add_argument("--target", default="update", help="category to optimize")
    s.add_argument("--guard", default="stable", help="category that must not regress")
    s.add_argument("--k", type=int, default=1)
    s.add_argument("--margin", type=float, default=0.0)
    s.add_argument("--bootstrap", type=int, default=2000)
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--budget", type=int, default=None)
    s.add_argument("--quiet", action="store_true", help="hide per-trial log")
    s.add_argument("--out", default=None)
    s.set_defaults(func=cmd_search)
