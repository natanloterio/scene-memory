"""Conversational (LongMemEval) subcommands: scene-query-conv, slot-read,
narrow and route.

All four share the same skeleton — load+limit, make clients, print header,
eval, print result, dump json — but the headers/result lines are frozen CLI
output and stay literal per handler. Defaults that look inconsistent are
contract: --limit default=None (conv) vs 0 (slot-read/narrow/route), --out
default=None vs "", extractor version v2 (conv) vs v4 (the rest).
"""
from __future__ import annotations

import argparse
from dataclasses import asdict

from ._common import (
    READER_MIN_PREDICT,
    SLOT_READER_MIN_PREDICT,
    bump_num_predict,
    dump_json,
    load_limited,
)


def cmd_scene_query_conv(args: argparse.Namespace) -> None:
    """Conversational scene-query on LongMemEval: retrieve -> extract per-session
    facts -> resolve query to a slot -> slot.current. Reader-free, judge-free."""
    from ..eval.scene_query import eval_scene_query_conv
    from ..reader.clients import make_client

    exs = load_limited(args.dataset, args.limit)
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
              f"abstain={r.abstain:.3f} | count(n={count_stats.get('n',0)}) sess={count_stats.get('session',0):.3f} "
              f"obj={count_stats.get('obj',0):.3f} | value(n={value_stats.get('n',0)}) sess={value_stats.get('session',0):.3f} "
              f"obj={value_stats.get('obj',0):.3f} obj_abs={value_stats.get('obj_abs',0):.3f}")
    # printed top_r first, but the JSON records [scene_r, top_r] — frozen order
    dump_json(args.out, [asdict(scene_r), asdict(top_r)])


def cmd_slot_read(args):
    """Micro-reader over the winning slot's merged pool (Frente 1)."""
    from ..eval.scene_query import eval_slot_reader
    from ..reader.clients import make_client

    exs = load_limited(args.dataset, args.limit)
    extract_client = make_client(args.resolver_model)
    select_client = make_client(args.select_model)
    read_client = make_client(args.reader_model)
    bump_num_predict(read_client, SLOT_READER_MIN_PREDICT)
    print(f"slot-read: dataset={args.dataset} n={len(exs)} k={args.k} "
          f"extractor={extract_client.name} reader={read_client.name} "
          f"strict={not args.no_strict}\n")
    r = eval_slot_reader(exs, extract_client, select_client, read_client,
                         retriever_name=args.retriever, k=args.k,
                         version=args.version, strict=not args.no_strict,
                         progress=not args.quiet)
    count_stats = r.by_kind.get("count", {})
    value_stats = r.by_kind.get("value", {})
    print(f"\n  slot-reader acc={r.acc:.3f} acc_abs={r.acc_abs:.3f} "
          f"abstain={r.abstain:.3f} | count(n={count_stats.get('n',0)})={count_stats.get('acc',0):.3f} "
          f"value(n={value_stats.get('n',0)})={value_stats.get('acc',0):.3f} | ~{r.avg_words:.0f} palavras/slot")
    dump_json(args.out, asdict(r))


def cmd_narrow(args):
    """Scene-guided session narrowing (Frente 2)."""
    from ..eval.scene_query import eval_scene_narrow
    from ..reader.clients import make_client

    exs = load_limited(args.dataset, args.limit)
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
    dump_json(args.out, asdict(r))


def cmd_route(args):
    """Escada roteada por tipo de pergunta (contagem->estrutural, resto->scene-reader)."""
    from ..eval.scene_query import eval_routed
    from ..reader.clients import make_client

    exs = load_limited(args.dataset, args.limit)
    extract_client = make_client(args.resolver_model)
    select_client = make_client(args.select_model)
    read_client = make_client(args.reader_model)
    bump_num_predict(read_client, READER_MIN_PREDICT)
    print(f"route: dataset={args.dataset} n={len(exs)} k={args.k}\n")
    r = eval_routed(exs, extract_client, select_client, read_client,
                    retriever_name=args.retriever, k=args.k,
                    version=args.version, progress=not args.quiet)
    count_stats = r.by_kind.get("count", {})
    value_stats = r.by_kind.get("value", {})
    print(f"\n  routed-ladder acc={r.acc:.3f} | count(n={count_stats.get('n',0)})={count_stats.get('acc',0):.3f} "
          f"[estrutural] value(n={value_stats.get('n',0)})={value_stats.get('acc',0):.3f} [scene-reader]")
    dump_json(args.out, asdict(r))


def add_scene_query_conv_parser(sub) -> None:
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


def add_slot_read_parser(sub) -> None:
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


def add_narrow_parser(sub) -> None:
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


def add_route_parser(sub) -> None:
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
