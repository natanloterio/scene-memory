# scene-memory — the research journey

*English translation of [`research-journey.pt.md`](research-journey.pt.md) (the
original working document). The commit history narrates the same story, with
predictions committed before every measurement.*

MVP + benchmark harness for the **scene layer** in agent memory: a memory that
does not just *find* the right fact, but resolves *which version still holds*.
Full spec: `../memoria-longo-prazo-agentes/spec-scene-memory-mvp.md`.
Navigable journey (charts + glossary): `docs/journey.html`.

**Status: consolidated at Stage 2h.** Everything offline (local Ollama),
judge-free metrics, with held-out validation and anti-overfitting guards along
the whole journey.

## Result (the conclusion, up front)

Tested in two regimes, against hard baselines (full-context + lexical search):

| regime · metric | baseline | our architecture | Δ |
|---|---|---|---|
| Real conversation · **scene-reader** (reads the compressed scene) | 0.513 † | **0.615** | **+0.102** · 16× less input |
| Real conversation · **read-time** resolution (drowned) | 0.462 | 0.577 | +0.115 |
| Templated · 32k conflict | 0.773 | **0.833** | +0.060 |
| Real conversation · pure scene, **no reader** (`obj_acc`) | — | 0.513 | ~89% of the reader |
| Real conversation · pure scene · **counting** only | — | 0.632 | ≈ reader |

† same model (gemma4:12b) reading the 5 raw sessions (~9,000 words); the
scene-reader reads the compressed scene (~556 words). Honest caveat: a
*stronger* raw reader (qwen2.5-coder:14b, clean prompt) also reaches 0.615 —
the scene **matches** a strong reader at 16× less input, and beats the *same
model* on raw text (+0.102). The claim is "levels a cheap reader up to a strong
one, at far less input", not "beats every raw reader".

**Verdict:** the scene layer wins in two ways. (1) As a **reading layer**, it
resolves validity and beats the naive baseline (+11.5 pts, matching the
oracle). (2) As **compression**, it turns 123k tokens of conversation into
~550 deconflicted words that a small reader answers **better than reading the
raw text** (+0.102 on the same model, 16× less input) — because the scene
removes exactly the noise that confuses the reader. And there is a
**reader-free** path (0.513, ~89% of the reader) for zero inference cost.
**Retrieval was never the bottleneck** (recall@5 = 1.000 even drowned in 123k
tokens).

## Running

```bash
cd scene-memory
python3 -m scene_memory.cli list
python3 tests/test_core.py                                          # 16 tests
# retrieval (no LLM):
python3 -m scene_memory.cli run --dataset lme_ku_s --retriever bm25 grep vector --k 1 5
# structural scene on real conversation (needs local Ollama + gemma4:12b):
python3 -m scene_memory.cli scene-query-conv --dataset lme_ku_s \
    --resolver-model ollama:gemma4:12b --select-model ollama:gemma4:12b
```

Core in pure stdlib (no `pip install`, no network). Local LLM via Ollama for
extraction/selection; data fetchable via `eval/fetch_*.py`.

## Stage 0 — the pieces on the floor (journey history)

_Below, the starting point. The following stages (§1–§2h) evolve these stubs
into the system measured in the results table above._

| Piece | File | State (at Stage 0) |
|---|---|---|
| Types (MemoryUnit, Example, Scene, Slot) | `scene_memory/types.py` | ok |
| Primary metric `recall@k` + MRR (exact, judge-free) | `scene_memory/metrics/recall.py` | ok |
| Home-grown entity-update probe (12 cases, hand-annotated) | `scene_memory/datasets/probe.py` | ok |
| Retrieval baselines: BM25, grep, vector (offline hashing) | `scene_memory/retrieve/` | ok |
| `scene_stub` — scene-as-query (STUB, no real resolution) | `scene_memory/retrieve/scene_stub.py` | stub |
| Entity resolution (dumb heuristic) | `scene_memory/scene/resolver.py` | stub |
| Harness + CLI + per-category aggregation | `scene_memory/harness.py`, `cli.py` | ok |
| Full-context / LLM seam (E2E) | `scene_memory/baselines/full_context.py`, `reader/` | needs a key |

## Stage 0 result (probe, offline)

Category `update` (the probe's target — a fact is stated and later updated):

| retriever | recall@1 | recall@5 | MRR |
|---|---|---|---|
| bm25 | 0.20 | 0.50 | 0.33 |
| grep | 0.40 | 0.50 | 0.45 |
| vector (hashing) | 0.20 | 0.50 | 0.33 |
| scene_stub | 0.20 | 0.50 | 0.33 |

Category `stable` (fact stated once, no update): recall@1 = 1.00 for all.

**Reading:** lexical/vector retrieval does not rank the **updated** fact above
the old one — that is the problem the scene layer must attack. `scene_stub`
ties BM25, which is the **correct** state before real entity resolution
(Stage 1). The value signal lives in `recall@1` and MRR; `recall@3/5` are less
selective even with padding.

## Honest warnings (known debts)

1. **The probe mixes two difficulties.** Some gold facts are rephrased without
   the query keyword (e.g. "I bought a Honda Civic" for "what car do I have?"),
   so they test a **vocabulary gap** on top of new-vs-old. For a clean H1 test,
   ensure the gold contains the query's key term — then the only way to be
   right is recency/entity, not keyword. _(next probe refinement.)_
2. **`scene_stub` and the resolver are placeholders.** "Scene" numbers are not
   meaningful until real entity resolution (Stage 1) + E1b clears the floor.
   This is flagged in the code.
3. **Vector is an offline hashing embedder** (weak on purpose). Swap in a real
   embedder — and keep it **fixed across all conditions** (MemDelta lesson).
4. **Full-context / E2E need a key.** The LLM seam is wired
   (`reader/base.py`), but `default_client()` returns `EchoClient` without a
   key. End-to-end accuracy (strict judge, FAMA, abstention) lands in
   Stage 0.5.

## The search loop

Searches variations of a parameterized retriever (`retrieve/candidate.py`)
until one **beats the baseline — with a guard against overfitting**.

```bash
python3 -m scene_memory.cli search --dataset probe --target update --guard stable --k 1 --quiet
```

Each variation is a config: `lexical` × `w_r` (**warmth/recency** weight, a
re-ranking multiplier) × `w_e` (entity boost). The baseline (plain BM25) is
the `w_r=w_e=0` point of the same space.

Two guards prevent memorizing the exam:

1. **Paired bootstrap** — a candidate only "wins" if the 90% CI of the
   per-example gain has its lower bound above the margin. Discards lucky gains.
2. **Held-out leave-one-out** — the honest number. For each example, the whole
   search is redone on the others and the chosen config is measured on the
   example it never saw. It estimates the *search procedure*, not a
   cherry-picked config.

### Stage 0 finding (probe)

| | update recall@1 |
|---|---|
| baseline (BM25) | 0.20 |
| **in-sample** (search on the 12 examples) | **0.50** |
| **held-out** (leave-one-out, honest) | **0.40** |

The 0.50 → 0.40 drop is **selection-bias inflation**, quantified. The
**recency/warmth** lever is **real and stable** (9/10 folds chose the strong
recency config) and improves held-out by +0.20 — **but the CI touches 0**:
with n=10 there is no statistical power to claim significance. Right direction
(it is the warmth from the controller diagram); confirmation requires the real
benchmarks.

> **Warning:** "beating performance" on 12 examples is a hypothesis generator,
> not a result. The extreme `w_r=8` exploits the probe's structure (the update
> is always the last mention) and does not fix the vocabulary-gap cases (gold
> without keyword). Confirm on STALE / MemoryAgentBench with a correction for
> multiple comparisons before any claim.

