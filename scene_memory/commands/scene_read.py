"""`scene-read` subcommand: small LLM reads the COMPRESSED scene (Stage 2i).

The parser args were historically split across two spots in cli.py; the
builder consolidates them keeping the original relative order (dataset,
retriever, resolver-model, reader-model, k, version, limit, quiet, out) so
`scene-read --help` prints identically. Flags added after that consolidation
(`--extract-passes`, `--assistant-version`, `--gate-assistant`) are appended
just before `--limit`, so the original relative order still holds among the
args it describes.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict

from ._common import READER_MIN_PREDICT, bump_num_predict, dump_json, load_limited


def cmd_scene_read(args: argparse.Namespace) -> None:
    """Scene-reader: a small LLM reads the COMPRESSED scene and answers."""
    from ..eval.scene_query import eval_scene_reader
    from ..reader.clients import make_client

    examples = load_limited(args.dataset, args.limit)
    extract_client = make_client(args.resolver_model)
    read_client = make_client(args.reader_model)
    bump_num_predict(read_client, READER_MIN_PREDICT)
    # "none" must become the Python None: eval_scene_reader switches on
    # truthiness, so the string would turn the extractor ON. Same translation
    # scene-query-conv does.
    assistant_version = None if args.assistant_version == "none" else args.assistant_version
    print(f"scene-read: dataset={args.dataset} n={len(examples)} k={args.k} "
          f"extractor={extract_client.name} reader={read_client.name}\n")
    result = eval_scene_reader(examples, extract_client, read_client, retriever_name=args.retriever,
                               k=args.k, version=args.version,
                               extract_passes=args.extract_passes,
                               assistant_version=assistant_version,
                               gate_assistant=args.gate_assistant,
                               progress=not args.quiet)
    count_stats = result.by_kind.get("count", {})
    value_stats = result.by_kind.get("value", {})
    print(f"\n  scene-reader acc={result.acc:.3f}  | count(n={count_stats.get('n',0)})={count_stats.get('acc',0):.3f} "
          f"value(n={value_stats.get('n',0)})={value_stats.get('acc',0):.3f}  | ~{result.avg_words:.0f} palavras/cena")
    dump_json(args.out, asdict(result))


def add_scene_read_parser(sub) -> None:
    scene_read_parser = sub.add_parser("scene-read", help="scene-reader: LLM reads the compressed scene (Stage 2i)")
    scene_read_parser.add_argument("--dataset", default="lme_ku_s")
    scene_read_parser.add_argument("--retriever", default="bm25")
    scene_read_parser.add_argument("--resolver-model", default="ollama:gemma4:12b", help="extraction model")
    scene_read_parser.add_argument("--reader-model", default="ollama:gemma4:12b", help="scene-reader model")
    scene_read_parser.add_argument("--k", type=int, default=5)
    scene_read_parser.add_argument("--version", default="v2", choices=["v1", "v2", "v3", "v4"])
    scene_read_parser.add_argument("--extract-passes", type=int, default=1,
                                   help="extração em N passadas com união de triplas")
    # Default 'none' on purpose, unlike scene-query-conv's 'a1': this command is
    # H1's scene arm, and flipping its default would change what the published
    # comparison measures without anyone passing a flag.
    scene_read_parser.add_argument("--assistant-version", default="none", choices=["a1", "none"],
                                   help="composição por falante (§3c): extrator de fatos do "
                                        "ASSISTENTE unido ao cache do usuário; 'none' (padrão) "
                                        "desliga e preserva o braço medido de H1")
    scene_read_parser.add_argument("--gate-assistant", action="store_true",
                                   help="só compõe/renderiza fatos do assistente nas perguntas "
                                        "que o endereçam (you/your/assistant), como no conv")
    scene_read_parser.add_argument("--limit", type=int, default=None)
    scene_read_parser.add_argument("--quiet", action="store_true")
    scene_read_parser.add_argument("--out", default=None)
    scene_read_parser.set_defaults(func=cmd_scene_read)
