# Grounded Fact Store Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a fact store where every stored fact carries validated provenance, supersession is correct per relation, and recall fits an explicit token budget.

**Architecture:** An append-only log of immutable `Statement`s. Everything else — grouping, supersession, rendering — is a projection recomputed from the log, so grouping rules can change without re-extracting anything. Facts enter only through a grounding check that proves the value came from its cited source.

**Tech Stack:** Python 3.11+, stdlib only (`dataclasses`, `datetime`, `enum`, `re`, `math`, `typing`). Tests in pytest. No new third-party dependencies.

**Spec:** `docs/superpowers/specs/2026-07-30-grounded-fact-store-design.md`

## Global Constraints

- Interpreter is `/home/loterio/anaconda3/bin/python3`. A bare `python3` resolves to a `.venv` missing numpy and will fail on import.
- Baseline suite is **280 passed, 1 failed**. The one failure is `tests/test_chat_demo.py::test_protocolo_com_devolve_copia_sem_mutar` and is **pre-existing** — do not fix it, do not let it block a commit, and do not report it as a regression.
- **Nothing in `scene_memory/eval/` may change.** Published numbers must stay reproducible. If a task seems to require an eval change, stop and escalate.
- `scene_memory/facts/` must not import from `scene_memory/scene/` or `scene_memory/eval/`. It may import `scene_memory.text` (for `tokenize`) and stdlib only.
- All dataclasses are `frozen=True`. The project's immutability rule: never mutate, always return a new object.
- Files stay 200–400 lines, 800 max. Functions under 50 lines.
- Tests live flat in `tests/` as `tests/test_facts_*.py`, matching the existing convention. Do **not** create `tests/facts/`.
- Work on branch `eval/h1-instrumentation-and-audit`.
- Every task ends with a commit. Conventional commit format. End each commit message body with:
  `Claude-Session: https://claude.ai/code/session_01YKFiRNfSckaEFCs2uWdUzj`

## File Structure

| File | Responsibility |
|---|---|
| `scene_memory/facts/__init__.py` | Public re-exports; the library's front door |
| `scene_memory/facts/types.py` | `TextSpan`, `FieldRef`, `Qualifier`, `Cardinality`, `Statement`, `TextTurn`, `StructuredFacts` |
| `scene_memory/facts/extract.py` | `Candidate` and the `Extractor` Protocol — interface only, no implementation |
| `scene_memory/facts/grounding.py` | `normalize`, `validate` — the write-time gate |
| `scene_memory/facts/registry.py` | `RelationSpec`, `RelationRegistry` — cardinality lookup |
| `scene_memory/facts/projection.py` | `default_group_key`, `supersession_key`, `project` — the derived view |
| `scene_memory/facts/render.py` | `render_statement`, `rank`, `render_budgeted` — the token-budget lever |
| `scene_memory/facts/store.py` | `FactStore` — `write`, `recall`, `history`, `changes` |

Dependency order is strictly downward: `types` → `extract` → `grounding`/`registry` → `projection` → `render` → `store`. No cycles.

---

### Task 1: Core types and the extractor interface

**Files:**
- Create: `scene_memory/facts/__init__.py`
- Create: `scene_memory/facts/types.py`
- Create: `scene_memory/facts/extract.py`
- Test: `tests/test_facts_types.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `TextSpan(source_id, start, end, text)`, `FieldRef(source_id, path)`, `Provenance = TextSpan | FieldRef`, `Qualifier(kind, value, provenance=None)`, `Cardinality.FUNCTIONAL|CUMULATIVE`, `Statement(subject, relation, object, speaker, observed_at, provenance, qualifiers=(), confidence=1.0, extractor="")` with property `.identity`, `TextTurn(id, text, speaker, at)`, `StructuredFacts(id, statements, at)`, `Source = TextTurn | StructuredFacts`, `Candidate(subject, relation, object, span=None, qualifiers=(), proposed_cardinality=None, confidence=1.0)`, `Extractor` Protocol with `name: str` and `extract(turn: TextTurn) -> tuple[Candidate, ...]`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_facts_types.py`:

```python
"""The vocabulary of the fact store: what a fact is and where it came from."""
import sys
from dataclasses import FrozenInstanceError
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.facts import (  # noqa: E402
    Candidate,
    Cardinality,
    FieldRef,
    Qualifier,
    Statement,
    StructuredFacts,
    TextSpan,
    TextTurn,
)

AT = datetime(2026, 7, 30, 12, 0, 0)


def _statement(**over) -> Statement:
    base = dict(
        subject="user", relation="lives_in", object="Lisbon", speaker="user",
        observed_at=AT,
        provenance=TextSpan(source_id="t1", start=10, end=16, text="Lisbon"),
    )
    return Statement(**{**base, **over})


def test_a_statement_records_who_said_it_and_when():
    """speaker and observed_at are required: the frozen v4 extractor took USER
    facts only, and the loader's ts was a position rather than a time."""
    statement = _statement()
    assert statement.speaker == "user"
    assert statement.observed_at == AT


def test_a_statement_is_immutable():
    with pytest.raises(FrozenInstanceError):
        _statement().object = "Porto"


def test_provenance_can_be_a_text_span_or_a_field_ref():
    span = _statement()
    field = _statement(provenance=FieldRef(source_id="tool:read#3", path="result.path"))
    assert isinstance(span.provenance, TextSpan)
    assert isinstance(field.provenance, FieldRef)


def test_qualifiers_carry_the_modifiers_a_bare_triple_drops():
    """'I visited MoMA on Jan 8 with my sister' must not lose Jan 8 or sister."""
    statement = _statement(
        relation="visited", object="MoMA",
        qualifiers=(Qualifier(kind="time", value="2023-01-08"),
                    Qualifier(kind="participant", value="my sister")),
    )
    assert [q.kind for q in statement.qualifiers] == ["time", "participant"]


def test_identity_is_the_idempotency_key():
    """Same fact from the same place is the same statement."""
    assert _statement().identity == _statement().identity


def test_the_same_fact_from_a_different_span_is_a_distinct_statement():
    """Two assertions of one fact are corroboration, not duplication."""
    other = _statement(provenance=TextSpan(source_id="t2", start=0, end=6, text="Lisbon"))
    assert _statement().identity != other.identity


def test_cardinality_defaults_are_named():
    assert Cardinality.FUNCTIONAL == "functional"
    assert Cardinality.CUMULATIVE == "cumulative"


def test_a_candidate_is_a_statement_without_provenance_yet():
    candidate = Candidate(subject="user", relation="lives_in", object="Lisbon")
    assert candidate.span is None
    assert candidate.confidence == 1.0
    assert candidate.proposed_cardinality is None


def test_sources_carry_their_own_time_and_id():
    turn = TextTurn(id="t1", text="I live in Lisbon", speaker="user", at=AT)
    facts = StructuredFacts(id="tool:read#3", statements=(_statement(),), at=AT)
    assert (turn.id, turn.speaker) == ("t1", "user")
    assert facts.statements[0].object == "Lisbon"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/loterio/anaconda3/bin/python3 -m pytest tests/test_facts_types.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'scene_memory.facts'`

- [ ] **Step 3: Write minimal implementation**

Create `scene_memory/facts/types.py`:

```python
"""The vocabulary of the fact store.

Three fields are required here that the older scene pipeline lacked or got
wrong, each for a measured reason (see the design doc):

- `provenance`: nothing recorded where a fact came from, so a wrong fact could
  not be traced or disproved.
- `speaker`: the frozen v4 extractor took USER facts only, and the 56
  single-session-assistant questions were the entire H1 deficit.
- `observed_at`: `datasets/lme.py` used the session's POSITION as its time,
  which disagrees with the clock on 133 of 422 items.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


@dataclass(frozen=True)
class TextSpan:
    """Where in a source text a value was found. `text` is denormalised so the
    span can be validated against the source and displayed without it."""
    source_id: str
    start: int
    end: int
    text: str


@dataclass(frozen=True)
class FieldRef:
    """Provenance for structured input: a tool result has no prose to point at."""
    source_id: str
    path: str


Provenance = TextSpan | FieldRef


@dataclass(frozen=True)
class Qualifier:
    """A modifier a bare triple would discard — the time, place or participant.

    `value_repair.py` exists in the older pipeline solely to drag these back in
    after extraction dropped them. Here they are first-class instead."""
    kind: str
    value: str
    provenance: Provenance | None = None


class Cardinality(StrEnum):
    """Whether a newer value REPLACES an older one or joins it.

    `Slot.current` in the older scene layer was argmax(ts) for every relation:
    right for `lives_in`, false for `visited`, where two values are two events."""
    FUNCTIONAL = "functional"
    CUMULATIVE = "cumulative"


@dataclass(frozen=True)
class Statement:
    """One grounded fact. Immutable; supersession never edits or deletes it."""
    subject: str
    relation: str
    object: str
    speaker: str
    observed_at: datetime
    provenance: Provenance
    qualifiers: tuple[Qualifier, ...] = ()
    confidence: float = 1.0
    extractor: str = ""

    @property
    def identity(self) -> tuple[str, str, str, Provenance]:
        """Idempotency key. The SAME fact from the SAME place is one statement;
        the same fact from a different span is corroboration and is kept."""
        return (self.subject, self.relation, self.object, self.provenance)


@dataclass(frozen=True)
class TextTurn:
    """Prose to be extracted from — a conversation turn."""
    id: str
    text: str
    speaker: str
    at: datetime


@dataclass(frozen=True)
class StructuredFacts:
    """Statements the host already knows — a tool call's result. No extraction."""
    id: str
    statements: tuple[Statement, ...]
    at: datetime


Source = TextTurn | StructuredFacts
```

Create `scene_memory/facts/extract.py`:

