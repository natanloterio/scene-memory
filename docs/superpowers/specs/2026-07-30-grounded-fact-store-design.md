# Grounded fact store — design

Date: 2026-07-30. Status: **design, approved for planning**. No code written yet.

## Why

Three goals, stated by the project owner:

1. **Fewer tokens** to retrieve memory into a prompt.
2. **More precise** facts.
3. **Easier to inspect how facts change** across turns.

The existing scene layer is closer to (3) than it looks and further from (1)
than it was. This design is grounded in measurements taken 2026-07-30 against
`lme_heldout_s` (see `results/real_benchmarks/AUDIT_2026-07-30.md`):

| finding | measurement | consequence for this design |
|---|---|---|
| Retrieval is not the bottleneck | BM25 recall@5 **0.966**; scene retrieval layer **0.000** lift over BM25 across 4 datasets | Do not build a new retriever. Rank with BM25. |
| Write-side loss dominates | Supplying assistant facts recovered **21 questions, 0 regressions**; session dates were never read at all | `speaker` and `observed_at` become required fields. |
| The triple is lossy | `value_repair.py`: *"o extrator… descarta os modificadores que estavam na MESMA oração… perda de write-side"* | Qualifiers become first-class. |
| Compression regressed for scoring, not information | words/scene **597 → 1287 → 1395**; `SlotValue.obj` is inflated to satisfy a lexical matcher and is *"não é texto para mostrar a ninguém"* | The store carries the extracted value only. |
| Canonicalisation is imperfect, not critical | **7.4%** near-duplicate `(subject, relation)` pairs; **17.7%** of slots hold >1 value | Make grouping cheap to change rather than trying to perfect it. |
| Most facts never change | **82.3%** of slots hold exactly one value | Token cost is a *selection* problem, not a dedup problem. |

## Scope

**In:** the fact store — schema, grounding, supersession, write/read/inspect
APIs, storage and projections.

**Out, deliberately:** the extractor. What turns text into candidate statements
(LLM prompt, distilled model, off-the-shelf OpenIE) is a separate spec. This one
defines the interface it must satisfy. Settling the schema before training
anything is the sequencing decision behind that split: training locks in a target
representation, and the current one is provably lossy.

**Also out:** entity canonicalisation as a research problem. It is a pluggable
function here, not a solved one.

## Non-goals

- Beating any benchmark. LongMemEval cannot settle the question it was used for
  (H1 needs ~2747 paired questions; the corpus has 500).
- Replacing `Scene`/`Slot` immediately. They become a projection.
- Multi-tenant storage, persistence formats, or network APIs.

---

## 1. Types

```python
@dataclass(frozen=True)
class TextSpan:
    source_id: str
    start: int
    end: int
    text: str                     # denormalised for validation and display

@dataclass(frozen=True)
class FieldRef:
    source_id: str                # "tool_call:read_file#3"
    path: str                     # "result.path"

Provenance = TextSpan | FieldRef

@dataclass(frozen=True)
class Qualifier:
    kind: str                     # time | place | participant | manner | instrument
    value: str
    provenance: Provenance | None = None

@dataclass(frozen=True)
class Statement:
    subject: str
    relation: str
    object: str
    speaker: str
    observed_at: datetime
    provenance: Provenance
    qualifiers: tuple[Qualifier, ...] = ()
    confidence: float = 1.0
    extractor: str = ""
```

All frozen, matching the existing `MemoryUnit` / `SlotValue` idiom and the
project's immutability rule.

Three fields are required that are absent or wrong today:

- **`provenance`** — nothing today records where a fact came from.
- **`speaker`** — the frozen v4 extractor took USER facts only; the 56
  `single-session-assistant` questions were the entire H1 deficit.
- **`observed_at`** — a real timestamp from the host. `datasets/lme.py:46` sets
  `ts=session_idx`, which disagrees with the clock on 133/422 items and makes
  `Slot.current` wrong on 234 slots. Requiring a real time fixes this by
  construction instead of by patching a loader.

`Qualifier` is what retires `value_repair`. "I visited MoMA on Jan 8 with my
sister" is `(user, visited, MoMA)` plus `time: Jan 8`, `participant: my sister`
— rather than a bare triple and a module that drags the clause back in.

## 2. Grounding contract

Validated at write time. For a `TextSpan`, given the source text:

1. `source_text[span.start:span.end] == span.text`
2. the word sequence of `normalize(statement.object)` appears as a **contiguous
   sublist** of the word sequence of `normalize(span.text)`

