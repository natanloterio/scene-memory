"""Extract user-facts from CONVERSATIONAL sessions (Stage 2, non-templated).

Unlike the templated MAB fact ("N. subject relation of object"), a LongMemEval
session is a rambly multi-turn chat where the salient fact is one "by the way"
turn buried in an off-topic conversation. We extract, query-agnostically, the
facts the USER asserts about themselves/their world — especially quantities and
statuses that might be updated later ("I've tried four Korean restaurants",
"I've spent 10-12 hours"). Each session yields SEVERAL triples, so it feeds
`Scene.from_multi`.

Extraction is per-session (sessions are ~2.5k tokens, not batchable like short
facts) and cached by unit id. This is the query-side "gate" made real: it can
err, and when it does the slot won't match — measured downstream.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..types import MemoryUnit

_CACHE = Path(__file__).resolve().parents[2] / "data" / "session_facts"

# v1: precision-leaning (salient facts). v2: recall-leaning — the answer to a
# knowledge-update question is often a buried "by the way" aside, and the update
# (three -> four) needs BOTH mentions captured, so we extract exhaustively.
_SYS_V1 = (
    "You read ONE user-assistant conversation. Extract the facts the USER states "
    "about THEMSELVES or their world — prioritize quantities, counts, durations, "
    "amounts, and statuses that could be asked about later (e.g. 'how many X', "
    "'what is my current Y'). Use 'user' as the subject for the user themselves. "
    "The relation is the attribute WITHOUT its value; the object is the value "
    '(keep numbers/units verbatim). Output ONE JSON object per line: '
    '{"s":"user","r":"korean restaurants tried","o":"four"}. Only facts actually '
    "stated. No commentary, no other text."
)
_SYS_V2 = (
    "You extract EVERY fact the user states about themselves or people/things in "
    "their life, from this conversation. Be EXHAUSTIVE — include brief asides "
    "('by the way…'), personal details, quantities, counts, durations, amounts, "
    "dates, days, places, names, and current statuses, even if off the main topic. "
    "For each: subject ('user' for the user themselves, else the named person or "
    "thing), relation (the attribute WITHOUT its value), object (the value copied "
    "VERBATIM with the user's units/words). One JSON object per line: "
    '{"s":"user","r":"bikes owned","o":"four"}. Only stated facts. No other text.'
)
# v3: schema-guided — same recall-leaning extraction as v2, but sessions are
# processed in chronological order and each prompt carries the menu of
# (subject, relation) labels already in the scene. The §2h diagnosis: the
# query->slot residual is caused by the SAME attribute being labeled without
# overlap across sessions ("personal_best_time" vs "charity 5k run result"),
# which no post-hoc repair could fix. Anchoring the label at extraction time
# turns append into upsert (the Mem0/Zep ADD-vs-UPDATE decision).
_SYS_V3 = _SYS_V2 + (
    " A list of KNOWN ATTRIBUTES from earlier conversations may be provided. If "
    "a fact is about the same attribute as a known one (e.g. an updated count or "
    "status), reuse that EXACT subject and relation wording — do not rephrase it. "
    "Invent a new relation only for a genuinely new attribute."
)
# v4: schema-guided like v3, plus the four rules from the §2j regression
# analysis — each targets a MECHANISM (generic labels, over-merge, anchoring
# omission, junk objects), not a specific answer. Still hypothesis-generating
# on the same 78 (§2h discipline): the rules were derived from named failures.
_SYS_V4 = _SYS_V2 + (
    " A list of KNOWN ATTRIBUTES from earlier conversations may be provided. "
    "Rules: (1) Reuse a known attribute's EXACT subject and relation wording "
    "ONLY when the fact states the same attribute of the same thing — never "
    "merge different attributes (a time is not a weekday schedule; total films "
    "is not MCU films) or different things (postcards are not shoes). "
    "(2) The relation must name the specific thing ('crash course videos "
    "watched', 'cocktail-making class day') — never vague buckets like "
    "'upcoming event', 'current status', 'schedule', 'streak'; if several "
    "similar things exist, keep the distinguishing name in the relation. "
    "(3) The known list is ONLY for naming — never skip a fact because its "
    "attribute is already known; extract every stated fact, including updates "
    "and re-statements. (4) The object must be the stated value itself — never "
    "'not stated', 'unknown', pronouns, or deictic phrases like 'this week'."
)
# a1: ASSISTANT-only extractor, composed with the untouched v4 cache at read
# time (§3c, ported verbatim from the assistant-facts branch). v1-v4 extract
# USER facts by design, so what the assistant recommended or named never
# reaches a slot — a speaker-coverage gap, independent of any question. A
# single both-speakers prompt (v5) was measured and rejected there: asking for
# both made the extractor drop ~25% of the USER facts. Separate extractors
# keep the v4 user-fact cache byte-intact; a1 runs only for questions that
# address the assistant (see answer.wants_assistant_facts).
_SYS_A1 = (
    "Extract the concrete facts the ASSISTANT provides in this conversation — "
    "recommendations, suggestions, names, titles, places, recipes, steps, "
    "prices, figures it gives the user. Use 'assistant' as the subject; the "
    "relation names the specific thing ('restaurant recommended', 'book "
    "suggested'); the object is the value copied VERBATIM. One JSON object per "
    'line: {"s":"assistant","r":"restaurant recommended","o":"Luigi\'s"}. '
    "Only informative content the user might ask about later — no filler, no "
    "questions, no facts about the user. No other text."
)

# Token budgets: v1 answers short (salient facts only); v2-v4 and a1 extract
# exhaustively and need the larger completion budget.
_BUDGET_PRECISION = 512
_BUDGET_RECALL = 900

_PROMPTS = {"v1": (_SYS_V1, _BUDGET_PRECISION), "v2": (_SYS_V2, _BUDGET_RECALL),
            "v3": (_SYS_V3, _BUDGET_RECALL), "v4": (_SYS_V4, _BUDGET_RECALL),
            "a1": (_SYS_A1, _BUDGET_RECALL)}

_MENU_CAP = 80   # bound the prompt; ~44 slots/scene in practice
_PROGRESS_EVERY = 25             # progress-print cadence (sessions)
_GUIDED_VERSIONS = ("v3", "v4")  # versions that carry the known-attributes menu


def _menu_block(menu: list[tuple[str, str]]) -> str:
    if not menu:
        return ""
    lines = "\n".join(f"{subject} | {relation}" for subject, relation in menu[:_MENU_CAP])
    return f"Known attributes (reuse exact wording when updating):\n{lines}\n\n"


def _norm(text: str) -> str:
    return re.sub(r"\text+", " ", (text or "").strip().lower())


def _parse(resp: str) -> list[tuple[str, str, str]]:
    triples = []
    for line in resp.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            parsed = json.loads(line)
            subject = _norm(parsed.get("s", ""))
            relation = _norm(parsed.get("r", ""))
            obj = _norm(parsed.get("o", ""))
            if relation and obj:
                triples.append((subject or "user", relation, obj))
        except (json.JSONDecodeError, AttributeError):
            # JSONDecodeError: model chatter that merely starts with "{".
            # AttributeError: non-dict line (json.loads("3")) or non-string
            # field hitting _norm's .strip(). Both mean "not a triple line" —
            # skip. Anything else is a real bug and must surface.
            continue
    return triples


def _cache_path(cache_key: str, version: str, passes: int, model: str,
                cache_dir: Path | None = None) -> Path:
    """Frozen cache-name scheme: {key}.{version}[x{passes}].{model}.json.

    Without cache_dir, reads the module global _CACHE at call time — tests
    monkeypatch it; the repo-relative default breaks under an installed wheel,
    so library callers pass cache_dir explicitly."""
    tag = f"{version}x{passes}" if passes > 1 else version
    base = cache_dir if cache_dir is not None else _CACHE
    return base / f"{cache_key}.{tag}.{model}.json"


def _extract_one(client, sys_prompt: str, prompt: str, passes: int,
                 base_seed) -> list[tuple[str, str, str]]:
    """Run the extraction pass loop for one session; union of triples with
    exact dedup, preserving first-arrival order.

    passes > 1 uses a distinct seed per pass — re-extraction variance is the
    dominant noise source measured in Frente 1 (±3 hits), and the union lifts
    the recall ceiling. The seed is restored whenever base_seed exists (even
    with passes == 1 — kept for behavior parity with the original loop)."""
    triples: list[tuple[str, str, str]] = []
    seen_triples: set[tuple[str, str, str]] = set()
    try:
        for pass_index in range(max(1, passes)):
            if passes > 1 and base_seed is not None:
                client.seed = base_seed + pass_index   # distinct seed per pass
            for triple in _parse(client.complete(sys_prompt, prompt)):
                if triple not in seen_triples:
                    seen_triples.add(triple)
                    triples.append(triple)
    finally:
        # the shared client must not leak a per-pass seed, even when a pass
        # raises mid-loop (network error) — the mutation is scoped here
        if base_seed is not None:
            client.seed = base_seed
    return triples


def _update_menu(menu: list[tuple[str, str]], seen: set[tuple[str, str]],
                 triples: list[tuple[str, str, str]]) -> None:
    """Append new (subject, relation) labels in arrival order — insertion order
    keeps older labels at the top of the menu, which anchors reuse (§2h).
    In-place mutation is deliberate: matches the repo's accumulate-locally idiom."""
    for subject, relation, _obj in triples:
        if (subject, relation) not in seen:
            seen.add((subject, relation))
            menu.append((subject, relation))