```python
"""The extractor boundary. Interface only — no extractor is implemented here.

Settling the schema before building an extractor is deliberate: training or
prompting against a lossy target bakes the loss in, and the older pipeline's
target was provably lossy. Any extractor satisfying this Protocol plugs in, and
the grounding contract makes them comparable — rejection rate is the first
model-independent quality signal this project has had.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .types import Cardinality, Qualifier, TextSpan, TextTurn


@dataclass(frozen=True)
class Candidate:
    """An extractor's proposal, before grounding has been checked."""
    subject: str
    relation: str
    object: str
    span: TextSpan | None = None
    qualifiers: tuple[Qualifier, ...] = ()
    proposed_cardinality: Cardinality | None = None
    confidence: float = 1.0


class Extractor(Protocol):
    """Turns one turn of prose into candidate facts."""
    name: str

    def extract(self, turn: TextTurn) -> tuple[Candidate, ...]:
        ...
```

Create `scene_memory/facts/__init__.py`:

```python
"""Grounded fact store: facts that know where they came from.

Design: docs/superpowers/specs/2026-07-30-grounded-fact-store-design.md
"""
from .extract import Candidate, Extractor
from .types import (
    Cardinality,
    FieldRef,
    Provenance,
    Qualifier,
    Source,
    Statement,
    StructuredFacts,
    TextSpan,
    TextTurn,
)

__all__ = [
    "Candidate",
    "Cardinality",
    "Extractor",
    "FieldRef",
    "Provenance",
    "Qualifier",
    "Source",
    "Statement",
    "StructuredFacts",
    "TextSpan",
    "TextTurn",
]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/loterio/anaconda3/bin/python3 -m pytest tests/test_facts_types.py -q`
Expected: PASS, 9 passed

- [ ] **Step 5: Run the full suite for regressions**

Run: `/home/loterio/anaconda3/bin/python3 -m pytest tests/ -q`
Expected: 289 passed, 1 failed (the pre-existing `test_chat_demo.py` failure)

- [ ] **Step 6: Commit**

```bash
git add scene_memory/facts/ tests/test_facts_types.py
git commit -m "feat(facts): core types with required provenance, speaker and time

Statement carries provenance, speaker and a real observed_at because each was
a measured defect in the older pipeline: nothing recorded a fact's origin, the
v4 extractor took USER facts only, and the loader used session position as
time. Qualifiers are first-class so the modifiers value_repair had to recover
are never dropped.

Claude-Session: https://claude.ai/code/session_01YKFiRNfSckaEFCs2uWdUzj"
```

---

### Task 2: Grounding — the write-time gate

**Files:**
- Create: `scene_memory/facts/grounding.py`
- Modify: `scene_memory/facts/__init__.py`
- Test: `tests/test_facts_grounding.py`

**Interfaces:**
- Consumes: `Candidate`, `TextTurn`, `TextSpan` from Task 1.
- Produces: `normalize(text: str) -> str`; `validate(candidate: Candidate, turn: TextTurn) -> str | None` returning `None` when grounded, else a human-readable rejection reason.

- [ ] **Step 1: Write the failing test**

Create `tests/test_facts_grounding.py`:

```python
"""A fact must prove it came from where it says it did.

This is the store's only defence against a hallucinated fact, and it is
deterministic — no model in the loop. It is also what makes extractors
comparable: rejection rate is a model-independent quality metric.
"""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.facts import Candidate, TextSpan, TextTurn  # noqa: E402
from scene_memory.facts.grounding import normalize, validate  # noqa: E402

AT = datetime(2026, 7, 30, 12, 0, 0)
TURN = TextTurn(id="t1", text="I live in Lisbon and work as an engineer",
                speaker="user", at=AT)


def _candidate(**over) -> Candidate:
    base = dict(subject="user", relation="lives_in", object="Lisbon",
                span=TextSpan(source_id="t1", start=10, end=16, text="Lisbon"))
    return Candidate(**{**base, **over})


def test_a_grounded_candidate_is_accepted():
    assert validate(_candidate(), TURN) is None


def test_a_candidate_without_a_span_is_rejected():
    assert "span" in validate(_candidate(span=None), TURN)


def test_offsets_outside_the_source_are_rejected():
    bad = TextSpan(source_id="t1", start=100, end=200, text="Lisbon")
    assert "outside" in validate(_candidate(span=bad), TURN)


def test_span_text_that_disagrees_with_the_source_is_rejected():
    """Off-by-one offsets are the common extractor bug and must not slip through."""
    bad = TextSpan(source_id="t1", start=9, end=15, text="Lisbon")
    assert "does not match" in validate(_candidate(span=bad), TURN)


def test_a_span_from_another_source_is_rejected():
    bad = TextSpan(source_id="t2", start=10, end=16, text="Lisbon")
    assert "source" in validate(_candidate(span=bad), TURN)


def test_an_object_absent_from_its_span_is_rejected():
    """The hallucination case: the span is real, the value is invented."""
    assert "recoverable" in validate(_candidate(object="Porto"), TURN)


def test_an_empty_object_is_rejected():
    """normalize('') is a substring of everything; guard it explicitly."""
    assert "empty" in validate(_candidate(object="   "), TURN)


def test_the_object_may_be_a_normalised_form_of_the_span():
    """Case and punctuation differences are not hallucinations."""
    span = TextSpan(source_id="t1", start=10, end=16, text="Lisbon")
    assert validate(_candidate(object="lisbon", span=span), TURN) is None


def test_normalize_lowercases_and_strips_punctuation():
    assert normalize("  Lisbon, Portugal!  ") == "lisbon portugal"


def test_a_value_that_only_matches_across_word_boundaries_is_rejected():
    """Regression: raw substring matching grounded 'gin' in 'engineer'.

    This is the hallucination class the module exists to catch, and the one
    most likely to appear in practice — a truncated or partial value that still
    lands inside the span's letters."""
    turn = TextTurn(id="t1", text="I work as an engineer", speaker="user", at=AT)
    span = TextSpan(source_id="t1", start=13, end=21, text="engineer")
    for hallucinated in ("gin", "nee", "e", "ginee"):
        candidate = _candidate(object=hallucinated, span=span)
        assert validate(candidate, turn) == "object is not recoverable from its span", \
            f"{hallucinated!r} must not ground against 'engineer'"


def test_a_multi_word_object_still_grounds():
    """The fix must not break legitimate multi-word values."""
    turn = TextTurn(id="t1", text="I work as an engineer", speaker="user", at=AT)
    span = TextSpan(source_id="t1", start=10, end=21, text="an engineer")
    assert validate(_candidate(object="an engineer", span=span), turn) is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/loterio/anaconda3/bin/python3 -m pytest tests/test_facts_grounding.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'scene_memory.facts.grounding'`

- [ ] **Step 3: Write minimal implementation**

Create `scene_memory/facts/grounding.py`:

```python
"""The write-time gate: a fact must be recoverable from the source it cites.

Deliberately deterministic and model-free. A candidate that fails is REJECTED
rather than stored with a warning — leniency can be added later if measured
rejection rates prove impractical, but it cannot be taken back once callers
depend on it.

This module owns its own `normalize`. It must NOT import the eval matcher:
letting a scorer shape the store is the mistake this design exists to undo.
"""
from __future__ import annotations

import re

from .extract import Candidate
from .types import TextTurn

_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)


def normalize(text: str) -> str:
    """Lowercase, drop punctuation, collapse whitespace."""
    return " ".join(_PUNCT.sub(" ", str(text).lower()).split())


def validate(candidate: Candidate, turn: TextTurn) -> str | None:
    """None when the candidate is grounded, else why it was rejected."""
    span = candidate.span
    if span is None:
        return "no span: a candidate extracted from text must cite one"
    if span.source_id != turn.id:
        return f"span source {span.source_id!r} does not match turn {turn.id!r}"
    if not 0 <= span.start < span.end <= len(turn.text):
        return f"span offsets {span.start}:{span.end} outside the source text"
    if turn.text[span.start:span.end] != span.text:
        return "span text does not match the source at those offsets"
    object_words = normalize(candidate.object).split()
    if not object_words:
        return "empty object"
    if not _contains_sequence(normalize(span.text).split(), object_words):
        return "object is not recoverable from its span"
    return None


def _contains_sequence(haystack: list[str], needle: list[str]) -> bool:
    """Whole-word containment: `needle` must appear as a contiguous run of
    words in `haystack`.

    NOT a character substring test. Raw `in` on the joined strings matches
    across word boundaries, so the span "engineer" would ground a hallucinated
    object of "gin", "nee" or "e" — verified by execution during review. That
    defeats the point of the module and deflates the rejection-rate metric
    exactly where short or truncated values are the failure mode."""
    if not needle:
        return False
    span = len(needle)
    return any(haystack[i:i + span] == needle
               for i in range(len(haystack) - span + 1))
```

Modify `scene_memory/facts/__init__.py` — add after the `.extract` import line:

```python
from .grounding import normalize, validate
```

and add `"normalize"` and `"validate"` to `__all__`, keeping it alphabetically sorted.

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/loterio/anaconda3/bin/python3 -m pytest tests/test_facts_grounding.py -q`
Expected: PASS, 11 passed

- [ ] **Step 5: Run the full suite**

Run: `/home/loterio/anaconda3/bin/python3 -m pytest tests/ -q`
Expected: 298 passed, 1 failed (pre-existing)

- [ ] **Step 6: Commit**

```bash
git add scene_memory/facts/grounding.py scene_memory/facts/__init__.py tests/test_facts_grounding.py
git commit -m "feat(facts): grounding gate rejects facts not recoverable from their source

Every text-sourced candidate must cite a span, the span must match the source
byte-for-byte at those offsets, and the object must be recoverable from it.
Hallucinated facts become deterministically detectable with no model in the
loop, and rejection rate becomes a model-independent extractor metric.

Owns its own normalize rather than importing the eval matcher — coupling the
store to a scorer is what inflated the old representation.

