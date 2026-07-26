"""CLI: run retrieval-recall over a dataset for one or more retrievers.

    python -m scene_memory.cli run --dataset probe --retriever bm25 grep vector scene_stub
    python -m scene_memory.cli list
"""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict

from . import datasets, retrieve
from .harness import DEFAULT_KS, Report, evaluate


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
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump([asdict(r) for r in reports], f, ensure_ascii=False, indent=2)
        print(f"\nwrote {args.out}")


def cmd_search(args: argparse.Namespace) -> None:
    from dataclasses import asdict

    from .search import search
    from .search.loop import crossval_loo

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
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump({"in_sample": asdict(res), "held_out": cv}, f,
                      ensure_ascii=False, indent=2, default=str)
        print(f"wrote {args.out}")


def cmd_e2e(args: argparse.Namespace) -> None:
    from .eval.e2e import evaluate_e2e
    from .reader.clients import make_client

    exs = datasets.load(args.dataset)
    client = make_client(args.model)
    print(f"e2e: dataset={args.dataset} model={client.name} k={args.k} "
          f"n={len(exs) if not args.limit else args.limit}\n")

    needs_triples = any(c in ("topk_resolved_llm", "topk_resolved_scene") for c in args.conditions)
    llm_slot_fn = scene_slot_fn = None
    if needs_triples:
        from .scene.resolver_llm import extract_triples, slot_of
        from .scene.scene import Scene
        variant = args.dataset.replace("mab_fact_", "")
        rclient = make_client(args.resolver_model)
        print(f"  indexing triples with {rclient.name} (cached)...")
        triples = extract_triples(exs[0].units, rclient, variant,
                                  batch_size=args.batch, progress=not args.quiet)
        llm_slot_fn = lambda u: slot_of(u, triples)  # noqa: E731
        scene = Scene.from_triples(exs[0].units, triples)
        scene_slot_fn = scene.slot_of
        print(f"  scene: {scene.stats()}\n")

    from .eval.e2e import substring_match_relaxed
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
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump([asdict(r) for r in results], f, ensure_ascii=False, indent=2)
        print(f"\nwrote {args.out}")


def cmd_scene_query(args: argparse.Namespace) -> None:
    """Index INTO the scene: map query -> slot -> current value, judge-free."""
    from dataclasses import asdict

    from .eval.scene_query import eval_retrieve_top1, eval_scene_query
    from .reader.clients import make_client
    from .scene.resolver_llm import extract_triples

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
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump([asdict(r) for r in results], f, ensure_ascii=False, indent=2)
        print(f"\nwrote {args.out}")


def cmd_scene_query_conv(args: argparse.Namespace) -> None:
    """Conversational scene-query on LongMemEval: retrieve -> extract per-session
    facts -> resolve query to a slot -> slot.current. Reader-free, judge-free."""
    from dataclasses import asdict

    from .eval.scene_query import eval_scene_query_conv
    from .reader.clients import make_client

    exs = datasets.load(args.dataset)
    if args.limit:
        exs = exs[:args.limit]
    client = make_client(args.resolver_model)
    select_client = make_client(args.select_model) if args.select_model else None
    print(f"scene-query-conv: dataset={args.dataset} n={len(exs)} k={args.k} "
          f"extractor={client.name} select={select_client.name if select_client else 'heuristic'}")
    print("  extracting per-session facts (cached, first run is slow)...\n")
    scene_r, top_r = eval_scene_query_conv(exs, client, retriever_name=args.retriever,
                                           k=args.k, version=args.version,
                                           extract_passes=args.extract_passes,
                                           merge_sim=args.merge_sim if args.merge_sim >= 0 else None,
                                           select_client=select_client,
                                           prev_aware=args.prev_aware,
                                           yesno=args.yesno,
                                           strict_select=args.strict_select,
                                           progress=not args.quiet)
    print()
    for r in (top_r, scene_r):
        c = r.by_kind.get("count", {})
        v = r.by_kind.get("value", {})
        print(f"  {r.method:12s} session={r.session_acc:.3f} obj={r.obj_acc:.3f} "
              f"obj_abs={r.obj_acc_abs:.3f} "
              f"abstain={r.abstain:.3f} | count(n={c.get('n',0)}) sess={c.get('session',0):.3f} "
              f"obj={c.get('obj',0):.3f} | value(n={v.get('n',0)}) sess={v.get('session',0):.3f} "
              f"obj={v.get('obj',0):.3f} obj_abs={v.get('obj_abs',0):.3f}")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump([asdict(scene_r), asdict(top_r)], f, ensure_ascii=False, indent=2)
        print(f"\nwrote {args.out}")