## Tested against MemoryAgentBench (real data)

FactConsolidation (Conflict Resolution), downloaded from HuggingFace via
datasets-server (JSON, no parquet lib). Loader: `datasets/mab.py`.

```bash
python3 eval/fetch_mab.py sh_6k                       # caches offline
python3 -m scene_memory.cli run    --dataset mab_fact_sh_6k --retriever bm25 grep vector --k 1 3
python3 -m scene_memory.cli search --dataset mab_fact_sh_6k --target conflict --guard stable --k 1 --quiet
```

**Metric: retrieval-recall PROXY** (units = the 455+ facts; gold = the
evidence line supporting the gold answer; conflict = same subject+relation
appears with a different value). It is **not** MAB's official accuracy
(`substring_exact_match` of an LLM reader) — it is judge-free and measures
retrieval, which is what we iterate on.

Search-loop result (`conflict recall@1`, held-out leave-one-out):

| scale | n conflict | baseline (BM25) | selected (held-out) | delta | 90% CI | verdict |
|---|---|---|---|---|---|---|
| sh_6k | 74 | 0.811 | **0.946** | +0.135 | [+0.054, +0.216] | **significant** |
| sh_32k | 66 | 0.758 | **0.924** | +0.167 | [+0.061, +0.273] | **significant** |

The winner is `grep` (coarse lexical score → more ties between old/new line →
the recency tie-break resolves them), stable across 66–73/74 folds. The win
**holds and grows** from 6k → 32k; the baseline degrades with scale
(reproducing scale-dependent degradation, arXiv:2605.07313).

### The finding that matters more