Claude-Session: https://claude.ai/code/session_01YKFiRNfSckaEFCs2uWdUzj"
```

---

### Task 3: Relation registry

**Files:**
- Create: `scene_memory/facts/registry.py`
- Modify: `scene_memory/facts/__init__.py`
- Test: `tests/test_facts_registry.py`

**Interfaces:**
- Consumes: `Cardinality` from Task 1.
- Produces: `RelationSpec(cardinality=Cardinality.CUMULATIVE, identifying_qualifiers=frozenset())`; `RelationRegistry()` with `.spec(relation: str) -> RelationSpec` and `.with_spec(relation: str, spec: RelationSpec) -> RelationRegistry`; module constant `DEFAULT_SPEC`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_facts_registry.py`:

```python
"""Which relations replace their value, and which accumulate.

Defaulting to CUMULATIVE is a safety choice: defaulting to FUNCTIONAL would
silently hide facts, and a memory that quietly drops a true fact is worse than
one that costs extra tokens.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.facts import Cardinality  # noqa: E402
from scene_memory.facts.registry import RelationRegistry, RelationSpec  # noqa: E402


def test_an_unknown_relation_is_cumulative():
    """Never hide a fact you were not told to hide."""
    assert RelationRegistry().spec("visited").cardinality == Cardinality.CUMULATIVE


def test_a_relation_can_be_declared_functional():
    registry = RelationRegistry().with_spec(
        "lives_in", RelationSpec(cardinality=Cardinality.FUNCTIONAL))
    assert registry.spec("lives_in").cardinality == Cardinality.FUNCTIONAL


def test_lookup_ignores_case_and_surrounding_space():
    registry = RelationRegistry().with_spec(
        "lives_in", RelationSpec(cardinality=Cardinality.FUNCTIONAL))
    assert registry.spec("  LIVES_IN ").cardinality == Cardinality.FUNCTIONAL


def test_with_spec_returns_a_new_registry():
    """Immutability: registering must not mutate the caller's registry."""
    base = RelationRegistry()
    extended = base.with_spec("lives_in", RelationSpec(cardinality=Cardinality.FUNCTIONAL))
    assert base.spec("lives_in").cardinality == Cardinality.CUMULATIVE
    assert extended is not base


def test_a_default_registry_cannot_be_mutated_in_place():
    """frozen=True blocks rebinding the field, not mutating what it points to.
    Every registry lineage starts from RelationRegistry(), so a mutable default
    would leave the root of every chain writable."""
    import pytest
    with pytest.raises(TypeError):
        RelationRegistry().specs["lives_in"] = RelationSpec()


def test_registration_normalises_the_key_too():
    """Write-side normalisation, not just read-side. Without this a regression
    dropping _key() from with_spec would pass every other test here while
    silently making non-canonical registrations unfindable."""
    registry = RelationRegistry().with_spec(
        "  LIVES_IN ", RelationSpec(cardinality=Cardinality.FUNCTIONAL))
    assert registry.spec("lives_in").cardinality == Cardinality.FUNCTIONAL


def test_identifying_qualifiers_default_to_none():
    assert RelationSpec().identifying_qualifiers == frozenset()


def test_identifying_qualifiers_can_be_declared():
    """salary_at should not overwrite across employers."""
    spec = RelationSpec(cardinality=Cardinality.FUNCTIONAL,
                        identifying_qualifiers=frozenset({"place"}))
    registry = RelationRegistry().with_spec("salary_at", spec)
    assert registry.spec("salary_at").identifying_qualifiers == frozenset({"place"})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/loterio/anaconda3/bin/python3 -m pytest tests/test_facts_registry.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'scene_memory.facts.registry'`

- [ ] **Step 3: Write minimal implementation**

Create `scene_memory/facts/registry.py`:

```python
"""Per-relation behaviour: does a newer value replace an older one?

The host owns this. An extractor may PROPOSE a cardinality; the registry
decides, because only the host knows its domain.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping

from .types import Cardinality


@dataclass(frozen=True)
class RelationSpec:
    """How one relation behaves.

    `identifying_qualifiers` names the qualifier kinds that make two FUNCTIONAL
    statements about different things: `salary_at` with {"place"} lets two
    employers coexist instead of overwriting each other."""
    cardinality: Cardinality = Cardinality.CUMULATIVE
    identifying_qualifiers: frozenset[str] = frozenset()


DEFAULT_SPEC = RelationSpec()


def _key(relation: str) -> str:
    return relation.strip().lower()


_EMPTY: Mapping[str, RelationSpec] = MappingProxyType({})


@dataclass(frozen=True)
class RelationRegistry:
    """Immutable relation -> spec lookup. Unknown relations are CUMULATIVE.

    The default backing store is a MappingProxyType, not a dict: `frozen=True`
    stops `registry.specs = {}` but does NOT stop `registry.specs[k] = v`, so a
    plain dict default would leave every default-constructed registry mutable
    in place — and every lineage starts from one."""
    specs: Mapping[str, RelationSpec] = _EMPTY

    def spec(self, relation: str) -> RelationSpec:
        return self.specs.get(_key(relation), DEFAULT_SPEC)

    def with_spec(self, relation: str, spec: RelationSpec) -> RelationRegistry:
        """A NEW registry with `relation` registered; self is unchanged."""
        return RelationRegistry(MappingProxyType({**self.specs, _key(relation): spec}))
```

Modify `scene_memory/facts/__init__.py` — add:

```python
from .registry import DEFAULT_SPEC, RelationRegistry, RelationSpec
```

and add `"DEFAULT_SPEC"`, `"RelationRegistry"`, `"RelationSpec"` to `__all__`.

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/loterio/anaconda3/bin/python3 -m pytest tests/test_facts_registry.py -q`
Expected: PASS, 8 passed

- [ ] **Step 5: Commit**

```bash
git add scene_memory/facts/registry.py scene_memory/facts/__init__.py tests/test_facts_registry.py
git commit -m "feat(facts): relation registry with cumulative-by-default cardinality

Slot.current in the old scene layer was argmax(ts) for every relation, which
is right for lives_in and false for visited. Cardinality makes the difference
explicit; unknown relations default to CUMULATIVE so the store never silently
hides a fact it was not told to supersede.

Claude-Session: https://claude.ai/code/session_01YKFiRNfSckaEFCs2uWdUzj"
```

---

### Task 4: Projection — grouping and supersession

**Files:**
- Create: `scene_memory/facts/projection.py`
- Modify: `scene_memory/facts/__init__.py`
- Test: `tests/test_facts_projection.py`

**Interfaces:**
- Consumes: `Statement`, `Cardinality` (Task 1); `RelationRegistry` (Task 3).
- Produces: `default_group_key(statement: Statement) -> str`; `supersession_key(statement: Statement, registry: RelationRegistry, group_key=default_group_key) -> tuple[str, str, tuple[tuple[str, str], ...]]` — THREE arguments; always pass `group_key`, omitting it computes liveness on the raw subject; `FactGroup(key, subject, relation, statements, current, superseded)` all tuple-valued; `project(statements: Sequence[Statement], registry: RelationRegistry, group_key=default_group_key) -> dict[str, FactGroup]`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_facts_projection.py`:

```python
"""The derived view: grouping statements and deciding which are still live.

The projection is recomputed from the log, never maintained. That is what lets
grouping change without re-extracting anything — which matters because
canonicalisation is imperfect (7.4% near-duplicate pairs measured) and the
extraction cache is expensive and has no content hash.
"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.facts import Cardinality, Qualifier, Statement, TextSpan  # noqa: E402
from scene_memory.facts.projection import (  # noqa: E402
    default_group_key,
    project,
)
from scene_memory.facts.registry import RelationRegistry, RelationSpec  # noqa: E402

AT = datetime(2026, 7, 30, 12, 0, 0)
FUNCTIONAL = RelationRegistry().with_spec(
    "lives_in", RelationSpec(cardinality=Cardinality.FUNCTIONAL))


def _statement(obj: str, minutes: int = 0, relation: str = "lives_in",
               subject: str = "user", quals: tuple = ()) -> Statement:
    return Statement(
        subject=subject, relation=relation, object=obj, speaker="user",
        observed_at=AT + timedelta(minutes=minutes),
        provenance=TextSpan(source_id=f"t{minutes}", start=0, end=len(obj), text=obj),
        qualifiers=quals,
    )


def test_statements_about_one_thing_share_a_group():
    groups = project([_statement("Lisbon"), _statement("Porto", 10)], FUNCTIONAL)
    assert len(groups) == 1


def test_group_key_ignores_case_and_space():
    assert default_group_key(_statement("Lisbon", subject="  User ")) == \
           default_group_key(_statement("Lisbon", subject="user"))


def test_a_functional_relation_supersedes():
    """Moving house replaces the old address."""
    groups = project([_statement("Lisbon"), _statement("Porto", 10)], FUNCTIONAL)
    group = next(iter(groups.values()))
    assert [s.object for s in group.current] == ["Porto"]
    assert [s.object for s in group.superseded] == ["Lisbon"]


def test_a_cumulative_relation_accumulates():
    """Two visits are two events, not a correction."""
    groups = project([_statement("MoMA", relation="visited"),
                      _statement("the Met", 10, relation="visited")], FUNCTIONAL)
    group = next(iter(groups.values()))
    assert sorted(s.object for s in group.current) == ["MoMA", "the Met"]
    assert group.superseded == ()


def test_superseded_statements_are_kept_not_deleted():
    groups = project([_statement("Lisbon"), _statement("Porto", 10)], FUNCTIONAL)
    group = next(iter(groups.values()))
    assert len(group.statements) == 2


def test_identifying_qualifiers_keep_functional_statements_apart():
    """Two employers, two salaries, neither overwriting the other."""
    registry = RelationRegistry().with_spec(
        "salary_at", RelationSpec(cardinality=Cardinality.FUNCTIONAL,
                                  identifying_qualifiers=frozenset({"place"})))
    statements = [
        _statement("50k", relation="salary_at", quals=(Qualifier("place", "Acme"),)),
        _statement("60k", 10, relation="salary_at", quals=(Qualifier("place", "Globex"),)),
    ]
    group = next(iter(project(statements, registry).values()))
    assert sorted(s.object for s in group.current) == ["50k", "60k"]


def test_statements_are_ordered_by_observation_time():
    groups = project([_statement("Porto", 10), _statement("Lisbon", 0)], FUNCTIONAL)
    group = next(iter(groups.values()))
    assert [s.object for s in group.statements] == ["Lisbon", "Porto"]


def test_a_custom_group_key_regroups_without_re_extraction():
    """Changing canonicalisation must be free — the whole point of a projection."""
    statements = [_statement("Lisbon", subject="user"),
                  _statement("Porto", 10, subject="the user")]
    assert len(project(statements, FUNCTIONAL)) == 2
    merged = project(statements, FUNCTIONAL,
                     group_key=lambda s: s.relation.strip().lower())
    assert len(merged) == 1


def test_regrouping_also_changes_who_supersedes_whom():
    """The teeth behind the previous test. Grouping two statements together for
    DISPLAY while still computing liveness on the raw subject would report a
    moved-from address as still current — silent corruption, and it would
    falsify the reason this is a recomputed projection rather than maintained
    state."""
    statements = [_statement("Lisbon", subject="user"),
                  _statement("Porto", 10, subject="the user")]
    merged = project(statements, FUNCTIONAL,
                     group_key=lambda s: s.relation.strip().lower())
    group = next(iter(merged.values()))
    assert [s.object for s in group.current] == ["Porto"]
    assert [s.object for s in group.superseded] == ["Lisbon"]


def test_identifying_qualifiers_key_on_kind_not_just_value():
    """Keying on bare values lets place=Acme,role=Manager collide with
    place=Manager,role=Acme — two different facts superseding each other."""
    registry = RelationRegistry().with_spec(
        "salary_at", RelationSpec(cardinality=Cardinality.FUNCTIONAL,
                                  identifying_qualifiers=frozenset({"place", "role"})))
    statements = [
        _statement("50k", relation="salary_at",
                   quals=(Qualifier("place", "Acme"), Qualifier("role", "Manager"))),
        _statement("60k", 10, relation="salary_at",
                   quals=(Qualifier("place", "Manager"), Qualifier("role", "Acme"))),
    ]
    group = next(iter(project(statements, registry).values()))
    assert sorted(s.object for s in group.current) == ["50k", "60k"]
    assert group.superseded == ()


def test_two_equal_but_distinct_statements_both_survive_grouping():
    """Statement is a frozen dataclass, so two separate assertions of one fact
    compare EQUAL. Partitioning by equality instead of identity would collapse
    them; this pins the invariant the _split comment describes."""
    first, second = _statement("Lisbon"), _statement("Lisbon")
    assert first == second and first is not second
    group = next(iter(project([first, second], FUNCTIONAL).values()))
    assert len(group.statements) == 2
    assert len(group.current) == 1
    assert len(group.superseded) == 1


def test_a_coarse_group_key_cannot_make_one_relation_supersede_another():
    """Merging two subjects for one relation is the point of a custom group_key.
    Letting two DIFFERENT relations evict each other is not: cardinality is per
    relation, so a bucket spanning relations is incoherent. Regression — an
    earlier fix threaded group_key into the key and made this possible."""
    registry = (RelationRegistry()
                .with_spec("lives_in", RelationSpec(cardinality=Cardinality.FUNCTIONAL))
                .with_spec("works_as", RelationSpec(cardinality=Cardinality.FUNCTIONAL)))
    statements = [_statement("Lisbon", 0, relation="lives_in"),
                  _statement("Engineer", 10, relation="works_as")]
    group = next(iter(project(statements, registry,
                              group_key=lambda s: s.subject.strip().lower()).values()))
    assert sorted(s.object for s in group.current) == ["Engineer", "Lisbon"]
    assert group.superseded == ()


def test_an_exact_timestamp_tie_resolves_to_the_last_written():
    """Ties are possible at real granularity — two facts from one turn. The
    rule is last-written-wins; pin it so a future sort change cannot flip it."""
    first, second = _statement("Porto", 5), _statement("Faro", 5)
    group = next(iter(project([first, second], FUNCTIONAL).values()))
    assert [s.object for s in group.current] == ["Faro"]


def test_an_empty_log_projects_to_nothing():
    assert project([], FUNCTIONAL) == {}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/loterio/anaconda3/bin/python3 -m pytest tests/test_facts_projection.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'scene_memory.facts.projection'`

- [ ] **Step 3: Write minimal implementation**

Create `scene_memory/facts/projection.py`:

```python
"""The derived view over the statement log.

Recomputed, never maintained. Grouping is a plugged-in function, so revising
canonicalisation costs a regroup rather than a re-extraction — which matters:
canonicalisation is imperfect but not critical, and re-extraction is slow and
cache-unsafe.

Deliberately does NOT import scene_memory.scene.canon. A host that wants that
canonicaliser passes it as `group_key`; the store stays dependency-free.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Callable, Sequence

from .registry import RelationRegistry
from .types import Cardinality, Statement


def default_group_key(statement: Statement) -> str:
    """Case- and space-insensitive (subject, relation). Intentionally naive —
    swap it out rather than growing it."""
    return f"{statement.subject.strip().lower()}|{statement.relation.strip().lower()}"


def supersession_key(statement: Statement, registry: RelationRegistry,
                     group_key: Callable[[Statement], str] = default_group_key,
                     ) -> tuple[str, str, tuple[tuple[str, str], ...]]:
    """What two statements must share for the newer to replace the older.

    Takes the SAME `group_key` the projection was built with. Hardcoding
    `default_group_key` here would mean a host that plugs in a canonicaliser
    gets its statements merged for display while liveness is still computed on
    the raw subject string — every superseded value would report as current.
    That is silent corruption, and it would falsify the whole reason this is a
    recomputed projection.

    Qualifiers key on (kind, value) pairs, not bare values: keying on values
    alone lets `place=Acme, role=Manager` collide with `place=Manager,
    role=Acme`, so two genuinely different facts supersede each other."""
    spec = registry.spec(statement.relation)
    identifying = tuple(sorted(
        (qualifier.kind.strip().lower(), qualifier.value.strip().lower())
        for qualifier in statement.qualifiers
        if qualifier.kind in spec.identifying_qualifiers))
    # The relation is ALWAYS part of the key, independent of grouping. Cardinality
    # is looked up per relation, so a bucket spanning two relations is incoherent:
    # under a group_key coarser than (subject, relation) — one that drops the
    # relation — a FUNCTIONAL `works_as` would otherwise evict a FUNCTIONAL
    # `lives_in`, silently losing a live fact. Verified before this was added.
    return (group_key(statement), statement.relation.strip().lower(), identifying)


@dataclass(frozen=True)
class FactGroup:
    """Everything known about one (subject, relation)."""
    key: str
    subject: str
    relation: str
    statements: tuple[Statement, ...]     # chronological, all of them
    current: tuple[Statement, ...]        # still live
    superseded: tuple[Statement, ...]     # replaced, kept not deleted


def project(statements: Sequence[Statement], registry: RelationRegistry,
            group_key: Callable[[Statement], str] = default_group_key,
            ) -> dict[str, FactGroup]:
    """Group the log and split each group into live and superseded values."""
    buckets: dict[str, list[Statement]] = defaultdict(list)
    for statement in statements:
        buckets[group_key(statement)].append(statement)

    groups: dict[str, FactGroup] = {}
    for key, bucket in buckets.items():
        ordered = tuple(sorted(bucket, key=lambda s: s.observed_at))
        current, superseded = _split(ordered, registry, group_key)
        first = ordered[0]
        groups[key] = FactGroup(key=key, subject=first.subject,
                                relation=first.relation, statements=ordered,
                                current=current, superseded=superseded)
    return groups


def _split(ordered: tuple[Statement, ...], registry: RelationRegistry,
           group_key: Callable[[Statement], str] = default_group_key,
           ) -> tuple[tuple[Statement, ...], tuple[Statement, ...]]:
    """Newest wins per supersession key, but only for FUNCTIONAL relations.

    On an exact `observed_at` tie the LAST statement in input order wins, since
    `sorted` is stable and a later assignment overwrites an earlier one. For a
    log-backed store that means last-written-wins, which is the intended rule."""
    winners: dict[tuple[str, str, tuple[tuple[str, str], ...]], Statement] = {}
    cumulative: list[Statement] = []
    for statement in ordered:
        if registry.spec(statement.relation).cardinality is Cardinality.CUMULATIVE:
            cumulative.append(statement)
            continue
        # group_key MUST be passed through here. Omitting it silently reopens the
        # defect where a regrouped view computes liveness on the raw subject and
        # reports a superseded value as current.
        winners[supersession_key(statement, registry, group_key)] = statement  # later overwrites
    # Identity, not equality: two statements can compare equal as frozen
    # dataclasses while being distinct assertions from different sources.
    live = {id(s) for s in winners.values()} | {id(s) for s in cumulative}
    current = tuple(s for s in ordered if id(s) in live)
    superseded = tuple(s for s in ordered if id(s) not in live)
    return current, superseded
```

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/loterio/anaconda3/bin/python3 -m pytest tests/test_facts_projection.py -q`
Expected: PASS, 14 passed

- [ ] **Step 5: Commit**

```bash
git add scene_memory/facts/projection.py scene_memory/facts/__init__.py tests/test_facts_projection.py
git commit -m "feat(facts): projection with per-relation supersession

Grouping and liveness are recomputed from the log rather than maintained, so
regrouping under a different canonicaliser costs nothing and needs no
re-extraction. Superseded statements are kept, never deleted.

Claude-Session: https://claude.ai/code/session_01YKFiRNfSckaEFCs2uWdUzj"
```

---

### Task 5: Budgeted rendering

**Files:**
- Create: `scene_memory/facts/render.py`
- Modify: `scene_memory/facts/__init__.py`
- Test: `tests/test_facts_render.py`

**Interfaces:**
- Consumes: `Statement` (Task 1).
- Produces: `render_statement(statement: Statement) -> str`; `estimate_tokens(text: str) -> int`; `rank(statements: Sequence[Statement], query: str) -> list[Statement]`; `render_budgeted(statements, query, budget_tokens, count_tokens=estimate_tokens) -> tuple[str, tuple[Statement, ...], int, int]` returning `(text, kept, dropped, tokens)`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_facts_render.py`:

