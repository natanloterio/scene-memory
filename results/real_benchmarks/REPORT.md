# Real benchmark run — scene_memory retrieval layer

Run date: 2026-07-29. Reproduce with:

```bash
python3 results/real_benchmarks/sweep.py             # recall@k / MRR sweep
python3 results/real_benchmarks/paired_bootstrap.py  # CI90 paired bootstrap
```

Metric is the project's judge-free primary metric (`scene_memory/harness.py`):
a retriever ranks the example's units, and recall@k / MRR are computed against
the gold unit ids derived by the dataset loaders. No LLM in this path.

## 1. Prior results in the working tree were invalid

`full_benchmark_evaluation.py`, `improved_benchmark_evaluation.py` and
`benchmark_testing/scripts/run_benchmark_tests.py` do not measure accuracy:

| Problem | Evidence |
|---|---|
| Accuracy hardcoded | `full_benchmark_evaluation.py:105` and `:177` run `correct_answers += 1` unconditionally inside `try`. Any question that does not raise counts as correct. |
| Ground truth never read | `expected_answers` is unpacked at `:165` and never used. |
| "Improved" version still not scoring | `improved_benchmark_evaluation.py:125,188` score `result.value is not None` / `len(result) > 0` — presence of output, not correctness. |
| Context fabricated | All three build the scene from 3–5 hand-written facts unrelated to the datasets, then ask real dataset questions against them. |
| Seeded the wrong answer | MAB `conflict_sh_6k` is a fact-consolidation task; gold for "Which sport is goaltender associated with?" is `pesäpallo`. The script hardcoded `"Goaltender is associated with ice hockey"` and still scored 100%. |
| Not full runs | Slices `[:10]` and `[:5]`, not 500/100. |
| Latency meaningless | ~0.0001 s was measured against a 3-unit graph. |

`benchmark_testing/REAL_BENCHMARK_RESULTS.md` headlines "100% accuracy" at
line 13 while line 165 states "No accuracy scoring: Binary success/failure
metrics only" — the document contradicts itself.

Competitor figures in `COMPREHENSIVE_BENCHMARK_REPORT.md` ("85% vs 65-70% RAG",
"15-20% higher accuracy") have no run behind them: the repo contains no RAG or
MemGPT baseline implementation. `scene_memory/baselines/full_context.py` is the
only baseline and is answer-path only, unwired to a real LLM client.

No LoCoMo dataset exists in the repo — `benchmark_testing/full_benchmarks/locomo`
holds a spec document only. `data/session_facts/` is a 790-file LLM extraction
cache (`*.v4x2.gemma4_12b.json`), not a benchmark dataset.

None of these artifacts are committed; nothing false reached git history.

## 2. `lme_ku` (oracle) cannot discriminate

| dataset | n | units/example | gold/example | gold fraction |
|---|---|---|---|---|
| `lme_ku` (oracle) | 78 | 2 | 2 | **1.000** |
| `lme_ku_s` | 78 | 41–59 | 2 | 0.040 |
| `lme_heldout_s` | 422 | 39–66 | 2 | 0.038 |

In the oracle split every unit is a gold unit, so recall@1..5 = 1.000 for any
retriever, including a random one. The 1.000 row below is a plumbing check with
zero discriminative power, not a result. Reporting the oracle split as a
headline benchmark number overstates the system.

## 3. Retrieval sweep (real data, real gold)

recall@1 / MRR, 4 retrievers × 8 datasets:

| dataset | n | units | bm25 r@1 | grep r@1 | vector r@1 | scene_stub r@1 |
|---|---|---|---|---|---|---|
| lme_ku (oracle, degenerate) | 78 | 2 | 1.000 | 1.000 | 1.000 | 1.000 |
| lme_ku_s | 78 | 41 | 0.949 | 0.885 | 0.410 | **0.949** |
| lme_heldout_s (pre-registered) | 422 | 54 | 0.834 | 0.685 | 0.365 | **0.832** |
| mab_fact_sh_6k | 100 | 455 | 0.860 | 0.960 | 0.820 | **0.860** |
| mab_fact_sh_32k | 100 | 2 310 | 0.820 | 0.930 | 0.760 | **0.820** |
| mab_fact_sh_64k | 100 | 4 580 | 0.770 | 0.940 | 0.720 | **0.770** |
| mab_fact_sh_262k | 100 | 18 332 | 0.760 | 0.840 | 0.580 | **0.770** |
| mab_fact_mh_6k (multi-hop) | 96 | 455 | 0.812 | 0.760 | 0.479 | **0.812** |

