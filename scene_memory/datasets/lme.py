"""LongMemEval (oracle) loader — REAL non-templated conversational data.

We focus on the `knowledge-update` category: the conflict/staleness questions,
where a fact is stated in one session and updated in a later one, and the gold
answer is the current value — expressed in natural dialogue, not templates.

units = sessions (turns concatenated), ts = session order (chronological).
gold_answer = the answer string (scored by substring match, judge-free).
category = "knowledge-update" (the conflict subset) vs "other".

This is the test the templated `slot_key` heuristic cannot do — there is no
"N. subject relation of object" structure to cut on.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..types import Example, MemoryUnit
from .base import register

_DIR = Path(__file__).resolve().parents[2] / "data" / "lme_raw"


def _session_text(session: list[dict]) -> str:
    return "\n".join(f"{turn['role']}: {turn['content']}" for turn in session)


def _load(only_ku: bool, split: str = "oracle") -> list[Example]:
    path = _DIR / f"longmemeval_{split}.json"
    if not path.exists():
        raise FileNotFoundError(f"{path} not found — run `python3 eval/fetch_lme.py {split}`")
    raw = json.loads(path.read_text(encoding="utf-8"))
    examples = []
    for item in raw:
        question_type = item.get("question_type", "")
        is_ku = question_type == "knowledge-update"
        if only_ku and not is_ku:
            continue
        sessions = item["haystack_sessions"]
        sids = item["haystack_session_ids"]
        ans_ids = set(item.get("answer_session_ids", []))
        units, gold = [], []
        for session_idx, (sid, sess) in enumerate(zip(sids, sessions)):
            uid = f"{item['question_id']}-s{session_idx}"
            units.append(MemoryUnit(id=uid, text=_session_text(sess), session_id=sid, ts=session_idx))
            if sid in ans_ids:
                gold.append(uid)
        examples.append(Example(
            id=item["question_id"],
            units=units,
            query=item["question"],
            gold_unit_ids=gold or [units[-1].id],
            gold_answer=item["answer"],
            category=question_type or "other",
        ))
    return examples


@register("lme_ku")
def lme_ku() -> list[Example]:
    """Oracle: only the 2 evidence sessions per question (no drowning)."""
    return _load(only_ku=True, split="oracle")


@register("lme_ku_s")
def lme_ku_s() -> list[Example]:
    """LongMemEval-S: full haystack (~30-50 sessions), evidence buried among
    distractors — the drowning regime on real non-templated data."""
    return _load(only_ku=True, split="s")


@register("lme_heldout_s")
def lme_heldout_s() -> list[Example]:
    """Pre-registered HELD-OUT set (docs/prereg-heldout.md): the 422 non-KU
    questions of LongMemEval-S, never inspected during development. Categories
    ride in example.category; abstention questions end in `_abs`."""
    return [example for example in _load(only_ku=False, split="s")
            if example.category != "knowledge-update"]