Retrieval-recall here is **0.76–0.95**, yet MAB's real end-to-end accuracy
(Mem0) is **~18%**. The giant gap is **not in retrieval — it is in
post-retrieval assembly / reading.** The harness independently reproduced the
conclusion of arXiv:2606.01435 ("the bottleneck is post-retrieval assembly,
not storage or search"). In other words: the right line is almost always
retrievable; systems fail *afterwards*. The next valuable experiment is
**end-to-end** (with an LLM reader) to reproduce the ~18% and test whether
giving the reader an explicit recency/validity signal closes the gap.

### Honest caveats

- Retrieval proxy, not the official metric (that one needs an LLM reader).
- Single-hop only (`sh`); multi-hop (`mh`) and the 64k/262k scales are missing.
- The "win" is BM25 → grep: real and significant, but in the retrieval regime,
  which is **not** where the field fails (the bottleneck is downstream).

## End-to-end: chasing the ~18% (real LLM reader, local via Ollama)

MAB official-style metric (`substring_exact_match`, judge-free). Three
conditions isolate WHERE the reader fails (`eval/e2e.py`):

```bash
python3 -m scene_memory.cli e2e --dataset mab_fact_sh_6k --model ollama:qwen2.5-coder:14b \
    --conditions full topk topk_rec --k 8
```

- **full**: reader sees all 455 facts (full-context baseline).
- **topk**: retrieved top-8 (grep), score order.
- **topk_rec**: the same 8 facts, **chronological** order + the rule "the later
  fact prevails" — the recency signal handed to the reader **by instruction**.
- **topk_resolved**: dedup by (subject, relation) keeping only the newest
  **before** the reader (Zep-style invalidation at read time) — "Fix 2" done
  **structurally**, without relying on the reader obeying a rule.

`conflict` accuracy (n=74 conflicts, sh_6k):

| condition | qwen2.5:0.5b | qwen2.5-coder:14b |
|---|---|---|
| full (455 facts) | **0.149** | 0.446 |
| topk (score order) | 0.608 | 0.014 |
| topk_rec (instruction) | 0.29 | 0.905 |
| **topk_resolved (structural)** | **0.743** | **0.892** |

**Findings:**

1. **We reproduced the ~18%.** The full-context reader (0.5b) scores **0.149**
   on conflict — almost exactly Mem0's ~18% in the field. And it is not
   retrieval (recall was 0.95): it is the reader **drowning in 455 facts**.
2. **The bottleneck is assembly/reading, fixable at read time.** The same
   8-fact selection, presented right, takes conflict from 0.01 to ~0.9.
3. **Structural resolution > instruction, and it is robust to the reader.**
   `topk_resolved` (dedup keep-newest) is best or tied in BOTH models
   (0.743 / 0.892), while `topk_rec` (instruction) only works in the capable
   reader (0.905) and fails in the weak one (0.29, does not follow the rule).
   Removing the conflict **before** the reader does not depend on it obeying
   anything — it is Zep's contradiction-invalidation, validated at read time.
4. **It even beats the parametric prior.** FactConsolidation has
   counter-factual gold (goaltender→synthetic "pesäpallo" vs the real world's
   "ice hockey"). When dedup leaves only the new value, the 14b trusts it
   (0.892) and drops its own prior — structural resolution solves the
   world-knowledge override.

### Real entity resolver (Stage 1) + 32k scale

`scene/resolver_llm.py` replaces the templated `slot_key` with **batched,
cached LLM triple extraction (subject, relation, object)** — the Mem0/Zep
mechanism. Condition `topk_resolved_llm`. Run on the 14b as both reader AND
extractor:

| conflict acc | sh_6k (n=74) | sh_32k (n=66) |
|---|---|---|
| topk (no resolution) | 0.014 | 0.076 |
| topk_resolved (exact heuristic) | **0.892** | **0.909** |
| topk_resolved_llm (real LLM resolver) | 0.878 | 0.848 |
| **LLM resolver accuracy** | **0.473** | **0.470** |

**Findings (the resolution bottleneck, measured):**

1. **On templated data, the exact heuristic beats the LLM resolver** (0.909 vs
   0.848 at 32k). The LLM resolver groups only **~47%** of conflict pairs: as
   it extracts each fact independently, the relation string varies slightly
   ("is associated with the sport of" vs "associated with…") and exact slot
   matching misses ~53%. It is "entity resolution is the bottleneck" (§9)
   turned into a number.
2. **Resolver accuracy is stable across scale** (0.473 → 0.470 from 6k → 32k),
   and the structural-resolution win **holds at 32k** (topk 0.076 → resolved
   ~0.85–0.91).
3. **Honest confound:** the LLM resolver still reaches 0.848 despite 47%
   grouping because, when dedup fails, `resolve_latest` falls back to the
   chronological presentation, which the 14b already uses well
   (topk_rec=0.905). In a weak reader (that does not use chronological order)
   the heuristic-vs-LLM gap would be larger — that is where resolver quality
   really weighs.
4. **What the LLM resolver would need to be worth it:** relation
   canonicalization (controlled vocabulary or embedding clustering) instead of
   exact string match. On templated data the heuristic is already exact; the
   LLM resolver would only pay on paraphrased/non-templated data — which
   FactConsolidation is not.

Bug fixed along the way: the extractor client used `num_predict=32` (Ollama
default), cutting each 40-fact batch to ~1 triple (12/455 extracted). With the
limit adjusted, 2310/2311 at 32k.

Honest cost: on the 0.5b, `topk_resolved` dropped `stable` from 1.0 → 0.885 —
the `slot_key` heuristic sometimes merges too many slots and discards a needed
fact. It is the **entity resolution** bottleneck (§9) showing up: resolution
quality bounds the gain. `slot_key` is a templated stand-in; the real resolver
(Stage 1) reduces that cost.

Caveats: single-hop / 6k / two local models; `gpt-oss:20b` does not run on
`/api/generate` (reasoning format) — skipped. The OpenAI seam exists
(`reader/clients.py`) but was not used (no spending credits without asking).

## Scene builder (Stage 1 — finished)

`scene/scene.py` is the real structure: it ingests facts + triples and
organizes them into **slots** by canonical (subject, relation). Each slot
keeps its values over time; the **current** one is the newest, the old ones
stay **superseded** (not deleted — Zep-style invalidation). It exposes
`current_units()` (the deconflicted view), `slot_of()` (drop-in resolver),
`conflicts()` and `open_slots()`.

The missing piece was **relation canonicalization** (`scene/canon.py`): the
relation collapses to its set of content tokens (copulas/prepositions/articles
out), so "is associated with the sport of" and "associated with the sport of"
land in the same slot **without needing an embedding**. It is the fix for the
47% bottleneck.

**Conflict-pair grouping** (does the resolver hit the slot?):

| | exact match (raw LLM) | **canonicalized (Scene)** | templated heuristic |
|---|---|---|---|
| sh_6k | 0.473 | **0.703** | ~1.00 |
| sh_32k | 0.470 | **0.697** | ~1.00 |

**Resolver quality is the gate — confirmed in the reader** (0.5b, sh_6k,
conflict acc):

| resolution | grouping | conflict acc |
|---|---|---|
| topk (no resolution) | — | 0.608 |
| topk_resolved (heuristic) | ~1.00 | **0.757** |
| topk_resolved_scene (canonical) | 0.70 | 0.635 |
| topk_resolved_llm (raw) | 0.47 | 0.527 |

Conflict accuracy **tracks grouping monotonically**. Canonicalization
recovered +11 points (0.527 → 0.635). Honest notes:

- The **raw LLM resolver (0.527) lands BELOW not-resolving (0.608)** — a bad
  resolver is actively harmful (dedup misses and drags `stable` down).
- On **templated** data, the exact heuristic still wins (groups ~100%). The
  canonical Scene would only pay on **paraphrased/non-templated** data, where
  the heuristic breaks — which FactConsolidation is not. That is the next
  thing to test.
- Token-set canonicalization sometimes **merges too much** (loses
  order/identity), dragging `stable` to ~0.85. Improvements: include the
  canonical subject more carefully, or cluster relations by embedding.

## Non-templated data: LongMemEval (the test that humbles the MAB conclusion)

`datasets/lme.py` loads the LongMemEval **oracle** (real natural
conversation), category **knowledge-update** (78 conflicts, 2 evidence
sessions each: old value + updated). Relaxed matcher (accepts free-form answer
alternatives).

14b reader, conflict/knowledge-update accuracy:

| condition | MAB sh_6k (templated, 455 facts) | LongMemEval KU (real, 2 sessions) |
|---|---|---|
| full / drowning | 0.149–0.446 | **0.590** |
| + recency / resolution | **0.90** | 0.577 (no gain) |

**The finding that closes the stage — and bounds the thesis:**

On the LongMemEval oracle the reader already does 0.59 alone and recency
**adds nothing**. This does not contradict MAB — it **explains** MAB. The
dramatic win there (0.01 → 0.9) came from **two design artifacts of
FactConsolidation** that the LongMemEval oracle does not have:

1. **Drowning:** MAB had 455 facts in context; the oracle has only the 2
   evidence sessions. Without distractors to drown the reader, there is
   nothing to resolve.
2. **Counter-parametric gold:** MAB uses synthetic updates that fight world
   knowledge (goaltender→"pesäpallo"); LongMemEval has plausible real answers
   ("$400,000", "25:50"), so the reader is not fighting its own prior.

**Honest conclusion:** the value of the scene layer / resolution is **real
but regime-dependent** — it pays when the reader is **drowned in
distractors** (MAB's 455 facts, or LongMemEval-S's full 115k-token haystack),
not in the clean oracle setting. The true test of the scene on non-templated
data is **LongMemEval-S with the full haystack** (retrieve the 2 evidence
sessions among ~30–50 distractors, then resolve) — there the drowning returns
and retrieval + resolution should matter again. That is the next undertaking
(`_s` is 278 MB; `_m` 2.7 GB).

And the templated `slot_key`, as expected, **collapses** on conversational
text (there is no "N. subject relation of object" to slice) — only the
semantic resolver (triples + canonicalization) stands a chance in that regime,
but measuring it needs the full haystack so there is something to resolve.

## Stage 2 — the drowning returns (LongMemEval-S) and the real `scene_query`

### 2a. Drowning on real data recovers the recency gain

`datasets/lme.py` now loads **LongMemEval-S** (`lme_ku_s`): full haystack,
**~50 sessions / ~123k tokens per question**, 2 evidence sessions drowned
among ~48 distractors. It is the test the previous stage flagged as decisive.

First, retrieval (no LLM, judge-free) — it is **not** the bottleneck even
drowned: `bm25 recall@1=0.949 recall@5=1.000 MRR=0.971` (grep@1=0.885,
vector@1=0.410). Lexical finds the evidence almost always, even at 123k
tokens.

14b reader, narrowing 50→5 sessions then reading (knowledge-update, n=78):

| condition | LME oracle (2 sessions) | **LME-S (drowned, top-5 of ~50)** |
|---|---|---|
| `topk` (score order) | 0.590 | **0.462** |
| `topk_rec` (chronological + "newest wins") | 0.577 (no gain) | **0.577** (+0.115) |

**Recency pays again — and recovers the oracle level.** In the clean oracle
(2 sessions) recency ordering changes nothing. With the drowning back,
`topk_rec` gives **+0.115** over `topk` and re-finds 0.577 ≈ oracle 0.59.
That is: "Fix 2" (validity at read time) is **proven on real conversational
data**, and the regime dependence diagnosed in the previous stage is now
confirmed in both directions — without drowning it does not help; with
drowning, it helps.

### 2b. `scene_query`: indexing INSIDE the scene (judge-free AND reader-free)

Until here the scene was only a **post-filter** on a BM25 top-k.
`scene/query.py` + `eval/scene_query.py` implement the true path of the
WARMTH diagram: the query maps to a **slot** `(subject, relation)` and
returns `slot.current` **directly** — validity resolved in the index, no
reader to break ties, no top-k. Metric: does the returned fact contain the
gold? (same basis as BM25 top-1, so they are comparable). `None` = abstention
(no slot matched) — counted as an error, never a silent one.

MAB FactConsolidation (14b triple extraction, cached):

| method | 6k conflict (n=74) | 32k conflict (n=66) | 32k stable | abstention |
|---|---|---|---|---|
| `top1:bm25` | 0.811 | 0.773 | 0.941 | 0.000 |
| **`scene-query`** | **0.865** | **0.833** | **1.000** | 0.000 (32k) |
| `scene+fallback` | 0.865 | 0.833 | 1.000 | 0.000 |

The scene-query **never loses** to lexical top-1 and gains more at scale
(more distractors → BM25 top-1 errs more; the scene index is immune to
volume, it goes straight to the slot). At 32k it resolves **all** queries
(0 abstention) and dominates conflict **and** stable.

**Honest caveat (the number that does not inflate):** paired bootstrap, the
scene−top1 delta is **consistently positive but non-significant** — 6k
conflict +0.054 `CI[-0.068,+0.189]`, 32k conflict +0.061 `CI[-0.061,+0.182]`.
Right direction at both sizes and in both categories, but n≤100 (and
questions correlated through the shared pool) cannot nail significance.
Proving it properly would need more MAB context lines. The **mechanism**
works; the **statistical strength** is not there yet.

### 2c. `scene_query` on real conversation — the "gate" is the ceiling (go/no-go)

The test the spec marked as the decision: index INSIDE the scene on
conversational data. Pipeline (`scene/session_facts.py`, `Scene.from_multi`,
unified `resolve_query_heuristic`, `eval_scene_query_conv`): retrieve top-5
sessions → extract user facts from each (query-agnostic, 14b, cached) → build
the multi-slot scene → map the question to a slot by relation overlap →
return `slot.current`. **Reader-free AND judge-free.**

A simplifying discovery: "how many" questions are **not aggregation** — they
are updates of a numeric value ("I've tried **three**… [later] **four**"),
so the same `slot.current` resolves counting and value.

LongMemEval-S, 78 KU (reader-free):

| outcome | n | frac |
|---|---|---|
| **FULL OK** — extracted obj matches gold, no reader | 23 | **0.295** |
| right session, wrong value (extraction gate) | 19 | 0.244 |
| wrong slot (resolution gate) | 27 | 0.346 |
| abstention (third parties without a slot) | 9 | 0.115 |

`scene-query session=0.538 obj=0.295` vs `bm25 top-1 session=0.513`.

**The go/no-go, honestly:**

- **~30% resolves purely by structure** — extract, map, return the current
  value, zero reader, zero context. That is real and non-trivial.
- **But it does not beat the baseline with a reader** (`topk_rec`=0.577,
  §2a). The bottleneck now is the **extraction+resolution gate**, exactly the
  spec §9 risk: wrong slot (0.35) + wrong value (0.24) = ~59%. Many "wrong
  value" cases are the **missed update** (returned "three" bikes instead of
  "four"; "6 months" instead of "9"): extraction did not capture the newest
  fact, so `slot.current` stayed on the old one.
