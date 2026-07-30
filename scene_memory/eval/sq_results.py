"""Result dataclasses for the scene-query eval family.

Pure data, zero logic. The field comments record the semantics of PUBLISHED
metrics — moved verbatim from scene_query.py (which reexports every name).
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SQResult:
    method: str
    n: int
    overall: float          # accuracy: returned fact contains gold
    abstain: float          # fraction with no slot / no retrieval
    by_category: dict       # cat -> {"acc":.., "abstain":.., "n":..}


@dataclass
class ConvResult:
    method: str
    n: int
    session_acc: float      # returned session contains gold
    obj_acc: float          # extracted current OBJECT matches gold (stricter)
    obj_acc_abs: float      # obj_acc, but a correct abstain (gold says "not
                            # enough info") counts as a hit — side column
    abstain: float
    by_kind: dict           # "count"/"value" -> {"session":.., "obj":.., "abstain":.., "n":..}


@dataclass
class SlotReaderResult:
    method: str
    n: int
    acc: float              # relaxed match of the GENERATED answer vs gold
    acc_abs: float          # + a correct "unknown" on a gold-abstain question
    abstain: float          # no slot selected, or reader said "unknown"
    by_kind: dict
    avg_words: float        # pool words handed to the micro-reader


@dataclass
class NarrowResult:
    method: str
    n: int
    recall: float           # gold contained in SOME returned session
    avg_sessions: float     # how many sessions the funnel returns
    base_recall_k: float    # recall of the full top-k it narrowed from
    by_kind: dict


@dataclass
class RouteResult:
    method: str
    n: int
    acc: float              # mixed basis: structural obj_match / reader relaxed
    by_kind: dict           # count -> structural, value -> scene-reader


@dataclass
class ReaderResult:
    method: str
    n: int
    acc: float
    by_kind: dict           # count/value -> {"acc":.., "n":..}
    avg_words: float        # scene size handed to the reader
    retriever: str = ""     # which retriever built the scene (H1 confound)
    per_example: list = field(default_factory=list)   # id/category/hit per question
    n_unscoreable: int = 0  # gold a substring matcher cannot score
    acc_scoreable: float = 0.0   # accuracy over the scoreable subset only
