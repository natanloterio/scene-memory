"""Canonicalization of extracted (subject, relation) — the fix for the 47%.

The naive LLM resolver keyed slots on the exact relation string, so
"is associated with the sport of" and "associated with the sport of" landed in
different slots and conflicts weren't grouped. Here the relation collapses to
its set of CONTENT tokens (copulas/prepositions/articles dropped), so paraphrase
variants map to the same slot without needing an embedding model.
"""
from __future__ import annotations

import re

# function words that carry no slot identity (copulas, prepositions, articles…)
_STOP = {
    "is", "was", "were", "are", "be", "been", "being", "the", "a", "an", "of",
    "in", "to", "for", "by", "with", "at", "on", "and", "or", "as", "that",
    "which", "who", "where", "s", "current", "name",
}
# split on underscores/hyphens too: the LLM emits relations like
# "personal_best_time" / "daily-commitment", and \w+ would keep them as ONE
# opaque token that matches nothing. [^\W_]+ keeps unicode letters/digits but
# breaks on "_" and "-", so "personal_best_time" -> {personal, best, time}.
_TOK = re.compile(r"[^\W_]+", re.UNICODE)


# first-person references collapse to a single speaker identity ("user"), so a
# fact the user states ("I've tried four…") and a question the user asks about
# themselves ("how many have I…") land on the same subject.
_FIRST_PERSON = {"i", "me", "my", "mine", "myself", "we", "us", "our", "ours"}


def canon_subject(subject: str) -> str:
    s = subject.strip().lower()
    s = re.sub(r"^(the|a|an)\s+", "", s)
    if s in _FIRST_PERSON:
        return "user"
    return s


def canon_relation(relation: str) -> frozenset[str]:
    toks = [t for t in _TOK.findall(relation.lower()) if t not in _STOP]
    return frozenset(toks)


def slot_key(subject: str, relation: str) -> str:
    rel = "+".join(sorted(canon_relation(relation)))
    return f"{canon_subject(subject)}|{rel}"
