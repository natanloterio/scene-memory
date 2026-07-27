"""`ingest` subcommand: text->memory extraction as a first-class entrypoint.

The extraction pipeline (scene.session_facts) grew as eval-harness plumbing;
`ingest` exposes it directly: read sessions from a JSON file, extract facts
with the configured model, cache them (frozen name scheme) and optionally dump
the triples. The extraction behavior itself is untouched — same prompts, same
cache files.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..types import MemoryUnit
from ._common import dump_json


def _load_sessions(path: str) -> list[MemoryUnit]:
    """Validate-at-boundary: a malformed sessions file must fail HERE with the
    offending entry named, not as garbage units deep in the extraction."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as err:
        raise SystemExit(f"ingest: cannot read sessions file {path}: {err}") from err
    if not isinstance(raw, list):
        raise SystemExit(f"ingest: {path} must be a JSON list of sessions")
    units = []
    for index, session in enumerate(raw):
        if not isinstance(session, dict) or not session.get("id") or not session.get("text"):
            raise SystemExit(f"ingest: session #{index} needs non-empty "
                             f"'id' and 'text' fields")
        units.append(MemoryUnit(id=str(session["id"]), text=str(session["text"]),
                                session_id=str(session.get("session_id", "")),
                                ts=int(session.get("ts", index)),
                                speaker=str(session.get("speaker", "user"))))
    return units


def cmd_ingest(args: argparse.Namespace) -> None:
    """Extract session facts from a JSON file into the (configurable) cache."""
    from ..reader import clients
    from ..scene.session_facts import extract_session_facts

    units = _load_sessions(args.input)
    client = clients.make_client(args.model)
    cache_key = args.cache_key or Path(args.input).stem
    facts = extract_session_facts(units, client, cache_key=cache_key,
                                  version=args.version, passes=args.passes,
                                  progress=not args.quiet,
                                  cache_dir=args.cache_dir)
    fact_count = sum(len(triples) for triples in facts.values())
    print(f"ingest: {len(units)} sessões -> {fact_count} fatos "
          f"(cache_key={cache_key}, version={args.version})")
    dump_json(args.out, {unit_id: [list(triple) for triple in triples]
                         for unit_id, triples in facts.items()})


def add_ingest_parser(sub) -> None:
    ingest_parser = sub.add_parser(
        "ingest", help="text->memory: extract session facts into the cache")
    ingest_parser.add_argument("--input", required=True,
                               help="JSON list of sessions [{id, text, ts?, session_id?, speaker?}]")
    ingest_parser.add_argument("--model", default="ollama:gemma4:12b",
                               help="extraction model (client spec)")
    ingest_parser.add_argument("--version", default="v4",
                               choices=["v1", "v2", "v3", "v4", "a1"])
    ingest_parser.add_argument("--passes", type=int, default=1,
                               help="extração em N passadas com união de triplas")
    ingest_parser.add_argument("--cache-key", default=None,
                               help="default: nome do arquivo de --input")
    ingest_parser.add_argument("--cache-dir", default=None,
                               help="default: data/session_facts do repo")
    ingest_parser.add_argument("--quiet", action="store_true")
    ingest_parser.add_argument("--out", default=None)
    ingest_parser.set_defaults(func=cmd_ingest)
