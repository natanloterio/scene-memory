"""CLI: run retrieval-recall over a dataset for one or more retrievers.

    python -m scene_memory.cli run --dataset probe --retriever bm25 grep vector scene_stub
    python -m scene_memory.cli list
"""
from __future__ import annotations

import argparse

from . import datasets, retrieve
from .commands import (
    add_e2e_parser,
    add_ingest_parser,
    add_narrow_parser,
    add_route_parser,
    add_run_parser,
    add_scene_query_conv_parser,
    add_scene_query_parser,
    add_scene_read_parser,
    add_search_parser,
    add_slot_read_parser,
)


def cmd_list(_: argparse.Namespace) -> None:
    print("datasets: ", ", ".join(datasets.available()))
    print("retrievers:", ", ".join(retrieve.available()))


def main() -> None:
    parser = argparse.ArgumentParser(prog="scene_memory")
    subparsers = parser.add_subparsers(required=True)

    # Registration order is frozen: the top-level --help lists subcommands in
    # add_parser order, and the published docs quote that listing.
    add_run_parser(subparsers)
    add_search_parser(subparsers)
    add_e2e_parser(subparsers)
    add_scene_query_parser(subparsers)
    add_scene_query_conv_parser(subparsers)
    add_scene_read_parser(subparsers)
    add_slot_read_parser(subparsers)
    add_narrow_parser(subparsers)
    add_route_parser(subparsers)
    add_ingest_parser(subparsers)   # novo no fim: a ordem acima é congelada

    list_parser = subparsers.add_parser("list", help="list datasets and retrievers")
    list_parser.set_defaults(func=cmd_list)

    args = parser.parse_args()
    args.func(args)


# Facade: handlers moved to scene_memory.commands, but any external script
# importing them from scene_memory.cli keeps working.
from .commands import (  # noqa: E402, F401
    _fmt,
    _print_table,
    cmd_e2e,
    cmd_ingest,
    cmd_narrow,
    cmd_route,
    cmd_run,
    cmd_scene_query,
    cmd_scene_query_conv,
    cmd_scene_read,
    cmd_search,
    cmd_slot_read,
)

if __name__ == "__main__":
    main()
