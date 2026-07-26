"""Scene-query evaluation — does indexing INTO the scene return the CURRENT fact?

Judge-free AND reader-free. For each query we resolve a slot and check whether
the slot's CURRENT unit contains the gold answer (substring). This isolates the
memory substrate: no reader to disambiguate, no top-k ordering — the index
itself must return the up-to-date value.

Head-to-head, on the SAME judge-free basis ("does the single returned fact
contain gold?"):
  - retrieve-top1  : highest-lexical-overlap fact (BM25/grep). On a conflict
                     slot the stale and current facts both match lexically.
  - scene-query    : slot.current — validity resolved structurally.
  - scene+fallback : scene-query, falling back to top-1 when the scene abstains
                     (the practical hybrid).

The conflict subset is the whole point: if scene-query >> top1 there, structural
validity beats lexical ranking at returning what is CURRENTLY true.
"""
# This module is now a facade: the implementation was split into sq_shared /
# sq_results / sq_slot / sq_conv / sq_reader / sq_route. Every name the
# original module exposed (including underscore helpers and transitively
# imported symbols) is reexported here so tests, the CLI and any external
# consumer keep importing from scene_memory.eval.scene_query unchanged.
from __future__ import annotations

import re  # noqa: F401  (was a module attribute of the original)
from dataclasses import dataclass  # noqa: F401

from ..retrieve.base import make as make_retriever  # noqa: F401
from ..scene.answer import answer_from_scene  # noqa: F401
from ..scene.query import (  # noqa: F401
    resolve_query_heuristic,
    resolve_query_llm,
    resolve_query_llm_select,
    resolve_query_merged,
)
from ..scene.scene import Scene  # noqa: F401
from ..scene.session_facts import extract_session_facts  # noqa: F401
from ..types import Example, MemoryUnit  # noqa: F401
from .e2e import obj_match, substring_match, substring_match_relaxed  # noqa: F401
from .sq_conv import eval_scene_query_conv  # noqa: F401
from .sq_reader import eval_scene_reader, eval_slot_reader  # noqa: F401
from .sq_results import (  # noqa: F401
    ConvResult,
    NarrowResult,
    ReaderResult,
    RouteResult,
    SlotReaderResult,
    SQResult,
)
from .sq_route import eval_routed, eval_scene_narrow  # noqa: F401
from .sq_shared import (  # noqa: F401
    _ABSTAIN_GOLD,
    _AGG,
    _NEG_OBJ,
    _WH_Q,
    _YESNO_Q,
    _contains,
    _kind,
    _scene_for,
    derive_yesno,
    gold_wants_abstain,
)
from .sq_slot import _aggregate, eval_retrieve_top1, eval_scene_query  # noqa: F401

__all__ = [
    "SQResult", "ConvResult", "SlotReaderResult", "NarrowResult",
    "RouteResult", "ReaderResult",
    "gold_wants_abstain", "derive_yesno",
    "eval_scene_query", "eval_scene_query_conv", "eval_slot_reader",
    "eval_scene_narrow", "eval_routed", "eval_scene_reader",
    "eval_retrieve_top1",
]