def extract_session_facts(units: list[MemoryUnit], client, cache_key: str,
                          version: str = "v2", passes: int = 1,
                          progress: bool = True,
                          cache_dir: Path | str | None = None,
                          ) -> dict[str, list[tuple[str, str, str]]]:
    """unit.id -> list of (subject, relation, object). Cached per (cache_key,
    version, passes, model). version 'v2' is recall-leaning (default).

    passes > 1: extract each session N times (distinct seeds) and take the
    UNION of triples (exact dedup). Attacks the dominant noise source measured
    in Frente 1 — re-extraction variance (±3 hits) — and lifts the recall
    ceiling; costs N× extraction, paid once (cached).

    cache_dir: where cache files live. Default (None) keeps the repo-local
    data/session_facts — required for the existing eval caches; installed as
    a wheel that path is not writable, so pass an explicit directory."""
    cache_base = Path(cache_dir) if cache_dir is not None else _CACHE
    cache_base.mkdir(parents=True, exist_ok=True)
    sys_prompt, budget = _PROMPTS[version]
    model = getattr(client, "model", "x").replace(":", "_")
    cache = _cache_path(cache_key, version, passes, model, cache_base)
    if cache.exists():
        # validate-at-boundary: a truncated/corrupt cache must fail HERE with
        # the file named, not as garbage triples deep in the eval. Exception
        # catching alone is NOT enough — a stray string where a triple list
        # belongs is iterable and would "succeed" silently.
        try:
            raw = json.loads(cache.read_text(encoding="utf-8"))
        except json.JSONDecodeError as err:
            raise RuntimeError(
                f"corrupt session-facts cache {cache} ({err}); "
                f"delete the file to re-extract") from err
        if not isinstance(raw, dict) or not all(
                isinstance(triple_list, list) for triple_list in raw.values()):
            raise RuntimeError(
                f"corrupt session-facts cache {cache} (unexpected shape); "
                f"delete the file to re-extract")
        cached = {unit_id: [tuple(triple) for triple in triple_list]
                  for unit_id, triple_list in raw.items()}
    else:
        cached = {}

    # v3/v4 are order-dependent: chronological, so earlier labels anchor later
    # ones (updates come later in time). v1/v2 keep the given order (cache parity).
    guided = version in _GUIDED_VERSIONS
    ordered = sorted(units, key=lambda unit: unit.ts) if guided else units

    # INCREMENTAL: até 27/07 um cache existente era devolvido INTEIRO e as
    # unidades novas eram ignoradas em silêncio — um chat que fosse acrescentando
    # turnos congelava a memória no primeiro e não reclamava. Agora só as
    # faltantes vão ao modelo. Quando o cache já cobre tudo (o caso do eval,
    # medido: 422 de 422), o retorno é o de sempre, byte a byte.
    missing = [unit for unit in ordered if unit.id not in cached]
    if not missing:
        return cached

    if hasattr(client, "num_predict"):
        client.num_predict = max(getattr(client, "num_predict", 0), budget)

    facts: dict[str, list] = dict(cached)
    menu: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    base_seed = getattr(client, "seed", None)
    for index, unit in enumerate(ordered):
        if unit.id in cached:
            # replay do menu sobre o que já está em cache: a ancoragem de
            # rótulos é o mecanismo do v3/v4, e extrair a unidade nova com menu
            # vazio a deixaria inventar rótulo novo para um fato já nomeado.
            _update_menu(menu, seen, cached[unit.id])
            continue
        prefix = _menu_block(menu) if guided else ""
        prompt = f"{prefix}Conversation:\n{unit.text}\n\nFacts:"
        facts[unit.id] = _extract_one(client, sys_prompt, prompt, passes, base_seed)
        _update_menu(menu, seen, facts[unit.id])
        if progress and (index + 1) % _PROGRESS_EVERY == 0:
            print(f"    session-facts {index + 1}/{len(units)}")
    cache.write_text(json.dumps(facts, ensure_ascii=False), encoding="utf-8")
    return facts