- As a *session selector*, the scene ties BM25 top-1 (0.538 vs 0.513) and
  sits far below recall@5=1.000 — focusing on 1 session would lose recall.

**Conclusion that bounds the thesis:** the scene layer's value depends on the
*extraction* regime, not just drowning. On clean/templated facts (MAB) the
structural index **beats** lexical on conflict. On free-flowing conversation,
triple extraction loses too much fidelity and the structural index does
**not** reach a reader over the retrieved sessions. The gain robust to both
regimes is **validity at read time** (`topk_rec`, keeping the sessions and
signaling recency: +0.115), not the scene as an autonomous answerer.
Improving the gate (extraction/resolution) is what would move the
reader-free number up from 0.30 — that is the next concrete target.

### 2d. Attacking the gate — extraction stops being the ceiling; resolution becomes it

Decomposing the §2c loss (reader-free, initial `obj_acc` 0.295), with a fair
object matcher (`obj_match`: bidirectional + plural stemming + number-word↔
digit, guarded against phrase-gold):

| bottleneck | v1 | after attack |
|---|---|---|
| **extraction ceiling** (some extracted obj == gold) | 0.45 | **0.705** |
| **realized** (`slot.current.obj` == gold) | 0.295 | **0.410** |
| resolution loss (value extracted but wrong slot) | — | 0.27 |
| abstention | 0.115 | 0.038 |

**Attack 1 — recall-focused extraction (`session_facts` v2).** A KU answer is
usually a buried aside ("by the way, I've tried four…") and the update needs
BOTH mentions. The v2 prompt exhaustively extracts asides/quantities/names
with a larger budget. Extraction ceiling **0.45 → 0.705**; realized
**0.295 → 0.397**. Cost: ~35 slots/scene (more noise).

**Attack 2 — fair matcher.** ~5 pts of the "0.40 ceiling" were artifacts
("10-12" vs "10-12 hours", "fridays" vs "Friday", "four" vs "4"). Fixed,
without inflating phrase-gold. Realized **0.397 → 0.410**.

**The bottleneck flipped — and made room.** Extraction stopped dominating;
the loss is now **resolution** (0.27): the value was extracted but the query
mapped to the wrong slot. Crucially, **the ceiling (0.705) passed the reader
(`topk_rec`=0.577)** — the scene HAS the answer in 70% of cases; with perfect
resolution, reader-free scene-query **would beat the reader**.

**Why resolution still loses (honest).** Inspecting the 21 cases: (a)
**update slot-splits** — bereavement `three`|`five`, converse `four`|`six`
land in slots the v2 phrased differently, they do not group, and the
heuristic picks the old value; (b) **ambiguous query→slot** — "obsessed
with"→`obsession` (not `favorite sauce`), "how long have I had my
cat"→`duration with cat` (not `cat owned`=Luna); (c) **partly spurious
ceiling** — "yes"/"no" and numeric substrings match by luck. An **LLM slot
selector** (reads query + relation menu) gave exactly the same 0.410 — no
help. What is missing is robust grouping/entity-resolution (the hard
problem), and tuning it on the 78 would risk overfitting.

**Gate scoreboard:** reader-free `obj_acc` **0.295 → 0.410** (+39% rel.),
extraction ceiling above the reader. The scene layer went from "cannot reach
the reader" to "has the answer but misses the slot" — the next target is slot
grouping, not extraction.

### 2e. Slot grouping — query-time merge

The §2d bottleneck was resolution: the right value lived in a sibling slot
the v2 extractor phrased differently ("...times worn"→four vs "new black
converse worn"→six), and the heuristic picked the slot with the OLD value.
`resolve_query_merged` attacks this **at query time, with scope** — not a
global merge (which would destroy the conflict structure): take the
heuristic's winning slot, join the values of its **siblings** (same canonical
subject, relation-token Jaccard ≥ `merge_sim`) and return the **newest value
of the pool**. Siblings are variants of the SAME relation, so "bikes owned"
does not absorb "road bike miles".

Realized `obj_acc` **0.410 → 0.449** (`session` 0.551, abstention 0.038).
Not knife-edge: `merge_sim` ∈ [0.4, 0.6] gives the same 0.449 (0.3 more
aggressive gives 0.462, 0.7 drops to 0.423). Clean gain: +4 hits, −1.
Segmented, **counting obj=0.526** (near the reader) vs **value obj=0.375** —
numeric updates are cleaner to extract and match.

**The merge's only loss is honest and conceptual:** *"What was my
**previous** personal best time?"* — the merge returned the newest value
(26:30), but the question wants the **superseded** one (27:45).
Resolution-by-recency assumes the query wants the current; questions about
prior state need the slot's history (`superseded`), not `current` — it is the
forgetting-aware axis (FAMA) that the scene stores but `scene_query` does not
yet exploit.