```python
"""Fitting memory into a token budget.

The old render_scene emitted every slot in the scene, unranked — about 1300
words whether the caller had room or not. That, not deduplication, is the token
problem: 82.3% of slots hold exactly one value, so there is little to dedup.
"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.facts import Qualifier, Statement, TextSpan  # noqa: E402
from scene_memory.facts.render import (  # noqa: E402
    estimate_tokens,
    rank,
    render_budgeted,
    render_statement,
)

AT = datetime(2026, 7, 30, 12, 0, 0)


def _statement(subject: str, relation: str, obj: str, minutes: int = 0,
               quals: tuple = (), source: str | None = None) -> Statement:
    """`source` is the clause the fact was extracted from. Real statements carry
    one; defaulting it to the bare object would make ranking tests unrealistic,
    since ranking scores the source clause too."""
    span_text = obj if source is None else source
    return Statement(
        subject=subject, relation=relation, object=obj, speaker="user",
        observed_at=AT + timedelta(minutes=minutes),
        provenance=TextSpan(source_id="t1", start=0, end=len(span_text), text=span_text),
        qualifiers=quals,
    )


def test_a_statement_renders_compactly():
    line = render_statement(_statement("user", "lives_in", "Lisbon"))
    assert line == "user lives_in: Lisbon"


def test_qualifiers_are_rendered():
    line = render_statement(_statement(
        "user", "visited", "MoMA",
        quals=(Qualifier("time", "2023-01-08"), Qualifier("participant", "my sister"))))
    assert line == "user visited: MoMA [time: 2023-01-08] [participant: my sister]"


def test_ranking_puts_query_relevant_statements_first():
    """The query shares no vocabulary with the terse triple 'user lives_in
    Lisbon' — only with the clause it came from. That is the realistic case and
    the reason _document scores the source text."""
    statements = [
        _statement("user", "owns", "a bicycle", source="I own a bicycle"),
        _statement("user", "lives_in", "Lisbon", source="I live in Lisbon"),
    ]
    assert rank(statements, "where does the user live")[0].object == "Lisbon"


def test_ranking_falls_back_to_the_triple_without_a_source_clause():
    """FieldRef-provenance facts have no span text; they must still rank."""
    statements = [_statement("user", "owns", "a bicycle"),
                  _statement("user", "lives_in", "Lisbon")]
    assert rank(statements, "lisbon")[0].object == "Lisbon"


def test_ranking_is_deterministic():
    statements = [_statement("user", "owns", "a bicycle"),
                  _statement("user", "lives_in", "Lisbon")]
    assert rank(statements, "lisbon") == rank(statements, "lisbon")


def test_rendering_never_exceeds_the_budget():
    statements = [_statement("user", "owns", f"item number {n}") for n in range(50)]
    text, kept, dropped, tokens = render_budgeted(statements, "item", budget_tokens=20)
    assert tokens <= 20
    assert len(kept) + dropped == 50


def test_dropped_is_reported_not_hidden():
    """Silent truncation is untrustworthy in the same way a hallucination is."""
    statements = [_statement("user", "owns", f"item {n}") for n in range(10)]
    _, kept, dropped, _ = render_budgeted(statements, "item", budget_tokens=8)
    assert dropped > 0
    assert dropped == 10 - len(kept)


def test_a_generous_budget_keeps_everything():
    statements = [_statement("user", "owns", f"item {n}") for n in range(5)]
    _, kept, dropped, _ = render_budgeted(statements, "item", budget_tokens=10_000)
    assert (len(kept), dropped) == (5, 0)


def test_a_zero_budget_returns_nothing_rather_than_raising():
    statements = [_statement("user", "lives_in", "Lisbon")]
    text, kept, dropped, tokens = render_budgeted(statements, "live", budget_tokens=0)
    assert (text, kept, dropped, tokens) == ("", (), 1, 0)


def test_an_empty_store_renders_empty():
    assert render_budgeted([], "anything", budget_tokens=100) == ("", (), 0, 0)


def test_a_custom_token_counter_is_honoured():
    statements = [_statement("user", "lives_in", "Lisbon")]
    _, kept, _, _ = render_budgeted(statements, "live", budget_tokens=3,
                                    count_tokens=lambda text: len(text))
    assert kept == ()


def test_the_returned_text_never_busts_the_budget_under_a_real_counter():
    """Regression. Costs were summed per line while the text is joined with
    newlines, so the returned string exceeded the budget by one separator per
    extra line — invisible under the default whitespace counter, real under any
    tokenizer that charges for '\\n'."""
    statements = [_statement("user", "owns", obj) for obj in ("aaa", "bbb", "ccc", "ddd")]
    for budget in range(1, 40):
        text, kept, dropped, tokens = render_budgeted(
            statements, "owns", budget_tokens=budget, count_tokens=len)
        assert len(text) <= budget, f"budget {budget}: returned {len(text)} chars"
        assert tokens == len(text), f"budget {budget}: reported {tokens}, actual {len(text)}"
        assert len(kept) + dropped == len(statements)


def test_a_negative_budget_is_rejected():
    """No return value can satisfy `tokens <= budget` for a negative budget, so
    fail loudly instead of returning something that violates the contract."""
    import pytest
    with pytest.raises(ValueError):
        render_budgeted([], "anything", budget_tokens=-1)


def test_a_field_ref_statement_ranks_without_a_span():
    """FieldRef provenance genuinely has no `.text`. The previous test claimed
    to cover this but used the TextSpan helper, so the path never ran."""
    from scene_memory.facts import FieldRef
    tool_fact = Statement(
        subject="config.yaml", relation="sha256", object="abc123", speaker="tool",
        observed_at=AT, provenance=FieldRef(source_id="tool:read#3", path="result.path"))
    prose_fact = _statement("user", "lives_in", "Lisbon", source="I live in Lisbon")
    ordered = rank([tool_fact, prose_fact], "sha256 of the config")
    assert ordered[0].object == "abc123"
    text, kept, _, _ = render_budgeted([tool_fact], "sha256", budget_tokens=50)
    assert "abc123" in text


def test_estimate_tokens_counts_whitespace_words():
    assert estimate_tokens("user lives_in: Lisbon") == 3
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/loterio/anaconda3/bin/python3 -m pytest tests/test_facts_render.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'scene_memory.facts.render'`

- [ ] **Step 3: Write minimal implementation**

Create `scene_memory/facts/render.py`:

```python
"""Turning statements into prompt text that fits a budget.

Ranking is BM25 because it is the measured winner on this data: recall@5 0.966,
and the vector retriever lost by 0.469 recall@1. Do not replace it with
embeddings without a measurement.
"""
from __future__ import annotations

import math
from typing import Callable, Sequence

from ..text import tokenize
from .types import Statement

_K1 = 1.5
_B = 0.75


def render_statement(statement: Statement) -> str:
    """One compact line. Emits the extracted value only — never a
    matcher-inflated one; that is what cost the old pipeline its compression."""
    qualifiers = "".join(f" [{q.kind}: {q.value}]" for q in statement.qualifiers)
    return f"{statement.subject} {statement.relation}: {statement.object}{qualifiers}"


def estimate_tokens(text: str) -> int:
    """Whitespace word count. Deliberately dependency-free — hosts that care
    pass their model's real counter to `render_budgeted`."""
    return len(text.split())


def _document(statement: Statement) -> str:
    """What BM25 scores against — deliberately NOT what gets rendered.

    Includes the provenance span text, i.e. the source clause the fact came
    from. A terse `subject relation object` triple shares almost no vocabulary
    with a natural-language question ("where does the user live" vs
    "user lives_in Lisbon" overlap on `user` alone), so ranking on the triple
    alone is far weaker than the recall@5 0.966 that justified BM25 — that
    figure was measured over session PROSE. The source clause gives that prose
    back at zero token cost, because rendering still emits only the triple.

    FieldRef provenance (tool results) carries no span text, so those rank on
    the triple alone and will sit lower for conversational queries."""
    qualifiers = " ".join(q.value for q in statement.qualifiers)
    source = getattr(statement.provenance, "text", "")
    return (f"{statement.subject} {statement.relation} {statement.object} "
            f"{qualifiers} {source}")


def rank(statements: Sequence[Statement], query: str) -> list[Statement]:
    """BM25, highest first. Ties break on recency then confidence, so the order
    is total and the output is reproducible."""
    if not statements:
        return []
    docs = [tokenize(_document(s)) for s in statements]
    n = len(docs)
    avgdl = sum(len(doc) for doc in docs) / n if n else 0.0
    frequency: dict[str, int] = {}
    for doc in docs:
        for term in set(doc):
            frequency[term] = frequency.get(term, 0) + 1

    query_terms = tokenize(query)
    scored: list[tuple[float, int, Statement]] = []
    for index, (statement, doc) in enumerate(zip(statements, docs)):
        counts: dict[str, int] = {}
        for term in doc:
            counts[term] = counts.get(term, 0) + 1
        length = len(doc)
        score = 0.0
        for term in query_terms:
            if term not in counts:
                continue
            df = frequency[term]
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
            tf = counts[term]
            denominator = tf + _K1 * (1 - _B + _B * length / avgdl) if avgdl else 1.0
            score += idf * (tf * (_K1 + 1)) / denominator
        scored.append((score, index, statement))

    scored.sort(key=lambda row: (-row[0],
                                 -row[2].observed_at.timestamp(),
                                 -row[2].confidence,
                                 row[1]))
    return [statement for _, _, statement in scored]


def render_budgeted(statements: Sequence[Statement], query: str, budget_tokens: int,
                    count_tokens: Callable[[str], int] = estimate_tokens,
                    ) -> tuple[str, tuple[Statement, ...], int, int]:
    """(text, kept, dropped, tokens). Never exceeds the budget; reports what
    did not fit rather than truncating silently.

    The cost is measured on the JOINED candidate, not as a sum of per-line
    costs. Those differ: the returned text separates lines with newlines, and a
    real tokenizer spends a token on each one. Summing per-line costs
    under-reports by the separator overhead and returns a string that busts the
    budget — silently, since the caller trusts `tokens <= budget_tokens` as
    proof the prompt fits. The default `estimate_tokens` hides this (newlines
    are free under a whitespace split), which is exactly why the bug survived
    its first test pass. Tokenizers are not additive in general:
    `count_tokens(a) + count_tokens(b) != count_tokens(a + "\n" + b)`."""
    if budget_tokens < 0:
        raise ValueError(f"budget_tokens must be >= 0, got {budget_tokens}")
    ordered = rank(statements, query)
    kept: list[Statement] = []
    lines: list[str] = []
    used = 0
    for statement in ordered:
        candidate = "\n".join(lines + [render_statement(statement)])
        cost = count_tokens(candidate)
        if cost > budget_tokens:
            continue          # a shorter later statement may still fit
        lines.append(render_statement(statement))
        kept.append(statement)
        used = cost
    return "\n".join(lines), tuple(kept), len(ordered) - len(kept), used
```

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/loterio/anaconda3/bin/python3 -m pytest tests/test_facts_render.py -q`
Expected: PASS, 15 passed

- [ ] **Step 5: Commit**

```bash
git add scene_memory/facts/render.py scene_memory/facts/__init__.py tests/test_facts_render.py
git commit -m "feat(facts): budgeted rendering ranked by BM25

