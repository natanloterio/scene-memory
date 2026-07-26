"""Shared tokenizer. One place, so every retriever compares apples to apples."""
from __future__ import annotations

import re

_TOKEN = re.compile(r"\w+", re.UNICODE)

# tiny PT/EN stopword set — enough to stop function words from dominating overlap
_STOP = {
    "a", "o", "os", "as", "de", "da", "do", "das", "dos", "e", "em", "um", "uma",
    "que", "com", "no", "na", "nos", "nas", "para", "por", "se", "eu", "meu", "minha",
    "the", "of", "to", "in", "is", "and", "my", "i", "you", "it",
}


def tokenize(text: str, drop_stop: bool = True) -> list[str]:
    tokens = _TOKEN.findall(text.lower())
    if drop_stop:
        tokens = [token for token in tokens if token not in _STOP]
    return tokens
