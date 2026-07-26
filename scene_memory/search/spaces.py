"""Search spaces: each item is a Candidate config (a dict)."""
from __future__ import annotations

import itertools

# grid over the two on-thesis knobs (warmth/recency and entity boost) x lexical
GRID = [
    {"lexical": lexical, "w_r": w_r, "w_e": w_e}
    for lexical, w_r, w_e in itertools.product(
        ["bm25", "grep"],
        [0.0, 0.5, 1.0, 2.0, 4.0, 8.0],
        [0.0, 0.5, 1.0],
    )
]

# the baseline point in the same space (plain lexical, no added terms)
BASELINE = {"lexical": "bm25", "w_r": 0.0, "w_e": 0.0}


def get(name: str) -> list[dict]:
    if name == "grid":
        return list(GRID)
    raise KeyError(f"unknown space {name!r}")
