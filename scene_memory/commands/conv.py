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

    examples = load_limited(args.dataset, args.limit)
    ids_file = getattr(args, "ids_file", None)
    if ids_file:
        import json as json_module
        from pathlib import Path
        try:
            wanted_ids = set(json_module.loads(Path(ids_file).read_text(encoding="utf-8")))
        except (OSError, json_module.JSONDecodeError) as err:
            raise SystemExit(f"scene-query-conv: cannot read --ids-file {ids_file}: {err}") from err
        examples = [example for example in examples if example.id in wanted_ids]
        missing = wanted_ids - {example.id for example in examples}
        if missing:
            raise SystemExit(f"scene-query-conv: --ids-file has {len(missing)} ids "
                             f"absent from {args.dataset} (e.g. {sorted(missing)[:3]})")
    client = make_client(args.resolver_model)
    select_client = make_client(args.select_model) if args.select_model else None
    print(f"scene-query-conv: dataset={args.dataset} n={len(examples)} k={args.k} "
          f"extractor={client.name} select={select_client.name if select_client else 'heuristic'}")
    print("  extracting per-session facts (cached, first run is slow)...\n")
    assistant_version = None if args.assistant_version == "none" else args.assistant_version
    workers = getattr(args, "workers", 1)
    rows_out = getattr(args, "rows_out", None)
    if workers > 1 or rows_out:
        # Caminho paralelo/rows: mesmo scoring (conv_row_pair), clientes por
        # worker. O caminho sequencial congelado abaixo fica intocado.
        from dataclasses import asdict as as_dict
        from ..eval.sq_conv import eval_scene_query_conv_rows
        select_factory = ((lambda: make_client(args.select_model))
                         if args.select_model else None)
        scene_result, top_result, rows = eval_scene_query_conv_rows(
            examples, lambda: make_client(args.resolver_model),
            retriever_name=args.retriever, k=args.k, version=args.version,
            extract_passes=args.extract_passes,
            assistant_version=assistant_version,
            merge_sim=args.merge_sim if args.merge_sim >= 0 else None,
            select_factory=select_factory, prev_aware=args.prev_aware,
            yesno=args.yesno, strict_select=args.strict_select,
            workers=workers, progress=not args.quiet)
        if rows_out:
            scene_dict = as_dict(scene_result)
            dump_json(rows_out, {"obj_acc": scene_dict["obj_acc"],
                                 "obj_acc_abs": scene_dict["obj_acc_abs"],
                                 "abstain": scene_dict["abstain"],
                                 "session_acc": scene_dict["session_acc"],
                                 "by_kind": scene_dict["by_kind"],
                                 "rows": rows})
    else:
        scene_result, top_result = eval_scene_query_conv(examples, client, retriever_name=args.retriever,
                                                         k=args.k, version=args.version,
                                                         extract_passes=args.extract_passes,
                                                         assistant_version=assistant_version,
                                                         merge_sim=args.merge_sim if args.merge_sim >= 0 else None,
                                                         select_client=select_client,
                                                         prev_aware=args.prev_aware,
                                                         yesno=args.yesno,
                                                         strict_select=args.strict_select,
                                                         progress=not args.quiet)
    print()
    for result in (top_result, scene_result):
        count_stats = result.by_kind.get("count", {})
        value_stats = result.by_kind.get("value", {})
        print(f"  {result.method:12s} session={result.session_acc:.3f} obj={result.obj_acc:.3f} "
              f"obj_abs={result.obj_acc_abs:.3f} "
              f"abstain={result.abstain:.3f} | count(n={count_stats.get('n',0)}) sess={count_stats.get('session',0):.3f} "
              f"obj={count_stats.get('obj',0):.3f} | value(n={value_stats.get('n',0)}) sess={value_stats.get('session',0):.3f} "
              f"obj={value_stats.get('obj',0):.3f} obj_abs={value_stats.get('obj_abs',0):.3f}")
    # printed top_result first, but the JSON records [scene_result, top_result] — frozen order
    dump_json(args.out, [asdict(scene_result), asdict(top_result)])