**Amended 2026-07-30, after a review found a false accept.** Condition 2 was
originally "is a substring of", which matches across word boundaries: with the
span `"engineer"`, a hallucinated object of `"gin"`, `"nee"` or even `"e"`
validated as grounded (verified by execution). That defeats the module's stated
purpose and would deflate the rejection-rate metric precisely where short or
truncated values are the failure mode. Token-sequence containment closes it
while preserving the legitimate cases (`"lisbon"` against `"Lisbon"`, `"an
engineer"` against `"an engineer"`).

A consequence, accepted deliberately: a sub-word stem — object `"engineer"`
from span `"engineering"` — is now rejected. That is consistent with this
section's strictness stance, where leniency can be added later but cannot be
withdrawn.

where `normalize` lowercases, strips punctuation and collapses whitespace. The
store owns this normaliser; it does **not** import the eval matcher, because
tying the store to a scorer is the mistake this design exists to undo.

Failing either check **rejects** the statement. Rejections are returned, not
raised — a bad candidate is data, not a crash.

`FieldRef` provenance skips span validation: a tool result has no prose to point
at. This is why `Provenance` is a union — it is what lets one store ingest
conversation turns and structured tool output without a second system.

**Decision:** rejection is the default and there is no quarantine tier in v1.
A `strict=False` mode may be added later if rejection rates prove impractical;
adding leniency later is safe, removing it is not.

## 3. Cardinality and supersession

```python
class Cardinality(StrEnum):
    FUNCTIONAL = "functional"     # one live value; newer SUPERSEDES older
    CUMULATIVE = "cumulative"     # many values; newer ACCUMULATES
```

`Slot.current` today is `argmax(ts)` for every relation, which is right for
`lives_in` and wrong for `visited`: two visits are two events, and calling the
later one a supersession of the earlier is false.

```python
@dataclass(frozen=True)
class RelationSpec:
    cardinality: Cardinality = Cardinality.CUMULATIVE
    identifying_qualifiers: frozenset[str] = frozenset()

class RelationRegistry:
    def spec(self, relation: str) -> RelationSpec: ...
    def with_spec(self, relation: str, spec: RelationSpec) -> "RelationRegistry": ...
```

Supersession key: `(subject, relation, *sorted identifying qualifier values)`.
Applies only to `FUNCTIONAL` relations. `identifying_qualifiers` defaults to
empty, so `lives_in` supersedes on subject+relation alone; a relation like
`salary_at` can declare `{"place"}` so different employers do not overwrite each
other.

**Decision: the default is `CUMULATIVE`.** Defaulting to functional silently
hides facts. A memory that costs extra tokens is recoverable; one that quietly
drops a true fact is not. The extractor may propose a cardinality; the host
registry overrides it.

This is the one genuinely new concept in the design and the one proposed from
reasoning rather than measurement. It is called out as such.

## 4. Write API

```python
@dataclass(frozen=True)
class TextTurn:
    id: str
    text: str
    speaker: str
    at: datetime

@dataclass(frozen=True)
class StructuredFacts:
    id: str
    statements: tuple[Statement, ...]
    at: datetime

Source = TextTurn | StructuredFacts

@dataclass(frozen=True)
class WriteResult:
    source_id: str
    at: datetime
    added: tuple[Statement, ...]
    superseded: tuple[tuple[Statement, Statement], ...]   # (old, new)
    rejected: tuple[tuple[Candidate, str], ...]           # (candidate, reason)
    # Candidate is defined in §7; it is the extractor's pre-validation output.

store.write(source: Source) -> WriteResult
```

**Goal 3 is satisfied by the write contract itself.** Every turn returns exactly
what it added, what it replaced, and what it refused and why. There is no
separate audit path to build or keep in sync.

**Mutability, stated explicitly.** `Statement`s are frozen and never modified;
supersession marks a statement as no longer current *in the projection*, it does
not edit or delete it. The `FactStore` object itself is a thin handle whose
internal log reference is **replaced** on each write, never mutated in place —
matching `SceneMemory`'s *"o estado interno é sempre SUBSTITUÍDO, nunca
mutado"*, so a failure mid-write cannot leave a half-updated store. `write`
returns a `WriteResult`, not a new store; callers keep their handle.

