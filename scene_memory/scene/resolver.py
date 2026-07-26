"""Entity resolution — the gating risk (spec §4.1, §9).

STAGE 0 placeholder: a deliberately dumb heuristic that treats capitalized
tokens and a few known relation cues as "entities". It exists so the scene
retriever has something to run and so we can *measure entity-resolution
accuracy in isolation* (experiment E1b) before trusting any scene result.

This is NOT the real resolver. The real one (embedding + LLM adjudication over
the store) is Stage 1. Do not read scene-retrieval numbers as meaningful until
this is replaced and E1b clears its floor.
"""
from __future__ import annotations

import re

_PROPER = re.compile(r"\b([A-ZÀ-Þ][\wà-þ]+)\b")


def entities(text: str) -> set[str]:
    """Naive entity set: capitalized words (proper nouns), lowercased."""
    return {match.group(1).lower() for match in _PROPER.finditer(text)}
