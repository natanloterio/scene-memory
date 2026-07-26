"""`scene-read` subcommand: small LLM reads the COMPRESSED scene (Stage 2i).

The parser args were historically split across two spots in cli.py; the
builder consolidates them keeping the original relative order (dataset,
retriever, resolver-model, reader-model, k, version, limit, quiet, out) so
`scene-read --help` prints identically.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict

from ._common import READER_MIN_PREDICT, bump_num_predict, dump_json, load_limited


def cmd_scene_read(args: argparse.Namespace) -> None:
    """Scene-reader: a small LLM reads the COMPRESSED scene and answers."""
    from ..eval.scene_query import eval_scene_reader
    from ..reader.clients import make_client

    exs = load_limited(args.dataset, args.limit)
    extract_client = make_client(args.resolver_model)
    read_client = make_client(args.reader_model)
    bump_num_predict(read_client, READER_MIN_PREDICT)
    print(f"scene-read: dataset={args.dataset} n={len(exs)} k={args.k} "
          f"extractor={extract_client.name} reader={read_client.name}\n")
    r = eval_scene_reader(exs, extract_client, read_client, retriever_name=args.retriever,
                          k=args.k, version=args.version, progress=not args.quiet)
    count_stats = r.by_kind.get("count", {})
    value_stats = r.by_kind.get("value", {})
    print(f"\n  scene-reader acc={r.acc:.3f}  | count(n={count_stats.get('n',0)})={count_stats.get('acc',0):.3f} "
          f"value(n={value_stats.get('n',0)})={value_stats.get('acc',0):.3f}  | ~{r.avg_words:.0f} palavras/cena")
    dump_json(args.out, asdict(r))


def add_scene_read_parser(sub) -> None:
    sr = sub.add_parser("scene-read", help="scene-reader: LLM reads the compressed scene (Stage 2i)")
    sr.add_argument("--dataset", default="lme_ku_s")
    sr.add_argument("--retriever", default="bm25")
    sr.add_argument("--resolver-model", default="ollama:gemma4:12b", help="extraction model")
    sr.add_argument("--reader-model", default="ollama:gemma4:12b", help="scene-reader model")
    sr.add_argument("--k", type=int, default=5)
    sr.add_argument("--version", default="v2", choices=["v1", "v2", "v3", "v4"])
    sr.add_argument("--limit", type=int, default=None)
    sr.add_argument("--quiet", action="store_true")
    sr.add_argument("--out", default=None)
    sr.set_defaults(func=cmd_scene_read)