### 2f. Query→slot selection with another local model (gemma4:12b)

The §2e residue was resolution: the right value lived in a slot the lexical
heuristic would not pick ("obsessed with" overlaps `favorite sauce` more than
the right slot `obsession`). Attack: swap the lexical query→slot selector for
a **generalist** (`gemma4:12b`) that reads the question + the relation menu
and picks the slot; the §2e merge resolves recency around it. **Only
selection changes** — extraction stays cached (qwen), so it is 78 cheap
calls.

Trap resolved along the way: `gemma4` is a **reasoning** model and returned
EMPTY responses via `/api/generate` (it spent all of `num_predict`
"thinking"). Fix: `OllamaClient` now sends `think:false` (auto for `gemma*`
models) — then it answers the number in 2 tokens. Without this, the selector
fell back 100% (returning exactly the heuristic's number, masking the real
effect).

Realized **0.449 → 0.474** (abstention 0.000 — gemma always resolves). Clean
wins where the generalist reads semantics better than overlap: `page
number→220` (not "pages per day"), `duration with cat→9 months` (not
"luna"=the cat's name), `bird species→32`. Segmented, **counting obj=0.553**
(was 0.526). Menu shortlisting did not help (top-10 cuts good candidates;
the full menu is better).

### 2g. Gemma for everything — extraction + selection, and an interaction that matters

Swap **extraction** too (not just selection) to `gemma4:12b`. With
`think:false` extraction comes out clean. Isolating the effect (extraction vs
selection), reader-free:

| extraction ↓ · selection → | ceiling | heuristic | gemma |
|---|---|---|---|
| qwen2.5-coder | 0.705 | 0.449 | 0.474 |
| **gemma4:12b** | **0.731** | **0.308** | **0.513** |

**The interaction is the finding, not the isolated number.** Gemma extracts a
higher ceiling (0.731) — but produces more slots (44 vs 35) with wordier
relations, so the **lexical heuristic collapses to 0.308** (worse than
qwen!). The **gemma selector rescues it** and exploits the higher ceiling →
**0.513**. Extraction and resolution are **coupled**: gemma-extraction only
pays with gemma-selection; with a lexical resolver, it regresses. It is not
"gemma extracts better" — it is "gemma-extraction + gemma-selection
**together** are better".

**Gate scoreboard (reader-free, structural):**

| step | `obj_acc` |
|---|---|
| v1 baseline (§2c) | 0.295 |
| v2 recall extraction + fair matcher (§2d) | 0.397 |
| + number-word↔digit | 0.410 |
| + slot grouping (§2e) | 0.449 |
| + gemma4:12b selection (§2f) | 0.474 |
| **+ gemma4:12b extraction (§2g · gemma for everything)** | **0.513** |

**0.295 → 0.513, +74% relative.** Ceiling 0.731, reader `topk_rec` 0.577.
The scene reaches **~89% of the reader's level with no reader at all**; on
counting (0.632) it **nearly matches it**. The residue up to the ceiling
(0.513→0.731) is finer resolution, third-party slots, and the
forgetting-aware axis — no longer extraction.

### 2h. Fixing query→slot — what worked, what did not (honest result)

The post-§2g bottleneck is query→slot resolution (0.218 = 17/78: value in the
scene, wrong slot). Diagnosis of the 17: almost all **split updates** — the
extractor labels the same attribute in non-overlapping ways
(`personal_best_time`→25:50 vs `charity 5k run result`→27:12, similarity
0.00), and selection picks the old slot.

Attempts, measured honestly:

| attack | obj_acc | verdict |
|---|---|---|
| **tokenization bug** (`\w+` treated `personal_best_time` as 1 token) | — | **fixed** (real fix, metric-neutral, no MAB regression) |
| looser merge (Jaccard 0.3) | 0.487 | worse (over-merge) |
| query-anchored pool | 0.449 | worse |
| "newest of the two" ensemble | 0.526 | +1 (noise) |
| confidence-gated ensemble (heuristic when confident) | 0.526 | +1 (noise) |
| **relation normalization** (LLM clustering at build) | **0.500** | **net −1** |

**Conclusion:** the query→slot residue is **not movable** by resolver-side
repair NOR by post-hoc normalization, at n=78. Normalization (§2h) is either
too conservative (does not merge the real splits — 5K stayed 38→38) or
over-merges (pollutes slots: 3 losses vs 2 wins). The root cause is
**extraction inconsistency** — relation labels vary too much for any reliable
repair afterwards. The only real lever is **schema-guided extraction** (a
fixed relation vocabulary at extraction time), a larger change.
`scene/normalize.py` stays as a documented negative experiment, out of the
pipeline.

### 2i. Scene-reader — the scene as COMPRESSION that improves the reader

§2h closed *structural* resolution (pick a slot, return `slot.current`) at
0.513, stuck on multi-facet queries and the inextractable ceiling (0.167 of
gold being phrase/yes-no). New angle (`scene/answer.py`): instead of picking
a slot, let a **small reader read the whole compressed scene** — each slot
with its values in chronological order, ~550 words — and answer, with "the
newest wins, unless the question is about prior state".

Measured, same model (gemma4:12b), same evidence (top-5), only the
representation changes:

| reader reads… | input | accuracy |
|---|---|---|
| structural scene (no reader) | — | 0.513 |
| **raw sessions** (gemma, same model) | ~9,000 wd. | 0.513 |
| raw sessions (qwen-14b, clean prompt) | ~9,000 wd. | 0.615 |
| **compressed scene** (gemma) | **~556 wd.** | **0.615** |

**The scene is a compression that levels a cheap reader up to a strong one.**
Reading the deconflicted/grouped/ordered scene takes gemma from 0.513
(reading raw text) to **0.615** — same model, +0.102, and **16× less input**.
That **matches** a stronger raw reader (qwen-14b, 0.615) using a fraction of
the input: the scene removes the noise that confuses the reader in raw text.
Since it generates free text, it **breaks the inextractable ceiling** (count
0.658, value 0.575); and showing the full history (not just `current`)
solves *prior state* questions for free (forgetting-aware).

Honest caveat: the scene does **not beat** a strong reader on raw text — it
**matches** it at 16× less input. And the fallback to recover the cases the
scene misses is **not worth it**: the oracle union (scene-reader OR raw
qwen-14b) rises to 0.731 (+0.115, the readers are complementary), but
capturing that requires a selector that only knows who was right **by reading
the raw text** — there is no cheap oracle. A realizable judge ensemble
captures only +0.026 (0.641) at 2-3× the cost; left behind.

This is the best answer to "fix query→slot": the winning resolution is not
picking a slot — it is a cheap reader over the compressed scene. There
remains a **reader-free** path (0.513) for zero cost and a **scene-reader**
(0.615) for accuracy. `python3 -m scene_memory.cli scene-read --dataset
lme_ku_s`.

### 2j. Schema-guided extraction (v3) — the mechanism works, the number ties

§2h concluded the query→slot residue would only fall with **schema-guided
extraction**. Tested: `session_facts.py` v3 processes sessions in
chronological order and injects into the prompt the menu of already-extracted
`(subject, relation)`, instructing it to **reuse the exact label** when a
fact updates a known attribute (append → upsert, Mem0/Zep's ADD-vs-UPDATE).
`--version v3` in `scene-query-conv` and `scene-read`; extraction cached
separately.

Structurally the mechanism does what it promises (gemma-everything,
lme_ku_s, n=78):

| | v2 | v3 |
|---|---|---|
| slots/scene | 44.2 | **28.7** (−35%) |
| extraction ceiling | 0.731 | **0.756** |
| `obj_acc` | 0.513 | **0.513–0.538** (two runs) |

And it fixes exactly the §2h diagnostic cases — the `personal_best_time`
exemplar (returns 25:50, not 27:12), Starbucks 120, Ticket to Ride 132 —
**13 fixes in total. But it breaks 11**: with fewer, more consolidated slots,
each selection error costs more ("gym time"→days instead of the hour; "MCU
films"→12 from another slot), and menu anchoring lost 1 ceiling case (the
bereavement "five sessions" update was not extracted). Net: **+0 to +2 hits
≈ noise at n=78** — and the two identical runs differing 0.513 vs 0.538 show
the Ollama selector itself has run-to-run noise of that order (temperature 0
does not guarantee determinism).

**Honest reading:** the §2h root cause (inconsistent labels) is real and v3
fixes it — but the error does not vanish, **it moves**: from "split slot" to
"selection in a consolidated scene". The net gain is indistinguishable from
zero at this n. v3 stays as an option (a 35% smaller scene with an
equal/higher ceiling may pay in the scene-reader, which reads the whole
scene — not measured), and any real advance here needs more data, not more
resolver engineering.

### 2k. Value subset (worktree) — derived yes/no pays; abstention is inert

Attacks on the worst segment (`value` obj=0.400–0.475), measured with
v4+prev-aware:

| condition (reader-free) | overall obj_acc | value (n=40) |
|---|---|---|
| v4 + prev-aware | 0.577 (= reader) | 0.475 |
| **+ yes/no derivation (`--yesno`)** | **0.641** | **0.600** |

- **`--yesno`** (EXPLORATORY): yes/no-shaped question + resolved slot →
  derive polarity from the object (negation → "no", else "yes"). +5 hits —
  the set's 5 yes/no questions. **Serious caveat:** 4/5 golds are "Yes";
  presence→yes exploits the benchmark's bias. Only counts as a mechanism if
  validated on a set with real "No"s.
- **`obj_acc_abs`** (correct-abstention when gold is "not enough info"):
  **inert** — the pipeline with gemma selector + merged fallback has
  abstain=0.000, so it never abstains in the 3 cases where abstaining is
  right. Capturing them would require calibrated abstention (e.g. honoring
  the selector's -1 without fallback) — a new trade-off, not measured.
- 0.641 beats the reader (0.577) and the scene-reader (0.615) — but v4,
  prev-aware AND yesno were all derived from named failures of these SAME
  78: a hypothesis number until validated on never-inspected questions.

### 2l. Fronts 1–3 — calibrated abstention, funnel, scale; and extraction variance as a measurement bottleneck

Three fronts attacked in parallel (gemma + qwen simultaneously on the GPU),
with one meta-finding dominating everything: **re-extracting the same
sessions (identical code) moved obj_acc by ±3 hits** (0.577→0.538) —
extraction variance is larger than the effect of most measured mechanisms.
Answers and results:

| mechanism | result (new cache, comparable base) | verdict |
|---|---|---|
| **2-pass extraction** (`--extract-passes 2`, union w/ distinct seeds) | obj 0.538→**0.577** · obj_abs **0.603** · counting **0.711** | **pays; recommended new default** |
| **calibrated abstention** (`--strict-select`) | obj equal (0.538=0.538) · obj_abs +2 (0.564) | dominates: zero cost |
| slot-reader (micro-reader per slot) | 0.526 vs 0.538 structural | **retired**: generation only pays with the whole scene |
| routed ladder (`route`) | 0.603 — beats structural (+5) w/ half the reads | a **cost** point, not an accuracy one (full scene-reader: 0.641) |
| scene-narrow funnel (`--union-top1`) | recall 0.782 w/ **2.01 sessions** (top-5: 0.808) | ~97% of the ceiling at 40% of the input |
| fixed seed in OllamaClient (42) | — | reduces but does NOT eliminate variance (GPU/batching) |

**MAB at scale (Front 3)** — sh_6k/32k/64k series, paired bootstrap
(`eval/mab_bootstrap.py`), conflict:

| scale | top1 → scene | Δ | 90% CI |
|---|---|---|---|
| 6k | 0.811 → 0.811 | +0.000 | [−0.122, +0.122] |
| 32k | 0.773 → 0.818 | +0.045 | [−0.061, +0.152] |
| 64k | 0.657 → **0.776** | **+0.119** | **[+0.000, +0.239]** |
| pooled (n=207) | 0.749 → 0.802 | +0.053 | [−0.014, +0.121] |

The regime dependence becomes a monotone series: without drowning (6k) there
is nothing to fix; at 64k the baseline collapses and the scene holds
(+0.119, exact borderline). **Formal significance still pending** — the
pooled dilutes with the 6k (no effect by construction); nailing it requires
sh_262k or multiple seeds per scale. Honest caveats: (a) mixed triple
provenance (64k pre-seed, 6k/32k post-seed); (b) the regenerated 6k LOST the
gain it had (0.865→0.811 conflict) — the same extraction variance, now
measured on MAB; (c) the scene-reader also oscillated between caches
(0.615→0.641). Every fine comparison from here on must be made within the
SAME extraction cache, ideally with `x2`.

## §3 — Pre-registered HELD-OUT evaluation: **the central thesis did not pass**

Protocol frozen in `docs/prereg-heldout.md` (commit `f534352`) BEFORE any
run, with hypotheses, margins, α and the explicit commitment to report
failure with the same prominence as a success. Data: the **422 non-KU
questions** of LongMemEval-S (never inspected; all §2c–§2l development used
the 78 knowledge-update) + MAB `sh_262k`. Paired bootstrap 10k, CI90, Holm.

**Scoreboard: 1 of 4 hypotheses passed.**

| hypothesis | pre-registered criterion | result | verdict |
|---|---|---|---|
| **H1** compression | scene-reader ≥ topk − 0.03 (CI90 lower bound) | 0.284 vs 0.308, Δ=−0.024 CI90[−0.059,+0.012] | **FAIL** |
| **H2** scale | Δ(262k) > 0 with CI90 above zero **and** ≥ +0.119 | Δ=+0.064 CI90[−0.051,+0.179] | **FAIL** |
| **H3** abstention | > 1/3 of the 24 `_abs` | 12/24 = 0.500 | **PASS** |
| **H4** counting | structural ≥ scene-reader − 0.03 | 0.086 vs 0.231, Δ=−0.145 CI90[−0.194,−0.097] | **FAIL** |

**H1 — the precise reading.** The point estimate (−0.024) is INSIDE the
−0.03 margin; what fails it is the interval's width (−0.059). That is: we
did not measure inferiority, we measured **lack of power** — n=422 with
accuracies around 0.30 cannot separate 3 points. The pre-registration's own
power forecast (~4-5 detectable points) was optimistic. Reporting this as a
"tie" would be cheating: the criterion I froze myself says FAIL.

**H4 — clean defeat, no alibi.** On KU the structural path BEAT the reader
on counting; on held-out it loses by 14.5 points (0.086 vs 0.231).
`obj_match` demands the verbatim value, and outside KU counting golds are
almost never an isolated number. The structural win was an artifact of the
category we tuned in.

**H3 — passes, with a caveat that weakens the interpretation.** The rate on
`_abs` (0.500) beats the criterion, but the **criterion's premise broke**:
we assumed a base rate of 0.026–0.128 (observed on KU) and on held-out it
is **0.314**. The real signal is 0.500 vs 0.314 — modest discrimination,
not the strong calibration the absolute number suggests.

### Per-category breakdown — and the registered prediction that came true

| category | n | scene-reader | raw topk reader | Δ | structural |
|---|---|---|---|---|---|
| single-session-user | 70 | **0.714** | 0.629 | +0.086 | 0.500 |
| multi-session | 133 | **0.293** | 0.248 | +0.045 | 0.068 |
| single-session-preference | 30 | **0.067** | 0.033 | +0.033 | 0.033 |
| temporal-reasoning | 133 | **0.135** | 0.128 | +0.008 | 0.053 |
| single-session-assistant | 56 | 0.196 | **0.625** | **−0.429** | 0.161 |

The pre-registration predicted in writing: *"we expect the scene strongest
in multi-session and temporal-reasoning, and weakest in
single-session-assistant — the extraction prompt targets USER facts by
design; registering that weakness is part of the test."* **The prediction
came true at both ends.** The scene wins or ties in 4 of 5 categories; the
only defeat is the category the architecture, by declared design, does not
index — and it alone sinks the aggregate.

**EXPLORATORY supplement** (predicted in writing, but NOT a tested
hypothesis — it supports no strong claim): excluding
single-session-assistant, scene-reader **0.298 vs 0.260** for the raw
reader, Δ=**+0.038** CI90[+0.005,+0.071] — it would pass non-inferiority and
even superiority. It is the hypothesis to pre-register in the next cycle,
not a result of this one.

### Cost–accuracy frontier (the pre-registration's outcome metric)

| condition | words read/question | accuracy |
|---|---|---|
| structural (zero reader) | 0 | 0.145 |
| **scene-reader** | **597** | **0.284** |
| raw topk reader | ~9,000 | 0.308 |
| raw topk_rec reader | ~9,000 | 0.315 |

At **15× less input**, the scene-reader delivers 92% of the raw reader's
accuracy. That is a defensible cost trade-off — but it is the weak claim,
not the publishable one, and the pre-registration forbids promoting it from
a failed test.

### Incidents and process honesty

- **Merge mid-run.** A merge of the `palheiros`/`multihop` branches landed
  between the job's steps. Step 1/3 (live process) and 3/3 (e2e path,
  untouched) remained valid; 2/3 (scene-read) ran contaminated code. It was
  **re-executed on a frozen checkout** (`1d39835`) and produced **exactly
  the same 0.284** — the prereg number is confirmed.
- **Instrumentation validation:** the baselines reproduced to the third
  decimal (0.308 and 0.315, both OK), proving e2e-path fidelity.
- **Selector non-determinism discovered:** the conv re-run with cached
  extraction and the same seed gave obj=0.145 (clean run: 0.137) and
  abstain 0.325 (vs 0.282). Slot selection via Ollama is **not reproducible
  across runs** — a ±1-point band, analogous to §2l's re-extraction
  variance. The clean run stands for the prereg; the per-question lines
  (H3/H4) come from the 0.145 realization and are labeled as such.

### What this result means

The scene layer did **not** demonstrate, on held-out data, that it matches a
raw reader reading 15× more text. It demonstrated that (i) cost drops 15×
for ~8% relative accuracy, (ii) it wins in most categories and loses
catastrophically in the only one it does not index by design, and (iii) the
temporal-validity mechanism (`Slot.current`) remains without a measured
error (§haystacks). The honest way forward is not rewriting the hypothesis
until it passes: it is attacking single-session-assistant (extract ASSISTANT
facts), recovering statistical power (larger n or higher accuracies), and
pre-registering again.

### §3b — EXPLORATORY re-test against current code (post-merge)

The pre-registration is spent, so nothing here is confirmatory: a "would
pass" measures that the engineering worked, not significance. We re-ran the
three failed hypotheses on master (haystacks branch: canonicalization,
specificity before recency, stemming; multihop: struct_norm, `by_subject`
index, restricted menu).

**H2 — would pass with room, and now at every scale.** With sibling merge on
(S1), the conflict Δ becomes significant at all four scales:

| scale | top1 | scene | Δ | CI90 |
|---|---|---|---|---|
| 6k | 0.811 | 0.973 | +0.162 | [+0.081, +0.243] |
| 32k | 0.773 | 0.924 | +0.152 | [+0.061, +0.242] |
| 64k | 0.657 | 0.925 | +0.269 | [+0.179, +0.373] |
| **262k** | 0.718 | **0.923** | **+0.205** | **[+0.115, +0.295]** |
| pooled | 0.740 | 0.937 | +0.196 | [+0.151, +0.242] |

Both H2 criteria would pass (CI above zero **and** Δ ≥ +0.119). Important
note: master **without** the merge would not suffice (Δ=+0.115, a hair
below the threshold) — the decisive gain is S1's.

**H1, H3, H4 — nothing moves on LongMemEval.**

| hypothesis | frozen | master | verdict |
|---|---|---|---|
| H1 scene-reader vs topk | 0.284, Δ=−0.024 CI90[−0.059,+0.012] | **0.284, identical** | FAIL in both |
| H3 abstention `_abs` | 12/24 | 12/24 | PASS in both |
| H4 structural (count) | 0.086, Δ=−0.145 | 0.081, Δ=−0.151 | FAIL in both |

The scene-reader changed outcome on **4 of 422 questions** and the
structural on 2 — noise, not effect.

**The mechanical cause, measured.** `denominalize` is called in
`Scene.from_triples` (MAB path) and never in `from_multi` (conversational
path). LLM-free diagnosis over the 21,285 cached triples of the 422
held-out: **only 0.2% have an empty relation** (vs 6–11% on MAB) and
**none** matches the denominalization templates — zero merged slots, zero
resolved values changed.

A conclusion worth registering: **the §haystacks failure mode was
benchmark-specific, and so was the fix.** The conversational extractor
(prompt v4) does not swallow predicates into the subject; LongMemEval's
bottleneck is elsewhere — the one already decomposed in §2g (query→slot
resolution, missed extraction, inextractable golds) plus the
`single-session-assistant` category, which nobody indexes by design.
Transferring the MAB gain to LME **is not a matter of porting the same
fix**.

### §3c — Where the ceiling is: three-layer decomposition (diagnosis, CPU)

To answer "can we improve?" without guessing, we decomposed the 422's error
into retrieval → representation → reading, per category (cache, zero LLM):

| category | n | retrieval | scene carries | scene reads | topk |
|---|---|---|---|---|---|
| multi-session | 133 | 0.511 | 0.496 | 0.293 | 0.248 |
| single-session-assistant | 56 | **0.821** | **0.214** | 0.196 | 0.625 |
| single-session-preference | 30 | 0.333 | 0.167 | 0.067 | 0.033 |
| single-session-user | 70 | 0.814 | 0.771 | 0.700 | 0.629 |
| temporal-reasoning | 133 | 0.331 | 0.271 | 0.143 | 0.128 |
| **TOTAL** | 422 | **0.533** | 0.410 | 0.284 | 0.308 |

Two structural facts: **the retriever's ceiling is 0.533** — in nearly half
the questions the gold does not even reach the top-5, a hard bound for the
scene AND the raw reader; and `single-session-assistant` is an explicit
REPRESENTATION failure (retrieval delivers 0.821, the scene carries 0.214).

**The 75 questions where the scene carries the gold and the reader missed**,
investigated one by one (raw responses in
`results/diagnostico_leitor_subset.json`):

- **Truncation: ruled out.** Zero truncated responses; quadrupling the
  reader's budget (64→256 tokens) recovers 1 of 75.
- **Metric: absolved.** Only 1 of 75 is the matcher refusing a correct
  answer ("18th birthday" vs gold "18"). `substring_match_relaxed` is not
  lying.
- **55 of 75 (73%) are real reading errors** — with a single mechanical
  pattern: COUNTING questions in multi-session where the reader
  **systematically undercounts** (gold 3 → answers 1; gold 5 → 4; gold 3 →
  2). Counting requires scanning and AGGREGATING distinct slots; the scene
  is designed to resolve the validity of ONE slot. It is the same weakness
  H4 measured, now with the mechanism named.
- **19 of 75 (25%) the reader says "not stated"** — and here a
  **self-criticism**: 45 of the 75 golds are ≤4 characters ("3", "18",
  "Sarah"), so "the gold appears in the 597-word scene" has a high false
  positive rate. **The 0.410 in the table above is overestimated** and the
  "75 lost at reading" is inflated. Registered as a limit of the diagnosis
  itself.

**Levers ordered by maximum aggregate gain** (ceiling, not promise):

1. **Aggregation/counting in multi-session** — 33 questions, up to
   **+0.078**. It is RENDERING work (hand the reader grouped, counted
   items), not architecture. The cheapest to test.
2. **ASSISTANT fact extraction** — 34 questions, up to **+0.081**. Changes
   the extraction prompt, which today targets the user by declared design.
3. Reading in temporal-reasoning — 25 questions, up to +0.059, but
   retrieval already caps it at 0.331: touching the reader without touching
   the retriever has a low ceiling.

Together, (1)+(2) would take 0.284 → ~0.44, above the raw reader (0.308) by
a margin that would survive H1. None of this is tested — it is the agenda,
and it needs a new pre-registration on new data to become a claim.

**Lever (1) TESTED AND FAILED** (branch `agregacao`, commit `0023e12`).
Implementation: an "Item counts" block at the end of the scene listing slots
that accumulate distinct items (numeric-value slots excluded — they are
updates, owned by recency) + extended prompt. Paired A/B on the same v4x2
cache:

| set | without tallies | with tallies | Δ |
|---|---|---|---|
| dev KU (78) | 0.628 (count 0.711) | 0.564 (count 0.632) | **−0.064 REGRESSES** |
| held-out (422) | 0.282 | 0.289 | +0.007 (12↑ 9↓ = noise) |

multi-session, the target, moved only +0.015 — far from the +0.078 ceiling.
Failure diagnosis: the undercount does NOT mostly come from items piled in
one slot (what the block lists); items spread across slots with different
relations, and aggregating them would require semantic cross-slot grouping
— a plausible reason §2l already saw the slot-reader tie. On KU, the block
only adds distraction (+195 words) to a reader that was already solving it.
The flag stays (default off, byte-identical render without it); the cheap
reading lever is discarded — what remains is (2), assistant-fact
extraction, which is write-side.

**Lever (2) TESTED AND APPROVED** (branch `assistant-facts`) — in three
iterations worth recording, because each failure named the next mechanism:

| config | target ss-assistant (56) | dev KU (78) |
|---|---|---|
| v4 (baseline) | 0.196 | 0.641 |
| v5 single prompt (both speakers) | 0.500 | 0.590 ✗ |
| v5 + read gate | 0.482 | 0.564 ✗ |
| **v4 + composed a1, gated** | **0.518** | **0.641 by construction** ✓ |

1. **v5 single prompt**: +0.304 on target, but regressed KU — and the read
   gate proved the regression was WRITE-side: the gated KU scene has 441
   words vs the v4's 592 — asking for both speakers made the extractor lose
   ~25% of USER facts. Dilution was only half the diagnosis.
2. **Architectural fix: one extractor per speaker, composition at read
   time.** User facts stay in the intact v4 cache; the `a1` extractor
   (assistant-only) is fetched only when the question addresses it
   (`you/your/assistant`). The gate is surgical on the data: it fires on
   53/56 of the target, 15/30 of preference, and 0/336 of the rest — zero
   regression by construction.
3. **Exploratory aggregate on the 422** (composition: 68 questions
   re-measured + 354 scenes byte-identical to the previous run):

| | scene-reader | raw topk | Δ | CI90 |
|---|---|---|---|---|
| before (v4) | 0.284 | 0.308 | −0.024 | [−0.059, +0.012] |
| **with the lever** | **0.329** | 0.308 | **+0.021** | **[−0.014, +0.057]** |

H1's sign FLIPPED: the scene now beats or ties the raw reader in EVERY
category except ss-assistant (0.518 vs 0.625 — gap closed from −0.429 to
−0.107). Non-inferiority would pass; superiority not yet (lower bound
−0.014). Exploratory numbers — the held-out is spent; it is THIS
configuration (v4+a1 gated) that the next pre-registration should test.

## Next steps (from the spec)

- **Post-held-out cycle (§3):** (a) ASSISTANT fact extraction — the only
  lost category, −0.429, and the one sinking the aggregate; (b) statistical
  power: the 0.03 margin demands much larger n at this accuracy range; (c)
  pre-register the exploratory hypothesis (scene > raw reader outside
  single-session-assistant); (d) a proper H2 requires an **update-chain**
  benchmark (PI-LLM 2506.08184 / DKI 2603.12271), not a haystack — see
  `docs/duplo-diamante-palheiros.md`.
- **§2g residue (decomposed, reader-free):** the biggest recoverable
  bottleneck is **query→slot resolution** (0.218 = 17/78: value in the
  scene, wrong slot) — fixing it takes 0.513→0.731. Then **missed
  extraction** (0.103 = 8/78: value in the gold text, never became a triple)
  raises the ceiling to 0.833. NOT recoverable by obj-match: **0.167**
  (13/78) are inextractable gold (phrase/derived/yes-no) — the metric's
  ceiling, which would only fall by changing the answer representation
  (generate from the slot = mini-reader). Note: third-party slots are only
  2 cases (gemma already extracts nearly everything as "user") — not a
  lever.
- **Forgetting-aware:** exploit `superseded` for prior-state questions.
- **Statistical power on MAB:** more context lines to nail the already
  measured `scene_query` gain (today the CI touches 0, §2b).
- **Stage 0.5:** real LLM provider → full-context and E2E accuracy; real
  embedder.

---

*What happened after this document: the research continued in
`results/extractor_experiment/` — the routed benchmark system that reached
477/500 on the official LongMemEval ruler, above Mastra on all six
indicators. That campaign (arms 1–50, with pre-registered predictions,
falsification bars, ten falsified arms and one retraction) is documented in
[`../results/extractor_experiment/RELATORIO_ARQUITETURAS.md`](../results/extractor_experiment/RELATORIO_ARQUITETURAS.md)
(Portuguese).*