def cmd_scene_read(args: argparse.Namespace) -> None:
    """Scene-reader: a small LLM reads the COMPRESSED scene and answers."""
    from dataclasses import asdict

    from .eval.scene_query import eval_scene_reader
    from .reader.clients import make_client

    exs = datasets.load(args.dataset)
    if args.limit:
        exs = exs[:args.limit]
    extract_client = make_client(args.resolver_model)
    read_client = make_client(args.reader_model)
    read_client.num_predict = max(getattr(read_client, "num_predict", 0), 64)
    print(f"scene-read: dataset={args.dataset} n={len(exs)} k={args.k} "
          f"extractor={extract_client.name} reader={read_client.name}\n")
    r = eval_scene_reader(exs, extract_client, read_client, retriever_name=args.retriever,
                          k=args.k, version=args.version, progress=not args.quiet)
    c, v = r.by_kind.get("count", {}), r.by_kind.get("value", {})
    print(f"\n  scene-reader acc={r.acc:.3f}  | count(n={c.get('n',0)})={c.get('acc',0):.3f} "
          f"value(n={v.get('n',0)})={v.get('acc',0):.3f}  | ~{r.avg_words:.0f} palavras/cena")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(asdict(r), f, ensure_ascii=False, indent=2)
        print(f"\nwrote {args.out}")


def cmd_list(_: argparse.Namespace) -> None:
    print("datasets: ", ", ".join(datasets.available()))
    print("retrievers:", ", ".join(retrieve.available()))




def cmd_slot_read(args):
    """Micro-reader over the winning slot's merged pool (Frente 1)."""
    from dataclasses import asdict

    from .eval.scene_query import eval_slot_reader
    from .reader.clients import make_client

    exs = datasets.load(args.dataset)
    if args.limit:
        exs = exs[:args.limit]
    extract_client = make_client(args.resolver_model)
    select_client = make_client(args.select_model)
    read_client = make_client(args.reader_model)
    read_client.num_predict = max(getattr(read_client, "num_predict", 0), 48)
    print(f"slot-read: dataset={args.dataset} n={len(exs)} k={args.k} "
          f"extractor={extract_client.name} reader={read_client.name} "
          f"strict={not args.no_strict}\n")
    r = eval_slot_reader(exs, extract_client, select_client, read_client,
                         retriever_name=args.retriever, k=args.k,
                         version=args.version, strict=not args.no_strict,
                         progress=not args.quiet)
    c, v = r.by_kind.get("count", {}), r.by_kind.get("value", {})
    print(f"\n  slot-reader acc={r.acc:.3f} acc_abs={r.acc_abs:.3f} "
          f"abstain={r.abstain:.3f} | count(n={c.get('n',0)})={c.get('acc',0):.3f} "
          f"value(n={v.get('n',0)})={v.get('acc',0):.3f} | ~{r.avg_words:.0f} palavras/slot")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(asdict(r), f, ensure_ascii=False, indent=2)
        print(f"\nwrote {args.out}")