Latency is per-query wall time for retrieval only: 1–13 ms for bm25/grep/scene_stub
at small scale, 48–82 ms at 18 332 units, 590 ms for vector at that scale.

## 4. Significance — the scene layer shows no lift

Paired bootstrap, 10 000 resamples, seed 42, CI90 (matching `docs/prereg-heldout.md`):

| dataset | scene_stub − bm25, recall@1 | CI90 | verdict |
|---|---|---|---|
| lme_ku_s | +0.0000 | [+0.000, +0.000] | no difference |
| lme_heldout_s | −0.0024 | [−0.012, +0.007] | not significant |
| mab_fact_sh_6k | +0.0000 | [+0.000, +0.000] | no difference |
| mab_fact_sh_32k | +0.0000 | [+0.000, +0.000] | no difference |
| mab_fact_sh_64k | +0.0000 | [+0.000, +0.000] | no difference |
| mab_fact_sh_262k | +0.0100 | [+0.000, +0.030] | not significant |

This is not a code-path alias. The naive entity boost fires on 47.2% of
(query, unit) pairs and changes the top-5 ordering on 60% of examples — it
reorders non-gold units without moving the gold unit. Measured work, no
measured benefit.

This matches the project's own documentation. `scene_memory/retrieve/scene_stub.py`
states it "will roughly tie BM25 — which is the *correct* pre-resolution
baseline", and that keeping the "no lift yet" result "honest and visible, not
hidden" is deliberate. The Stage-1 entity-resolution bet is untested, not
disproven; this run confirms Stage 0 is where the code says it is.

## 5. Findings that do replicate

- **BM25 beats the vector retriever decisively** on conversational data:
  +0.469 recall@1 on the 422-question held-out set, CI90 [+0.427, +0.510].
  Also wins at 262k scale (+0.180, CI90 [+0.110, +0.250]).
- **grep beats BM25 at recall@1 on MAB** (+0.100 to +0.170, all significant) —
  MAB facts are templated numbered lines where exact matching wins. The
  ordering reverses on LME conversational data, where BM25 wins by +0.149.
  Retriever choice is dataset-shape dependent; no single retriever dominates.
- **Graceful degradation with scale**: BM25 recall@1 falls only 0.860 → 0.760
  from 455 to 18 332 units (40× more distractors).

## 6. Answer path — pilot on the development set

Retrieval recall is not answer accuracy. On the answer path the picture differs:

| condition | accuracy | context |
|---|---|---|
| `topk` (raw reader) | 0.487 | ~9 000 words |
| `topk_rec` | 0.462 | ~9 000 words |
| `scene-reader` | **0.641** | ~1 317 words |

n=78, `lme_ku_s`, `gemma4:12b` both sides. The scene layer adds nothing to
*retrieval* (§4) but appears to help *reading* — separable claims, and only the
second is alive.

**This is the development set.** The prereg states all development was tuned on
these same 78 knowledge-update questions, so +0.154 is exactly the figure the
held-out protocol exists to check. Not evidence. The CLI emits aggregates only,
so no paired CI is available from these outputs.

## 7. Pre-registration integrity

The prereg freezes the pipeline at `f534352` and states "qualquer desvio
invalida o teste". HEAD is 71 commits later, with **45 files / +4329 −138**
inside the evaluation path — `eval/sq_reader.py`, `eval/sq_shared.py`,
`eval/sq_slot.py`, `scene/query.py` (+318), and a new `scene/value_repair.py`
(+176) that runs between extraction and scene. **Running the protocol at HEAD
is not the pre-registered test.**

Two apparent contradictions resolved in the prereg's favour:

1. `--extract-passes` does not exist at `f534352`, yet the frozen command
   requires it. Resolved: commit `b7cedb4` ("habilitadores do benchmark
   held-out") is the sanctioned enabler the prereg permits. Its diff is 23
   lines — the `--extract-passes` flag, the `lme_heldout_s` and
   `mab_fact_sh_262k` loaders, and plumbing. It touches no reader logic,
   prompt, or selection rule.
2. The v4x2 extraction cache was built by current code. Resolved: `_SYS_V4` and
   its token budget are byte-identical between `f534352` and HEAD; the diff only
   *adds* a separate `_SYS_A1` extractor and a `cache_dir` parameter, and the
   cache-name scheme is unchanged. The cache is valid at the freeze.

The valid run point is therefore **`fdd08fe`** (freeze + enablers + the H3
amendment), which is 68 commits behind HEAD. The held-out protocol was executed
there, from a detached worktree with `data/` symlinked — the prereg's
"habilitadores neutros de carga de dados". Results in `prereg/`.

## 8. Held-out results (the pre-registered test)

Run at `fdd08fe`, commands verbatim from the prereg. `lme_heldout_s` n=422,
`gemma4:12b` both sides; MAB with `qwen2.5-coder:14b`.

### LongMemEval held-out

| method | accuracy | context |
|---|---|---|
| `topk_rec` (raw reader) | 0.315 | ~9 000 words |
| `topk` (raw reader) | 0.308 | ~9 000 words |
| `scene-reader` | 0.284 | **~597 words** |

Raw reader by category (`topk`): single-session-user 0.629,
single-session-assistant 0.625, multi-session 0.248, temporal-reasoning 0.128,
single-session-preference 0.033.

Slot-selection leg: `scene-query` session accuracy 0.289 vs `top1:bm25` 0.434
(−0.145), abstaining on 32.2%. Its obj accuracy 0.147 vs 0.000 is not a
head-to-head — BM25 has no object-extraction step, so 0.000 is definitional.

### MAB FactConsolidation, paired bootstrap (10k, CI90)

| scale | conflict Δ (scene − top1) | CI90 | verdict |
|---|---|---|---|
| sh_6k | +0.000 | [−0.122, +0.122] | touches 0 |
| sh_32k | +0.045 | [−0.061, +0.152] | touches 0 |
| sh_64k | +0.119 | [+0.000, +0.239] | touches 0 |
| sh_262k | +0.064 | [−0.051, +0.179] | touches 0 |
| **pooled** | +0.056 | [+0.000, +0.112] | touches 0 |

### Verdicts

**H2 — scale: FAILS, on both conditions.** It required Δconflict at 262k > 0
with CI90 above zero (actual CI90 [−0.051, +0.179], touches 0) *and*
Δ(262k) ≥ Δ(64k) = +0.119 (actual +0.064). The scaling story also breaks
monotonicity: +0.000 → +0.045 → +0.119 → +0.064. 64k was the peak, and 262k
regressed from it.

**H1 — compression: NOT ESTABLISHED, and cannot be evaluated from this run.**
The point estimate is scene-reader − topk = **−0.024**, which clears the −0.03
margin by 0.006. But the pre-registered criterion is *"limite inferior do CI90
de (scene-reader − topk) > −0.03"* — the CI90 **lower bound**, not the point
estimate. The CLI emits aggregates only; no per-example rows were captured, so
the paired CI cannot be computed from these outputs. At n=422 with Δ=−0.024, a
lower bound above −0.03 is unlikely. **Do not report H1 as passed.** Resolving
it requires re-running `scene-read` and `e2e` with per-example capture
(~45 min); that run is exploratory, since the held-out set is now spent.

### What actually holds

No significant advantage for the scene layer appears anywhere in the held-out
data — not in retrieval (§4), not in slot selection, not in MAB at any scale.

The one durable engineering result is the compression ratio: the scene-reader
answers within **0.024** of the raw reader while feeding it ~597 words instead
of ~9 000 — roughly **15× less context**. That is a real efficiency finding and
it survives the held-out test as a point estimate. It is not the
statistically-established non-inferiority H1 asked for.

The dev set was misleading in *direction*, not just magnitude: it reported
scene-reader 0.641 vs topk 0.487 (+0.154); held-out reports 0.284 vs 0.308
(−0.024). This is exactly the selection effect the pre-registration was built
to catch, and it caught it.