render_scene emitted every slot unranked regardless of the caller's room. This
ranks against the query and emits until the budget is spent, reporting what was
dropped — silent truncation is untrustworthy in the same way a hallucination
is. BM25 because it measured recall@5 0.966 on this data.

Claude-Session: https://claude.ai/code/session_01YKFiRNfSckaEFCs2uWdUzj"
```

---

### Task 6: FactStore.write

**Files:**
- Create: `scene_memory/facts/store.py`
- Modify: `scene_memory/facts/__init__.py`
- Test: `tests/test_facts_store_write.py`

**Interfaces:**
- Consumes: everything from Tasks 1–4.
- Produces: `WriteResult(source_id, at, added, superseded, rejected)`; `FactStore(registry=RelationRegistry(), extractor=None, group_key=default_group_key)` with `.write(source: Source) -> WriteResult`, `.statements -> tuple[Statement, ...]`, `.writes -> tuple[WriteResult, ...]`; module constant `MAX_REJECTED = 1000`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_facts_store_write.py`:

```python
"""Writing facts, and the diff that comes back.

Goal 3 — inspecting how facts change across turns — is satisfied by the write
contract itself: every write reports what it added, what it replaced and what
it refused. There is no separate audit path to keep in sync.
"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.facts import (  # noqa: E402
    Candidate,
    Cardinality,
    Statement,
    StructuredFacts,
    TextSpan,
    TextTurn,
)
from scene_memory.facts.registry import RelationRegistry, RelationSpec  # noqa: E402
from scene_memory.facts.store import FactStore  # noqa: E402

AT = datetime(2026, 7, 30, 12, 0, 0)
FUNCTIONAL = RelationRegistry().with_spec(
    "lives_in", RelationSpec(cardinality=Cardinality.FUNCTIONAL))


class StubExtractor:
    """Returns candidates per turn id. Keeps the store's tests model-free and
    lets a test script several turns without reaching into store internals."""
    name = "stub"

    def __init__(self, by_turn: dict[str, tuple[Candidate, ...]]):
        self._by_turn = by_turn

    def extract(self, turn: TextTurn) -> tuple[Candidate, ...]:
        return self._by_turn.get(turn.id, ())


def _turn(text: str, ident: str = "t1", minutes: int = 0) -> TextTurn:
    return TextTurn(id=ident, text=text, speaker="user", at=AT + timedelta(minutes=minutes))


def _stmt(obj: str, minutes: int = 0, relation: str = "lives_in",
          source: str | None = None) -> Statement:
    """A ready-made Statement for StructuredFacts writes (no extraction)."""
    text = source or obj
    return Statement(
        subject="user", relation=relation, object=obj, speaker="user",
        observed_at=AT + timedelta(minutes=minutes),
        provenance=TextSpan(source_id=f"s{minutes}{text}", start=0,
                            end=len(text), text=text))


def _lisbon_candidate(ident: str = "t1") -> Candidate:
    return Candidate(subject="user", relation="lives_in", object="Lisbon",
                     span=TextSpan(source_id=ident, start=10, end=16, text="Lisbon"))


def test_a_grounded_candidate_is_stored():
    store = FactStore(registry=FUNCTIONAL, extractor=StubExtractor({"t1": (_lisbon_candidate(),)}))
    result = store.write(_turn("I live in Lisbon"))
    assert [s.object for s in result.added] == ["Lisbon"]
    assert len(store.statements) == 1


def test_an_ungrounded_candidate_is_rejected_with_a_reason():
    bad = Candidate(subject="user", relation="lives_in", object="Porto",
                    span=TextSpan(source_id="t1", start=10, end=16, text="Lisbon"))
    store = FactStore(registry=FUNCTIONAL, extractor=StubExtractor({"t1": (bad,)}))
    result = store.write(_turn("I live in Lisbon"))
    assert result.added == ()
    assert len(result.rejected) == 1
    assert "recoverable" in result.rejected[0][1]


def test_a_rejected_candidate_never_enters_the_log():
    bad = Candidate(subject="user", relation="lives_in", object="Porto",
                    span=TextSpan(source_id="t1", start=10, end=16, text="Lisbon"))
    store = FactStore(registry=FUNCTIONAL, extractor=StubExtractor({"t1": (bad,)}))
    store.write(_turn("I live in Lisbon"))
    assert store.statements == ()


def test_the_statement_inherits_the_turns_speaker_and_time():
    store = FactStore(registry=FUNCTIONAL, extractor=StubExtractor({"t1": (_lisbon_candidate(),)}))
    statement = store.write(_turn("I live in Lisbon")).added[0]
    assert (statement.speaker, statement.observed_at) == ("user", AT)
    assert statement.extractor == "stub"


def test_writing_the_same_turn_twice_adds_nothing():
    store = FactStore(registry=FUNCTIONAL, extractor=StubExtractor({"t1": (_lisbon_candidate(),)}))
    store.write(_turn("I live in Lisbon"))
    second = store.write(_turn("I live in Lisbon"))
    assert second.added == ()
    assert len(store.statements) == 1


def test_a_functional_move_is_reported_as_a_supersession():
    extractor = StubExtractor({
        "t1": (_lisbon_candidate(),),
        "t2": (Candidate(subject="user", relation="lives_in", object="Porto",
                         span=TextSpan(source_id="t2", start=10, end=15, text="Porto")),),
    })
    store = FactStore(registry=FUNCTIONAL, extractor=extractor)
    store.write(_turn("I live in Lisbon"))
    result = store.write(_turn("I live in Porto", ident="t2", minutes=10))
    assert len(result.superseded) == 1
    old, new = result.superseded[0]
    assert (old.object, new.object) == ("Lisbon", "Porto")


def test_structured_facts_skip_extraction_and_span_validation():
    """A tool result has no prose to point at."""
    statement = Statement(
        subject="config.yaml", relation="sha256", object="abc123", speaker="tool",
        observed_at=AT,
        provenance=TextSpan(source_id="tool:read#3", start=0, end=6, text="abc123"))
    store = FactStore(registry=FUNCTIONAL)
    result = store.write(StructuredFacts(id="tool:read#3", statements=(statement,), at=AT))
    assert [s.object for s in result.added] == ["abc123"]


def test_writing_text_without_an_extractor_is_an_error():
    store = FactStore(registry=FUNCTIONAL)
    try:
        store.write(_turn("I live in Lisbon"))
    except ValueError as error:
        assert "extractor" in str(error)
    else:
        raise AssertionError("expected ValueError")


def test_a_statement_that_died_in_an_earlier_write_is_not_reported_again():
    """Regression. Comparing each new statement against the whole append-only
    log re-reported Lisbon two writes later, as though Faro had replaced it
    directly. Faro replaced Porto; Lisbon was already gone."""
    store = FactStore(registry=FUNCTIONAL)
    for index, (obj, minutes) in enumerate((("Lisbon", 0), ("Porto", 10), ("Faro", 20))):
        result = store.write(StructuredFacts(
            id=f"w{index}", statements=(_stmt(obj, minutes),), at=AT + timedelta(minutes=minutes)))
    assert [(old.object, new.object) for old, new in result.superseded] == [("Porto", "Faro")]


def test_a_replacement_inside_one_write_is_reported_against_what_was_live():
    """Two new values for one slot in a single write. What was live before is
    Lisbon, what is live after is Faro, so that is the pair. Porto was never
    live and so was never superseded — it appears in `added` only."""
    store = FactStore(registry=FUNCTIONAL)
    store.write(StructuredFacts(id="w0", statements=(_stmt("Lisbon", 0),), at=AT))
    result = store.write(StructuredFacts(
        id="w1", statements=(_stmt("Porto", 10), _stmt("Faro", 20)),
        at=AT + timedelta(minutes=20)))
    assert sorted(s.object for s in result.added) == ["Faro", "Porto"]
    assert [(old.object, new.object) for old, new in result.superseded] == [("Lisbon", "Faro")]
    assert [s.object for s in next(iter(store.groups().values())).current] == ["Faro"]


def test_the_write_diff_agrees_with_the_projection():
    """The invariant behind deriving pairs from the projection: anything the
    write says was superseded must actually be absent from current."""
    store = FactStore(registry=FUNCTIONAL)
    store.write(StructuredFacts(id="w0", statements=(_stmt("Lisbon", 0),), at=AT))
    result = store.write(StructuredFacts(
        id="w1", statements=(_stmt("Porto", 10),), at=AT + timedelta(minutes=10)))
    current = {id(s) for g in store.groups().values() for s in g.current}
    for old, _ in result.superseded:
        assert id(old) not in current


def test_duplicate_candidates_within_one_write_are_deduplicated():
    """Idempotency is by .identity, and the store is the trust boundary for it —
    a redundant extractor must not be able to double-write one fact."""
    store = FactStore(registry=FUNCTIONAL)
    duplicate = _stmt("Lisbon", 0)
    result = store.write(StructuredFacts(id="w0", statements=(duplicate, duplicate), at=AT))
    assert len(result.added) == 1
    assert len(store.statements) == 1


def test_corroboration_from_a_different_span_survives_the_store():
    """Same fact, different source: two statements, not one. Tested end to end
    through write(), not just at the Statement.identity level."""
    store = FactStore(registry=FUNCTIONAL)
    first = _stmt("Lisbon", 0, source="I live in Lisbon")
    second = _stmt("Lisbon", 0, source="Still living in Lisbon")
    result = store.write(StructuredFacts(id="w0", statements=(first, second), at=AT))
    assert len(result.added) == 2
    assert len(store.statements) == 2


def test_a_cumulative_relation_never_reports_a_supersession():
    """No test in this file exercised the CUMULATIVE branch through the store."""
    store = FactStore(registry=FUNCTIONAL)   # `visited` is unregistered -> cumulative
    store.write(StructuredFacts(
        id="w0", statements=(_stmt("MoMA", 0, relation="visited"),), at=AT))
    result = store.write(StructuredFacts(
        id="w1", statements=(_stmt("the Met", 10, relation="visited"),),
        at=AT + timedelta(minutes=10)))
    assert result.superseded == ()
    assert sorted(s.object for s in next(iter(store.groups().values())).current) == \
        ["MoMA", "the Met"]


def test_every_write_is_recorded_for_inspection():
    store = FactStore(registry=FUNCTIONAL, extractor=StubExtractor({"t1": (_lisbon_candidate(),)}))
    store.write(_turn("I live in Lisbon"))
    assert len(store.writes) == 1
    assert store.writes[0].source_id == "t1"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/loterio/anaconda3/bin/python3 -m pytest tests/test_facts_store_write.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'scene_memory.facts.store'`