def cmd_narrow(args):
    """Scene-guided session narrowing (Frente 2)."""
    from dataclasses import asdict

    from .eval.scene_query import eval_scene_narrow
    from .reader.clients import make_client

    exs = datasets.load(args.dataset)
    if args.limit:
        exs = exs[:args.limit]
    extract_client = make_client(args.resolver_model)
    select_client = make_client(args.select_model)
    print(f"narrow: dataset={args.dataset} n={len(exs)} k={args.k} "
          f"extractor={extract_client.name}\n")
    r = eval_scene_narrow(exs, extract_client, select_client,
                          retriever_name=args.retriever, k=args.k,
                          version=args.version, union_top1=args.union_top1,
                          progress=not args.quiet)
    print(f"\n  scene-narrow recall={r.recall:.3f} (top-{args.k}={r.base_recall_k:.3f}) "
          f"| {r.avg_sessions:.2f} sessoes/pergunta (de {args.k})")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(asdict(r), f, ensure_ascii=False, indent=2)
        print(f"\nwrote {args.out}")




def cmd_route(args):
    """Escada roteada por tipo de pergunta (contagem->estrutural, resto->scene-reader)."""
    from dataclasses import asdict

    from .eval.scene_query import eval_routed
    from .reader.clients import make_client

    exs = datasets.load(args.dataset)
    if args.limit:
        exs = exs[:args.limit]
    extract_client = make_client(args.resolver_model)
    select_client = make_client(args.select_model)
    read_client = make_client(args.reader_model)
    read_client.num_predict = max(getattr(read_client, "num_predict", 0), 64)
    print(f"route: dataset={args.dataset} n={len(exs)} k={args.k}\n")
    r = eval_routed(exs, extract_client, select_client, read_client,
                    retriever_name=args.retriever, k=args.k,
                    version=args.version, progress=not args.quiet)
    c, v = r.by_kind.get("count", {}), r.by_kind.get("value", {})
    print(f"\n  routed-ladder acc={r.acc:.3f} | count(n={c.get('n',0)})={c.get('acc',0):.3f} "
          f"[estrutural] value(n={v.get('n',0)})={v.get('acc',0):.3f} [scene-reader]")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(asdict(r), f, ensure_ascii=False, indent=2)
        print(f"\nwrote {args.out}")


