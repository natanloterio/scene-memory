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
# "has/have/had" added in the haystack cycle: the extractor emits "has author"
# and "author of" for byte-identical sentences read in different batches, and
# the auxiliary was the single most common slot-splitting token (§palheiros).
_STOP = {
    "is", "was", "were", "are", "be", "been", "being", "the", "a", "an", "of",
    "in", "to", "for", "by", "with", "at", "on", "and", "or", "as", "that",
    "which", "who", "where", "s", "current", "name", "has", "have", "had",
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
    normalized = subject.strip().lower()
    normalized = re.sub(r"^(the|a|an)\s+", "", normalized)
    if normalized in _FIRST_PERSON:
        return "user"
    return normalized


def canon_relation(relation: str) -> frozenset[str]:
    tokens = [token for token in _TOK.findall(relation.lower()) if token not in _STOP]
    return frozenset(tokens)


def slot_key(subject: str, relation: str) -> str:
    relation_key = "+".join(sorted(canon_relation(relation)))
    return f"{canon_subject(subject)}|{relation_key}"


# The extractor sometimes swallows the whole predicate into the subject and
# leaves a vacuous relation: ("the head coach of X", "is", value). That splits
# the slot away from its sibling ("x", "head coach", …) AND leaves the slot
# with zero relation signal at query time — the two dominant haystack failure
# modes measured in the 262k autopsy. Both templates below only fire when the
# relation is ALREADY vacuous, so real subjects like "university of chile"
# (with a contentful relation) are never rewritten.
_NOMINAL_OF = re.compile(r"^(?:the\s+)?(?P<predicate>.+?)\s+of\s+(?:the\s+)?(?P<entity>.+)$")
_NOMINAL_WHERE = re.compile(
    r"^(?:the\s+)?(?P<noun>.+?)\s+where\s+(?P<entity>.+?)\s+(?:was|is|were|are)\s+"
    r"(?P<predicate>.+)$")


# bounded rewrite depth: "the name of the current head of X" needs two steps
# (the first yields relation "name", itself vacuous); anything deeper is noise
_DENOMINALIZE_MAX_STEPS = 3


def denominalize(subject: str, relation: str) -> tuple[str, str]:
    """Undo predicate-swallowed-into-subject extractions.

    ("the head coach of san francisco giants", "is") ->
    ("san francisco giants", "head coach"). Iterates while the relation stays
    vacuous ("the name of the current head of X" -> "name" -> "current head").
    Identity when the relation already carries content tokens."""
    for _step in range(_DENOMINALIZE_MAX_STEPS):
        if canon_relation(relation):
            return subject, relation
        nominal_of = _NOMINAL_OF.match(subject.strip())
        if nominal_of:
            subject, relation = nominal_of.group("entity"), nominal_of.group("predicate")
            continue
        nominal_where = _NOMINAL_WHERE.match(subject.strip())
        if nominal_where:
            subject = nominal_where.group("entity")
            relation = f"{nominal_where.group('predicate')} {nominal_where.group('noun')}"
            continue
        break
    return subject, relation