def cmd_slot_read(args):
    """Micro-reader over the winning slot's merged pool (Frente 1)."""
    from ..eval.scene_query import eval_slot_reader
    from ..reader.clients import make_client

    examples = load_limited(args.dataset, args.limit)
    extract_client = make_client(args.resolver_model)
    select_client = make_client(args.select_model)
    read_client = make_client(args.reader_model)
    bump_num_predict(read_client, SLOT_READER_MIN_PREDICT)
    print(f"slot-read: dataset={args.dataset} n={len(examples)} k={args.k} "
          f"extractor={extract_client.name} reader={read_client.name} "
          f"strict={not args.no_strict}\n")
    result = eval_slot_reader(examples, extract_client, select_client, read_client,
                              retriever_name=args.retriever, k=args.k,
                              version=args.version, strict=not args.no_strict,
                              progress=not args.quiet)
    count_stats = result.by_kind.get("count", {})
    value_stats = result.by_kind.get("value", {})
    print(f"\n  slot-reader acc={result.acc:.3f} acc_abs={result.acc_abs:.3f} "
          f"abstain={result.abstain:.3f} | count(n={count_stats.get('n',0)})={count_stats.get('acc',0):.3f} "
          f"value(n={value_stats.get('n',0)})={value_stats.get('acc',0):.3f} | ~{result.avg_words:.0f} palavras/slot")
    dump_json(args.out, asdict(result))


def cmd_narrow(args):
    """Scene-guided session narrowing (Frente 2)."""
    from ..eval.scene_query import eval_scene_narrow
    from ..reader.clients import make_client

    examples = load_limited(args.dataset, args.limit)
    extract_client = make_client(args.resolver_model)
    select_client = make_client(args.select_model)
    print(f"narrow: dataset={args.dataset} n={len(examples)} k={args.k} "
          f"extractor={extract_client.name}\n")
    result = eval_scene_narrow(examples, extract_client, select_client,
                               retriever_name=args.retriever, k=args.k,
                               version=args.version, union_top1=args.union_top1,
                               progress=not args.quiet)
    print(f"\n  scene-narrow recall={result.recall:.3f} (top-{args.k}={result.base_recall_k:.3f}) "
          f"| {result.avg_sessions:.2f} sessoes/pergunta (de {args.k})")
    dump_json(args.out, asdict(result))


def cmd_route(args):
    """Escada roteada por tipo de pergunta (contagem->estrutural, resto->scene-reader)."""
    from ..eval.scene_query import eval_routed
    from ..reader.clients import make_client

    examples = load_limited(args.dataset, args.limit)
    extract_client = make_client(args.resolver_model)
    select_client = make_client(args.select_model)
    read_client = make_client(args.reader_model)
    bump_num_predict(read_client, READER_MIN_PREDICT)
    print(f"route: dataset={args.dataset} n={len(examples)} k={args.k}\n")
    result = eval_routed(examples, extract_client, select_client, read_client,
                         retriever_name=args.retriever, k=args.k,
                         version=args.version, progress=not args.quiet)
    count_stats = result.by_kind.get("count", {})
    value_stats = result.by_kind.get("value", {})
    print(f"\n  routed-ladder acc={result.acc:.3f} | count(n={count_stats.get('n',0)})={count_stats.get('acc',0):.3f} "
          f"[estrutural] value(n={value_stats.get('n',0)})={value_stats.get('acc',0):.3f} [scene-reader]")
    dump_json(args.out, asdict(result))