**Idempotency rule.** Two candidates are the same statement when
`(subject, relation, object, provenance)` are equal. Re-writing an identical
turn therefore adds nothing and returns an empty `WriteResult`. Two assertions
of the same fact from *different* spans are distinct statements — that is
corroboration, and the store keeps both.

**Rejected candidates are retained** in the write log so `changes()` can report
them, and are capped at the most recent 1000 per store to bound growth. They are
never part of the projection and never surface in `recall`.

## 5. Read API

```python
@dataclass(frozen=True)
class Recollection:
    text: str                              # rendered, fits the budget
    statements: tuple[Statement, ...]      # what made it in
    dropped: int                           # how many ranked statements did not
    tokens: int

store.recall(query: str, budget_tokens: int, *,
             count_tokens: Callable[[str], int] | None = None) -> Recollection
store.history(subject: str, relation: str) -> tuple[Statement, ...]
store.changes(since: datetime) -> tuple[WriteResult, ...]
```

`recall` is goal 1's lever and does not exist today: `render_scene` emits every
slot in the scene, unranked, ~1300 words, whether the caller has room or not.

Algorithm: rank statements against the query with BM25 over
`subject relation object`, qualifier values, **and the provenance span text**,
then emit in rank order until the budget is spent. Ties break on `observed_at`
descending, then `confidence`.

**Corrected 2026-07-30.** This section originally ranked on the triple alone,
justified by "BM25 measured recall@5 0.966 on this data". That justification did
not transfer: the 0.966 was measured over session **prose**, and a terse
snake_case triple shares almost no vocabulary with a natural-language question —
`"where does the user live"` and `"user lives_in Lisbon"` overlap on `user`
alone, exactly as much as an unrelated statement about a bicycle. Ranking on the
triple alone is therefore far weaker than the figure implies.

Including the span text — the clause the fact was extracted from — restores the
prose BM25 was measured on, at **zero token cost to the output**, because
rendering still emits only the terse line.

Two consequences to keep in view:

- `FieldRef` provenance (tool results) carries no span text, so those statements
  rank on the triple alone and will sit lower for conversational queries.
  Defensible — a tool result rarely answers a conversational question — but it
  is a systematic bias, not a neutral default.
- Ranking quality for this store is still **unvalidated**. Nothing here has been
  measured end to end; the 0.966 belongs to a different task. Budgeted recall is
  the token-efficiency lever, so if ranking is weak the budget is spent on the
  wrong facts. Measuring it deserves its own experiment.

`dropped` is reported rather than hidden. Silent truncation is untrustworthy in
the same way a hallucination is, and the caller needs to know its budget was
binding.

`count_tokens` defaults to a whitespace-based estimate so the library takes no
tokenizer dependency; hosts that care pass their model's real counter.

**Rendering emits `Statement.object` and qualifier values only.** The inflated
`SlotValue.obj` and `value_repair` stay in the eval harness with the lexical
matcher that motivated them.

## 6. Storage and projections

Statements are immutable and carry `observed_at`, so the log *is* the store: an
append-only sequence. Everything else is derived.

```python
group_key: Callable[[Statement], str]     # default: canon(subject) + canon(relation)
```

The slot view is a `groupby` over the log, recomputed rather than maintained.
This buys the event-sourcing property that matters here — **grouping can change
without re-extracting anything.** Given canonicalisation is imperfect (7.4%
fragmentation) but not critical, making it cheap to revise beats trying to
perfect it now. It also sidesteps the fact that the extraction cache has no
content hash (`session_facts.py:155`), so re-extraction is both slow and unsafe.

Recomputation is O(n) per read over the conversation's statements. At the
observed scale — ~40 slots and a few hundred statements per conversation — this
is not worth optimising. If profiling later shows otherwise, memoise the
projection keyed on log length.

## 7. Extractor interface

Defined here, implemented in a later spec.

```python
@dataclass(frozen=True)
class Candidate:
    subject: str
    relation: str
    object: str
    span: TextSpan | None
    qualifiers: tuple[Qualifier, ...] = ()
    proposed_cardinality: Cardinality | None = None
    confidence: float = 1.0

class Extractor(Protocol):
    name: str
    def extract(self, turn: TextTurn) -> tuple[Candidate, ...]: ...
```

The store validates candidates and turns the survivors into `Statement`s. Any
extractor satisfying this Protocol plugs in: today's LLM prompt, a strong LLM
with constrained structured output, a distilled small model, or an off-the-shelf
relation extractor. The grounding contract is what makes them comparable —
**rejection rate becomes the first honest, model-independent quality metric this
project has had.**