- [ ] **Step 3: Write minimal implementation**

Create `scene_memory/facts/store.py`:

```python
"""The fact store: an append-only log of grounded statements.

The store object is a thin handle. Its log reference is REPLACED on each write,
never mutated in place, so a failure mid-write cannot leave a half-updated
store — the same discipline SceneMemory already follows.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from .extract import Candidate, Extractor
from .grounding import validate
from .projection import FactGroup, default_group_key, project, supersession_key
from .registry import RelationRegistry
from .types import Cardinality, Source, Statement, StructuredFacts, TextTurn

MAX_REJECTED = 1000


@dataclass(frozen=True)
class WriteResult:
    """What one write changed. This IS the per-turn audit record."""
    source_id: str
    at: datetime
    added: tuple[Statement, ...] = ()
    superseded: tuple[tuple[Statement, Statement], ...] = ()
    rejected: tuple[tuple[Candidate, str], ...] = ()


class FactStore:
    """One store per conversation."""

    def __init__(self, registry: RelationRegistry | None = None,
                 extractor: Extractor | None = None,
                 group_key: Callable[[Statement], str] = default_group_key) -> None:
        self._registry = registry or RelationRegistry()
        self._extractor = extractor
        self._group_key = group_key
        self._statements: tuple[Statement, ...] = ()
        self._writes: tuple[WriteResult, ...] = ()

    @property
    def statements(self) -> tuple[Statement, ...]:
        return self._statements

    @property
    def writes(self) -> tuple[WriteResult, ...]:
        return self._writes

    def groups(self) -> dict[str, FactGroup]:
        """The projection, recomputed from the log."""
        return project(self._statements, self._registry, self._group_key)

    def write(self, source: Source) -> WriteResult:
        if isinstance(source, StructuredFacts):
            accepted, rejected = list(source.statements), []
        else:
            accepted, rejected = self._extract(source)

        known = {statement.identity for statement in self._statements}
        collected: list[Statement] = []
        for statement in accepted:
            if statement.identity in known:
                continue
            known.add(statement.identity)   # also dedupes WITHIN this write
            collected.append(statement)
        fresh = tuple(collected)

        before_live = self._live()
        extended = self._statements + fresh
        superseded = self._supersessions(before_live, extended, fresh)

        result = WriteResult(source_id=source.id, at=source.at, added=fresh,
                             superseded=superseded,
                             rejected=tuple(rejected)[:MAX_REJECTED])
        self._statements = extended                          # replaced, not mutated
        # The write log is NOT capped: one entry per write is already bounded by
        # the conversation, and truncating it would silently shorten changes().
        # MAX_REJECTED bounds only the rejected list, which a misbehaving
        # extractor could otherwise flood within a single write.
        self._writes = self._writes + (result,)
        return result

    def _extract(self, turn: TextTurn) -> tuple[list[Statement], list]:
        if self._extractor is None:
            raise ValueError("FactStore needs an extractor to write a TextTurn")
        accepted: list[Statement] = []
        rejected: list[tuple[Candidate, str]] = []
        for candidate in self._extractor.extract(turn):
            reason = validate(candidate, turn)
            if reason is not None:
                rejected.append((candidate, reason))
                continue
            accepted.append(Statement(
                subject=candidate.subject, relation=candidate.relation,
                object=candidate.object, speaker=turn.speaker, observed_at=turn.at,
                provenance=candidate.span, qualifiers=candidate.qualifiers,
                confidence=candidate.confidence,
                extractor=getattr(self._extractor, "name", "")))
        return accepted, rejected

    def _live(self) -> tuple[Statement, ...]:
        """Statements that are current right now, in projection order."""
        return tuple(statement
                     for group in self.groups().values()
                     for statement in group.current)

    def _supersessions(self, before_live: tuple[Statement, ...],
                       extended: tuple[Statement, ...], fresh: tuple[Statement, ...],
                       ) -> tuple[tuple[Statement, Statement], ...]:
        """Pairs derived from the projection, not from ad-hoc comparison.

        `superseded` here means: the statement WAS live before this write and is
        not live after it, paired with the statement that now holds its
        supersession key. Deriving it from the projection is what keeps the
        write diff and `.groups()` from disagreeing — the earlier version
        compared each new statement against the whole append-only log and got
        both directions wrong. It re-reported statements that died in an
        EARLIER write (Lisbon appearing again two writes later, as though the
        newest value had replaced it directly), and it missed a replacement
        happening within a single write, because the two new statements were
        never compared against each other.

        Note the deliberate difference from `FactGroup.superseded`, which means
        simply "not current". A statement added and immediately outranked
        within the same write was never live, so it appears in `added` and in
        the group's `superseded`, but not in this write's pairs — nothing of
        it was ever replaced."""
        after = project(extended, self._registry, self._group_key)
        live_after = {id(statement)
                      for group in after.values() for statement in group.current}
        winner_by_key = {
            supersession_key(statement, self._registry, self._group_key): statement
            for group in after.values() for statement in group.current}
        fresh_ids = {id(statement) for statement in fresh}

        pairs: list[tuple[Statement, Statement]] = []
        for old in before_live:
            if id(old) in live_after:
                continue                    # still current, nothing replaced it
            winner = winner_by_key.get(
                supersession_key(old, self._registry, self._group_key))
            if winner is not None and id(winner) in fresh_ids:
                pairs.append((old, winner))
        return tuple(pairs)
```

Modify `scene_memory/facts/__init__.py` — add:

```python
from .store import MAX_REJECTED, FactStore, WriteResult
```

and add `"FactStore"`, `"MAX_REJECTED"`, `"WriteResult"` to `__all__`.

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/loterio/anaconda3/bin/python3 -m pytest tests/test_facts_store_write.py -q`
Expected: PASS, 16 passed

- [ ] **Step 5: Run the full suite**

Run: `/home/loterio/anaconda3/bin/python3 -m pytest tests/ -q`
Expected: 1 failed (pre-existing), everything else passing

- [ ] **Step 6: Commit**

```bash
git add scene_memory/facts/store.py scene_memory/facts/__init__.py tests/test_facts_store_write.py
git commit -m "feat(facts): FactStore.write returns the diff

Every write reports what it added, what it superseded and what it refused with
a reason, so per-turn inspectability is structural rather than a feature to
build. Rejected candidates never enter the log. The log reference is replaced
rather than mutated, so a mid-write failure cannot leave partial state.

Claude-Session: https://claude.ai/code/session_01YKFiRNfSckaEFCs2uWdUzj"
```

---

### Task 7: FactStore.recall, history and changes

**Files:**
- Modify: `scene_memory/facts/store.py`
- Modify: `scene_memory/facts/__init__.py`
- Test: `tests/test_facts_store_read.py`

**Interfaces:**
- Consumes: `render_budgeted` (Task 5), `FactStore` (Task 6).
- Produces: `Recollection(text, statements, dropped, tokens)`; `FactStore.recall(query, budget_tokens, count_tokens=None) -> Recollection`; `FactStore.history(subject, relation) -> tuple[Statement, ...]`; `FactStore.changes(since: datetime) -> tuple[WriteResult, ...]`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_facts_store_read.py`:

```python
"""Reading: a budgeted recall for prompting, and two inspection views."""
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.facts import Cardinality, Statement, StructuredFacts, TextSpan  # noqa: E402
from scene_memory.facts.registry import RelationRegistry, RelationSpec  # noqa: E402
from scene_memory.facts.store import FactStore  # noqa: E402

AT = datetime(2026, 7, 30, 12, 0, 0)
FUNCTIONAL = RelationRegistry().with_spec(
    "lives_in", RelationSpec(cardinality=Cardinality.FUNCTIONAL))


def _statement(obj: str, minutes: int = 0, relation: str = "lives_in") -> Statement:
    return Statement(
        subject="user", relation=relation, object=obj, speaker="user",
        observed_at=AT + timedelta(minutes=minutes),
        provenance=TextSpan(source_id=f"t{minutes}", start=0, end=len(obj), text=obj))


def _named(subject: str, obj: str, minutes: int) -> Statement:
    """A statement with an explicit subject, for group_key tests."""
    return Statement(
        subject=subject, relation="lives_in", object=obj, speaker="user",
        observed_at=AT + timedelta(minutes=minutes),
        provenance=TextSpan(source_id=f"s{subject}{minutes}", start=0,
                            end=len(obj), text=obj))


def _store(*statements: Statement) -> FactStore:
    store = FactStore(registry=FUNCTIONAL)
    for index, statement in enumerate(statements):
        store.write(StructuredFacts(id=f"s{index}", statements=(statement,),
                                    at=statement.observed_at))
    return store


def test_recall_fits_the_budget_and_reports_what_it_dropped():
    store = _store(*[_statement(f"item {n}", n, relation="owns") for n in range(20)])
    recollection = store.recall("item", budget_tokens=12)
    assert recollection.tokens <= 12
    assert recollection.dropped == 20 - len(recollection.statements)


def test_recall_prefers_statements_relevant_to_the_query():
    store = _store(_statement("a bicycle", 0, relation="owns"),
                   _statement("Lisbon", 1))
    assert "Lisbon" in store.recall("where does the user live", budget_tokens=50).text


def test_recall_on_an_empty_store_is_empty_not_an_error():
    recollection = FactStore(registry=FUNCTIONAL).recall("anything", budget_tokens=100)
    assert (recollection.text, recollection.statements, recollection.dropped) == ("", (), 0)


def test_recall_shows_only_live_values_of_a_functional_relation():
    """A superseded address must not be presented as current."""
    store = _store(_statement("Lisbon", 0), _statement("Porto", 10))
    text = store.recall("where does the user live", budget_tokens=100).text
    assert "Porto" in text
    assert "Lisbon" not in text


def test_history_returns_every_value_in_order():
    """The superseded value is still inspectable — kept, not deleted."""
    store = _store(_statement("Lisbon", 0), _statement("Porto", 10))
    assert [s.object for s in store.history("user", "lives_in")] == ["Lisbon", "Porto"]


def test_history_of_an_unknown_slot_is_empty():
    assert _store(_statement("Lisbon")).history("user", "eats") == ()


def test_changes_covers_exactly_the_writes_after_an_instant():
    store = _store(_statement("Lisbon", 0), _statement("Porto", 10))
    recent = store.changes(since=AT + timedelta(minutes=5))
    assert [w.source_id for w in recent] == ["s1"]


def test_changes_since_the_beginning_returns_every_write():
    store = _store(_statement("Lisbon", 0), _statement("Porto", 10))
    assert len(store.changes(since=AT - timedelta(minutes=1))) == 2


def test_history_is_not_sensitive_to_write_order_under_a_merging_group_key():
    """Regression. group.subject is ordered[0].subject — an arbitrary member —
    so matching on it made history() return () or the full history depending
    purely on which spelling was written first."""
    canonical = FactStore(registry=FUNCTIONAL, group_key=lambda s: "user|lives_in")
    canonical.write(StructuredFacts(
        id="w0", statements=(_named("the user", "Lisbon", 0),), at=AT))
    canonical.write(StructuredFacts(
        id="w1", statements=(_named("user", "Porto", 5),), at=AT + timedelta(minutes=5)))
    assert [s.object for s in canonical.history("user", "lives_in")] == ["Lisbon", "Porto"]
    assert [s.object for s in canonical.history("the user", "lives_in")] == ["Lisbon", "Porto"]


def test_changes_excludes_a_write_at_exactly_that_instant():
    """Cursor semantics: re-querying with since=<last seen> must not re-return
    the write you already saw."""
    store = _store(_statement("Lisbon", 0), _statement("Porto", 10))
    assert [w.source_id for w in store.changes(since=AT)] == ["s1"]


def test_changes_on_a_store_with_no_writes_is_empty():
    assert FactStore(registry=FUNCTIONAL).changes(since=AT) == ()


def test_a_custom_token_counter_is_honoured_by_recall():
    store = _store(_statement("Lisbon"))
    recollection = store.recall("live", budget_tokens=3, count_tokens=len)
    assert recollection.statements == ()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/loterio/anaconda3/bin/python3 -m pytest tests/test_facts_store_read.py -q`
Expected: FAIL — `AttributeError: 'FactStore' object has no attribute 'recall'`

- [ ] **Step 3: Write minimal implementation**

In `scene_memory/facts/store.py`, add to the imports:

```python
from .render import estimate_tokens, render_budgeted
```

Add after the `WriteResult` dataclass:

```python
@dataclass(frozen=True)
class Recollection:
    """What recall put in front of the model, and what it could not fit."""
    text: str
    statements: tuple[Statement, ...]
    dropped: int
    tokens: int
```

Add these methods to `FactStore`:

```python
    def recall(self, query: str, budget_tokens: int,
               count_tokens: Callable[[str], int] | None = None) -> Recollection:
        """Live facts ranked against the query, rendered up to the budget.

        Only CURRENT values are offered: a superseded address must never be
        presented as though it still held."""
        text, kept, dropped, tokens = render_budgeted(
            self._live(), query, budget_tokens, count_tokens or estimate_tokens)
        return Recollection(text=text, statements=kept, dropped=dropped, tokens=tokens)

    def history(self, subject: str, relation: str) -> tuple[Statement, ...]:
        """Every value this slot has held, oldest first — superseded included.

        Locates the group by finding a MEMBER matching the request, not by
        comparing against `group.subject`/`group.relation`. Those are just
        `ordered[0]`'s fields — an arbitrary representative, whichever statement
        happened to be written first — so matching on them made the result
        depend on write order under a canonicalising `group_key`:

            group_key merges "user" and "the user"
            wrote "the user" first -> history("user") == ()      # false negative
            wrote "user" first     -> history("user") == both

        The whole group is returned by design: `group_key` is what defines
        identity here, so a host that canonicalises two spellings of one person
        gets both spellings' history, which is the point. The `subject`
        argument locates the group; it does not filter within it."""
        wanted = (subject.strip().lower(), relation.strip().lower())
        for group in self.groups().values():
            if any((statement.subject.strip().lower(),
                    statement.relation.strip().lower()) == wanted
                   for statement in group.statements):
                return group.statements
        return ()

    def changes(self, since: datetime) -> tuple[WriteResult, ...]:
        """Every write strictly after `since`."""
        return tuple(write for write in self._writes if write.at > since)
```

Modify `scene_memory/facts/__init__.py` — add `Recollection` to the `.store` import and to `__all__`.

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/loterio/anaconda3/bin/python3 -m pytest tests/test_facts_store_read.py -q`
Expected: PASS, 12 passed

- [ ] **Step 5: Verify coverage meets the project's 80% floor**

Run: `/home/loterio/anaconda3/bin/python3 -m pytest tests/test_facts_*.py --cov=scene_memory.facts --cov-report=term-missing -q`
Expected: `scene_memory/facts` at or above 80%. If `pytest-cov` is unavailable, skip this step and note it in the commit body rather than installing a dependency.

- [ ] **Step 6: Run the full suite**

Run: `/home/loterio/anaconda3/bin/python3 -m pytest tests/ -q`
Expected: 1 failed (pre-existing `test_chat_demo.py`), everything else passing

- [ ] **Step 7: Commit**

```bash
git add scene_memory/facts/store.py scene_memory/facts/__init__.py tests/test_facts_store_read.py
git commit -m "feat(facts): budgeted recall plus history and changes

recall offers only live values ranked against the query and stops at the
budget, reporting what it dropped. history exposes every value a slot has held
including superseded ones, and changes replays the per-turn write log — the two
inspection views the design's third goal asks for.

Claude-Session: https://claude.ai/code/session_01YKFiRNfSckaEFCs2uWdUzj"
```

---

## Self-review

**Spec coverage.** §1 types → Task 1. §2 grounding → Task 2. §3 cardinality → Tasks 3–4. §4 write API → Task 6 (idempotency, mutability, rejected-retention all covered). §5 read API → Task 7. §6 storage/projection → Task 4, with the pluggable `group_key` tested. §7 extractor interface → Task 1. §9 testing table → every row has a test. §10 module layout → matches exactly.

**Deliberately deferred, with reasons:** §8 migration (`Scene`/`Slot` reprojection, retiring `value_repair`) is not in this plan — it touches `scene_memory/eval/`, which the global constraints forbid. It needs its own plan once the store is proven. `MAX_REJECTED` bounds ONLY the rejected list. An earlier draft also capped the write log, which would have silently shortened `changes()` — the very inspection API the design's third goal depends on. Corrected in pre-flight.

**Placeholder scan:** no TBD/TODO, every code step carries real code, no "similar to Task N".

**Type consistency:** `Candidate.span` (not `provenance`) throughout; `Statement.provenance` set from `candidate.span` in `_extract`. `render_budgeted` returns a 4-tuple in Task 5 and is unpacked as 4 values in Task 7. `RelationRegistry.specs` is the public field name, used consistently. `default_group_key` takes a `Statement`; `history()` deliberately does not use it, locating the group by finding a MEMBER statement matching the requested subject and relation. It must not match against `group.subject`/`group.relation` — those are `ordered[0]`'s fields, so under a canonicalising `group_key` the result would depend on write order (verified: querying the spelling written second returned nothing).

**Pre-flight corrections (applied before dispatch):** three places where the plan mandated something a reviewer would rightly flag were fixed — `MAX_REJECTED` no longer double-caps the write log (which would have silently shortened `changes()`), the supersession test no longer pokes `store._extractor` (the stub is keyed by turn id instead), and `history()` no longer builds a throwaway probe `Statement`. Note the pre-flight fix was itself incomplete: matching on the group's own subject/relation made the result depend on write order under a canonicalising `group_key`, corrected later to locate the group by a matching MEMBER statement.