def add_scene_query_conv_parser(sub) -> None:
    conv_parser = sub.add_parser("scene-query-conv", help="conversational scene-query (LongMemEval, reader-free)")
    conv_parser.add_argument("--dataset", default="lme_ku_s")
    conv_parser.add_argument("--retriever", default="bm25")
    conv_parser.add_argument("--resolver-model", default="ollama:qwen2.5-coder:14b")
    conv_parser.add_argument("--k", type=int, default=5)
    conv_parser.add_argument("--version", default="v2", choices=["v1", "v2", "v3", "v4"], help="extractor prompt")
    conv_parser.add_argument("--merge-sim", type=float, default=0.5,
                    help="query-time sibling-slot merge threshold (Jaccard); <0 disables")
    conv_parser.add_argument("--prev-aware", action="store_true",
                    help="previous-state questions get the superseded value (forgetting-aware)")
    conv_parser.add_argument("--yesno", action="store_true",
                    help="EXPLORATORY: derive yes/no answers from resolved-slot polarity")
    conv_parser.add_argument("--strict-select", action="store_true",
                    help="honor the selector's -1 as abstention (no fallback)")
    conv_parser.add_argument("--extract-passes", type=int, default=1,
                    help="extração em N passadas com união de triplas (anti-variância)")
    conv_parser.add_argument("--assistant-version", default="a1", choices=["a1", "none"],
                    help="composição por falante (§3c): extrator de fatos do ASSISTENTE "
                         "unido ao cache do usuário sob portão de endereçamento "
                         "(you/your/assistant); 'none' desliga")
    conv_parser.add_argument("--select-model", default=None,
                    help="LLM for query->slot selection (e.g. ollama:gemma4:12b); default heuristic")
    conv_parser.add_argument("--limit", type=int, default=None)
    conv_parser.add_argument("--ids-file", default=None,
                             help="JSON com lista de ids: roda só esse subset (ordem do dataset)")
    conv_parser.add_argument("--workers", type=int, default=1,
                             help="perguntas em paralelo contra o Ollama (enabler neutro: mesmo scoring)")
    conv_parser.add_argument("--rows-out", default=None,
                             help="grava rows por id (formato dos evals pareados)")
    conv_parser.add_argument("--quiet", action="store_true")
    conv_parser.add_argument("--out", default=None)
    conv_parser.set_defaults(func=cmd_scene_query_conv)


def add_slot_read_parser(sub) -> None:
    slot_read_parser = sub.add_parser("slot-read", help="micro-leitor sobre o pool do slot vencedor")
    slot_read_parser.add_argument("--dataset", default="lme_ku_s")
    slot_read_parser.add_argument("--retriever", default="bm25")
    slot_read_parser.add_argument("--k", type=int, default=5)
    slot_read_parser.add_argument("--resolver-model", default="ollama:gemma4:12b")
    slot_read_parser.add_argument("--select-model", default="ollama:gemma4:12b")
    slot_read_parser.add_argument("--reader-model", default="ollama:gemma4:12b")
    slot_read_parser.add_argument("--version", default="v4", choices=["v1", "v2", "v3", "v4"])
    slot_read_parser.add_argument("--no-strict", action="store_true",
                    help="disable calibrated abstention (fallback on -1)")
    slot_read_parser.add_argument("--limit", type=int, default=0)
    slot_read_parser.add_argument("--quiet", action="store_true")
    slot_read_parser.add_argument("--out", default="")
    slot_read_parser.set_defaults(func=cmd_slot_read)


def add_narrow_parser(sub) -> None:
    narrow_parser = sub.add_parser("narrow", help="funil: sessoes-evidencia do pool do slot")
    narrow_parser.add_argument("--dataset", default="lme_ku_s")
    narrow_parser.add_argument("--retriever", default="bm25")
    narrow_parser.add_argument("--k", type=int, default=5)
    narrow_parser.add_argument("--resolver-model", default="ollama:gemma4:12b")
    narrow_parser.add_argument("--select-model", default="ollama:gemma4:12b")
    narrow_parser.add_argument("--version", default="v4", choices=["v1", "v2", "v3", "v4"])
    narrow_parser.add_argument("--union-top1", action="store_true",
                    help="funil hibrido: sessoes do pool + top-1 do BM25")
    narrow_parser.add_argument("--limit", type=int, default=0)
    narrow_parser.add_argument("--quiet", action="store_true")
    narrow_parser.add_argument("--out", default="")
    narrow_parser.set_defaults(func=cmd_narrow)


def add_route_parser(sub) -> None:
    route_parser = sub.add_parser("route", help="escada roteada: contagem->estrutural, resto->scene-reader")
    route_parser.add_argument("--dataset", default="lme_ku_s")
    route_parser.add_argument("--retriever", default="bm25")
    route_parser.add_argument("--k", type=int, default=5)
    route_parser.add_argument("--resolver-model", default="ollama:gemma4:12b")
    route_parser.add_argument("--select-model", default="ollama:gemma4:12b")
    route_parser.add_argument("--reader-model", default="ollama:gemma4:12b")
    route_parser.add_argument("--version", default="v4", choices=["v1", "v2", "v3", "v4"])
    route_parser.add_argument("--limit", type=int, default=0)
    route_parser.add_argument("--quiet", action="store_true")
    route_parser.add_argument("--out", default="")
    route_parser.set_defaults(func=cmd_route)