## 8. Migration

- `Scene` / `Slot` become a projection over `Statement`s. `SlotValue.obj` and
  `value_repair` move to the eval harness.
- The existing `SceneMemory.remember()` / `.ask()` surface can be reimplemented
  on the store; its semantics (one object per conversation, state replaced not
  mutated) already match.
- No existing published number changes **from the fact store**, because nothing
  in `scene_memory/eval/` is touched by it.

  **Corrected 2026-07-30 after the whole-branch review.** As written this line
  was true of the fact store and false of the branch that carries it. The same
  branch also lands the evaluation instrumentation, which *does* change
  `scene_memory/eval/` — including a default that moves a published number.
  See `results/real_benchmarks/AUDIT_2026-07-30.md` §6. The two bodies of work
  share a branch; only one of them is additive-only, and the claim must be
  scoped to it.

## 9. Testing

TDD, per project rules. Minimum 80% coverage; unit and integration.

| area | tests |
|---|---|
| grounding | exact-span match; object recoverable from span; off-by-one offsets rejected; `FieldRef` skips span checks; rejection carries a reason |
| cardinality | functional supersedes; cumulative accumulates; identifying qualifiers separate two functional statements; unknown relation defaults to cumulative |
| write | `WriteResult` reports added/superseded/rejected exactly; writing the same turn twice is idempotent; a rejected candidate never enters the log |
| recall | never exceeds budget; `dropped` is accurate; empty store returns empty; budget of 0 returns nothing rather than raising; ranking is deterministic |
| history/changes | full value history in observed order; `changes(since)` covers exactly the writes after that instant |
| projection | regrouping with a different `group_key` requires no re-extraction and preserves every statement |

## 10. Module layout

Per the project's many-small-files rule (200–400 lines, 800 max):

```
scene_memory/facts/
    __init__.py      public re-exports
    types.py         TextSpan, FieldRef, Qualifier, Statement, Cardinality
    grounding.py     normalise + validate
    registry.py      RelationSpec, RelationRegistry
    store.py         FactStore: write / recall / history / changes
    projection.py    grouping, supersession
    render.py        budgeted rendering
    extract.py       Candidate, Extractor Protocol
```

## 11. Decisions taken, with the reasoning that could overturn them

1. **Cardinality defaults to cumulative.** Costs tokens; never hides a fact.
   Overturn if rendering budgets prove dominated by event spam.
2. **Ungrounded statements are rejected outright**, no quarantine tier.
   Overturn if measured rejection rates on real extractors are impractically
   high — but measure before loosening.
3. **Cardinality exists at all.** The one concept here argued from reasoning
   rather than measurement. Overturn if a sample of real relations shows the
   functional/cumulative split is rare or unreliably assignable.
4. **BM25 for ranking**, not embeddings. Measured 0.966 recall@5 on this data;
   the vector retriever lost by 0.469 recall@1.

## 11a. Known properties of the immutability fix (2026-07-30)

`RelationRegistry`'s backing store is a `MappingProxyType`, which closes a real
hole — `frozen=True` never stopped `registry.specs[k] = v`. Three consequences a
host embedding this library should know, all verified by execution:

- **Registries cannot be pickled or deep-copied.** `MappingProxyType` is
  unpicklable in CPython, so `pickle.dumps(registry)` and `copy.deepcopy(registry)`
  raise `TypeError`. Nothing consumes registries yet. If a host ever needs to
  persist or multiprocess one, add `__reduce__`; do not revert the proxy.
- **Construction with an explicit dict is not protected.**
  `RelationRegistry({"x": spec}).specs["y"] = spec` succeeds. Only the zero-arg
  default and `with_spec` results are proxied. Pre-existing, not introduced by
  the fix, and worth closing if the constructor becomes public API.
- **Registries are unhashable**, before and after the fix — a frozen dataclass
  derives `__hash__` from its fields and no mapping type is hashable.

## 12. What this does not solve

- **Extraction quality.** The store makes bad facts *detectable* (rejection
  rate, provenance) but does not make the extractor better. That is the next
  spec, and it is where the measured wins have come from.
- **Entity canonicalisation.** Made cheap to revise, not solved.
- **Latency.** Extraction is ~0.66 s/call today. A distilled model is the
  answer, and it comes after the schema is settled — training against a lossy
  target bakes the loss in.
