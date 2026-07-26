"""Shared plumbing for CLI command handlers.

Deduplicates the pattern repeated across handlers ("load dataset -> limit ->
make clients -> eval -> dump json") WITHOUT touching the printed strings: the
headers and result lines differ per command and are part of the frozen CLI
output, so they stay literal inside each handler.
"""
from __future__ import annotations

import json

from .. import datasets
from ..types import Example

# Minimum num_predict floors for reader clients. Measured: scene-reader needs
# ~64 tokens to finish an answer; the slot micro-reader pool is smaller and
# 48 suffices. Do NOT swap the floors between commands — numbers were
# published with these values.
READER_MIN_PREDICT = 64
SLOT_READER_MIN_PREDICT = 48


def load_limited(dataset: str, limit: int | None) -> list[Example]:
    """Load a dataset and apply the CLI --limit slice (falsy limit = all).

    Only for commands that slice examples up front (scene-query-conv,
    scene-read, slot-read, narrow, route). cmd_e2e deliberately does NOT
    slice: it passes limit through to evaluate_e2e so triple extraction
    still sees the full corpus.
    """
    examples = datasets.load(dataset)
    return examples[:limit] if limit else examples


def dump_json(out: str | None, payload, *, leading_newline: bool = True, default=None) -> None:
    """Write payload to `out` as JSON and confirm on stdout; no-op if out is falsy.

    Callers pass the payload already converted (asdict / [asdict(...)] / dict)
    so the exact JSON shape of each command is preserved. `search` is the one
    caller with leading_newline=False and default=str — its "wrote" line has
    no leading blank line and its in_sample result needs default=str to
    serialize; keep both quirks byte-identical.
    """
    if not out:
        return
    with open(out, "w", encoding="utf-8") as out_file:
        json.dump(payload, out_file, ensure_ascii=False, indent=2, default=default)
    print(f"\nwrote {out}" if leading_newline else f"wrote {out}")


def bump_num_predict(client, floor: int) -> None:
    """Raise the client's num_predict to at least `floor`.

    In-place mutation on purpose: configuring the client by attribute is the
    repo's idiom for Ollama clients (caches and connections live on the
    instance); rebuilding a copy would discard them.
    """
    client.num_predict = max(getattr(client, "num_predict", 0), floor)
