"""CLI command handlers, grouped by theme.

cli.py only assembles the parser; each cmd_* handler and its add_*_parser
builder live together here so a subcommand's flags and behavior are read in
one place. Heavy eval/reader imports stay function-local inside handlers so
`python -m scene_memory.cli list` starts fast.
"""
from .conv import (
    add_narrow_parser,
    add_route_parser,
    add_scene_query_conv_parser,
    add_slot_read_parser,
    cmd_narrow,
    cmd_route,
    cmd_scene_query_conv,
    cmd_slot_read,
)
from .e2e import add_e2e_parser, cmd_e2e
from .ingest import add_ingest_parser, cmd_ingest
from .run_search import (
    _fmt,
    _print_table,
    add_run_parser,
    add_search_parser,
    cmd_run,
    cmd_search,
)
from .scene_query import add_scene_query_parser, cmd_scene_query
from .scene_read import add_scene_read_parser, cmd_scene_read

__all__ = [
    "add_e2e_parser",
    "add_ingest_parser",
    "add_narrow_parser",
    "add_route_parser",
    "add_run_parser",
    "add_scene_query_conv_parser",
    "add_scene_query_parser",
    "add_scene_read_parser",
    "add_search_parser",
    "add_slot_read_parser",
    "cmd_e2e",
    "cmd_ingest",
    "cmd_narrow",
    "cmd_route",
    "cmd_run",
    "cmd_scene_query",
    "cmd_scene_query_conv",
    "cmd_scene_read",
    "cmd_search",
    "cmd_slot_read",
]