def main() -> None:
    p = argparse.ArgumentParser(prog="scene_memory")
    sub = p.add_subparsers(required=True)

    r = sub.add_parser("run", help="run retrieval-recall")
    r.add_argument("--dataset", default="probe")
    r.add_argument("--retriever", nargs="+", default=["bm25", "grep", "vector", "scene_stub"])
    r.add_argument("--k", nargs="+", type=int, default=list(DEFAULT_KS))
    r.add_argument("--out", default=None)
    r.set_defaults(func=cmd_run)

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

    q = sub.add_parser("scene-query", help="index INTO the scene: query -> slot -> current (judge-free)")
    q.add_argument("--dataset", default="mab_fact_sh_6k")
    q.add_argument("--retriever", default="bm25", help="baseline + hybrid fallback retriever")
    q.add_argument("--resolver-model", default="ollama:qwen2.5-coder:14b")
    q.add_argument("--batch", type=int, default=40)
    q.add_argument("--llm-query", action="store_true", help="also run LLM query-side extraction")
    q.add_argument("--quiet", action="store_true")
    q.add_argument("--out", default=None)
    q.set_defaults(func=cmd_scene_query)

    qc = sub.add_parser("scene-query-conv", help="conversational scene-query (LongMemEval, reader-free)")
    qc.add_argument("--dataset", default="lme_ku_s")
    qc.add_argument("--retriever", default="bm25")
    qc.add_argument("--resolver-model", default="ollama:qwen2.5-coder:14b")
    qc.add_argument("--k", type=int, default=5)
    qc.add_argument("--version", default="v2", choices=["v1", "v2", "v3", "v4"], help="extractor prompt")
    qc.add_argument("--merge-sim", type=float, default=0.5,
                    help="query-time sibling-slot merge threshold (Jaccard); <0 disables")
    qc.add_argument("--prev-aware", action="store_true",
                    help="previous-state questions get the superseded value (forgetting-aware)")
    qc.add_argument("--yesno", action="store_true",
                    help="EXPLORATORY: derive yes/no answers from resolved-slot polarity")
    qc.add_argument("--strict-select", action="store_true",
                    help="honor the selector's -1 as abstention (no fallback)")
    qc.add_argument("--extract-passes", type=int, default=1,
                    help="extração em N passadas com união de triplas (anti-variância)")
    qc.add_argument("--select-model", default=None,
                    help="LLM for query->slot selection (e.g. ollama:gemma4:12b); default heuristic")
    qc.add_argument("--limit", type=int, default=None)
    qc.add_argument("--quiet", action="store_true")
    qc.add_argument("--out", default=None)
    qc.set_defaults(func=cmd_scene_query_conv)

    sr = sub.add_parser("scene-read", help="scene-reader: LLM reads the compressed scene (Stage 2i)")
    sr.add_argument("--dataset", default="lme_ku_s")
    sr.add_argument("--retriever", default="bm25")
    sr.add_argument("--resolver-model", default="ollama:gemma4:12b", help="extraction model")
    sr.add_argument("--reader-model", default="ollama:gemma4:12b", help="scene-reader model")
    sr.add_argument("--k", type=int, default=5)
    sr.add_argument("--version", default="v2", choices=["v1", "v2", "v3", "v4"])

    sl = sub.add_parser("slot-read", help="micro-leitor sobre o pool do slot vencedor")
    sl.add_argument("--dataset", default="lme_ku_s")
    sl.add_argument("--retriever", default="bm25")
    sl.add_argument("--k", type=int, default=5)
    sl.add_argument("--resolver-model", default="ollama:gemma4:12b")
    sl.add_argument("--select-model", default="ollama:gemma4:12b")
    sl.add_argument("--reader-model", default="ollama:gemma4:12b")
    sl.add_argument("--version", default="v4", choices=["v1", "v2", "v3", "v4"])
    sl.add_argument("--no-strict", action="store_true",
                    help="disable calibrated abstention (fallback on -1)")
    sl.add_argument("--limit", type=int, default=0)
    sl.add_argument("--quiet", action="store_true")
    sl.add_argument("--out", default="")
    sl.set_defaults(func=cmd_slot_read)

    nr = sub.add_parser("narrow", help="funil: sessoes-evidencia do pool do slot")
    nr.add_argument("--dataset", default="lme_ku_s")
    nr.add_argument("--retriever", default="bm25")
    nr.add_argument("--k", type=int, default=5)
    nr.add_argument("--resolver-model", default="ollama:gemma4:12b")
    nr.add_argument("--select-model", default="ollama:gemma4:12b")
    nr.add_argument("--version", default="v4", choices=["v1", "v2", "v3", "v4"])
    nr.add_argument("--union-top1", action="store_true",
                    help="funil hibrido: sessoes do pool + top-1 do BM25")
    nr.add_argument("--limit", type=int, default=0)
    nr.add_argument("--quiet", action="store_true")
    nr.add_argument("--out", default="")
    nr.set_defaults(func=cmd_narrow)

    rt = sub.add_parser("route", help="escada roteada: contagem->estrutural, resto->scene-reader")
    rt.add_argument("--dataset", default="lme_ku_s")
    rt.add_argument("--retriever", default="bm25")
    rt.add_argument("--k", type=int, default=5)
    rt.add_argument("--resolver-model", default="ollama:gemma4:12b")
    rt.add_argument("--select-model", default="ollama:gemma4:12b")
    rt.add_argument("--reader-model", default="ollama:gemma4:12b")
    rt.add_argument("--version", default="v4", choices=["v1", "v2", "v3", "v4"])
    rt.add_argument("--limit", type=int, default=0)
    rt.add_argument("--quiet", action="store_true")
    rt.add_argument("--out", default="")
    rt.set_defaults(func=cmd_route)
    sr.add_argument("--limit", type=int, default=None)
    sr.add_argument("--quiet", action="store_true")
    sr.add_argument("--out", default=None)
    sr.set_defaults(func=cmd_scene_read)

    ls = sub.add_parser("list", help="list datasets and retrievers")
    ls.set_defaults(func=cmd_list)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
