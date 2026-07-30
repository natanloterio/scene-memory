# H1 resolved: FAIL

Run date: 2026-07-30. This is the re-run `NEXT_PHASE.md` §1 specifies, executed
at HEAD (`bc7207c` + the uncommitted instrumentation) with `--retriever bm25`
passed explicitly on both arms.

## This result is EXPLORATORY, not confirmatory

Two independent reasons, both irreversible:

1. **The held-out set is spent.** All 500 LongMemEval questions have been used
   (78 knowledge-update + 422 non-KU). `lme_heldout_s` was consumed by the
   2026-07-29 run; a second look cannot be confirmatory.
2. **This runs at HEAD, not at the pre-registered commit** `fdd08fe` — 68
   commits and 43 files (+4307/−136) later, much of it inside the evaluation
   path. This measures the *current* pipeline, which is a legitimate question,
   just not the pre-registered one.

## The verdict

H1: *"limite inferior do CI90 de (scene-reader − topk) > −0.03"*. Paired
bootstrap, 10k resamples, seed 42, `results/real_benchmarks/h1_bootstrap.py`.

| population | n | scene | topk | delta | CI90 | H1 |
|---|---|---|---|---|---|---|
| all questions | 422 | 0.2844 | 0.3436 | −0.0592 | [−0.0948, −0.0237] | **FAIL** |
| excluding 30 rubric-gold | 392 | 0.3010 | 0.3673 | −0.0663 | [−0.1046, −0.0306] | **FAIL** |
| vs `topk_rec` (secondary) | 422 | 0.2844 | 0.3649 | −0.0806 | [−0.1161, −0.0450] | **FAIL** |

**H1 fails, and it fails harder than the 2026-07-29 point estimate suggested.**
The failure is not marginal in the way "the CI is wide" would be marginal: the
CI90 *upper* bound is −0.0237, below zero. The scene-reader is not merely
non-inferior-unproven, it is **significantly worse** than the raw reader on this
population. The pre-registered claim — "iguala o leitor cru a ~16× menos
entrada" — is not available.

## Why the gap widened vs 2026-07-29

The old run reported delta −0.0237. This one reports −0.0592. The scene arm did
not move; the raw arm did:

| arm | 2026-07-29 (`fdd08fe`) | 2026-07-30 (HEAD) |
|---|---|---|
| scene-reader | 0.284 | **0.2844** |
| `topk` | 0.308 | **0.3436** |
| `topk_rec` | 0.315 | **0.3649** |

The raw arm ran on **grep** in the old run (recall@5 0.882) and on **bm25** here
(0.960) — the confound `NEXT_PHASE.md` §1 warns about. Correcting it makes the
raw reader stronger and the scene layer look worse. Attribution is not clean,
though: HEAD also differs from `fdd08fe` by 68 commits, so the retriever fix and
the pipeline drift are not separable from these two runs alone.

**Do not read the higher raw-reader numbers as an improvement.** Different
configuration, not a better one.

### A third confound, found 2026-07-30 after this run

The two arms do not get the same output budget. `commands/e2e.py:24` builds its
client with no `bump_num_predict`, so the raw reader runs at the default
`num_predict=32` (`reader/clients.py:20`); `commands/scene_read.py:27` bumps the
scene reader to `READER_MIN_PREDICT` = 64 (`commands/_common.py:19`).

Every H1 comparison in this repo has compared a raw reader capped at 32 output
tokens against a scene reader allowed 64. The asymmetry **handicaps the raw
reader**, and it still won by 0.073 — so the deficit reported here is a lower
bound on the scene layer's gap, not an overstatement. See
`../AUDIT_2026-07-30.md` §2.

## The compression ratio got worse for nothing

| | 2026-07-29 | 2026-07-30 |
|---|---|---|
| scene-reader accuracy | 0.284 | 0.2844 |
| words per scene | ~597 | **~1287** |

Identical accuracy to four decimals, on a scene **2.2× larger**. The 68 commits
of pipeline work (`scene/value_repair.py` and the rest) doubled the scene
without changing a single answer's correctness in aggregate. The headline
compression ratio drops from ~15× to ~7× against the raw reader's ~9 000 words
(that figure is carried over from 2026-07-29 — `e2e` does not re-measure input
size, so it is not independently confirmed here).

This is a regression in the one result that did survive the held-out test.

## Where the loss lives: one category, entirely

Paired, per category, scene − topk:

| category | n | scene | topk | delta |
|---|---|---|---|---|
| multi-session | 133 | 0.278 | 0.271 | +0.008 |
| temporal-reasoning | 133 | 0.135 | 0.113 | +0.023 |
| single-session-user | 70 | 0.743 | 0.686 | +0.057 |
| **single-session-assistant** | **56** | **0.196** | **0.804** | **−0.607** |
| single-session-preference | 30 | 0.067 | 0.033 | +0.033 |
| TOTAL | 422 | 0.284 | 0.344 | −0.059 |

The scene-reader **wins or ties every category except one**. The 56
`single-session-assistant` questions cost it 34 net answers, against a total net
deficit of 25 — the rest of the set is +9 in the scene's favour.

This is the speaker gap, and it is structural, not a tuning failure: the frozen
v4 extractor takes USER facts only (*"EVERY fact **the user** states"*), so
questions about what the assistant said have no chance of being in the scene.
The prereg predicted this in writing ("esperamos... mais fraca em
single-session-assistant — o prompt de extração mira fatos do USUÁRIO por
design"). It did not predict that this one category would be the whole deficit.

### Post-hoc subgroup — read the label

| population | n | delta | CI90 | against the margin |
|---|---|---|---|---|
| excluding `single-session-assistant` | 366 | +0.0246 | [−0.0055, +0.0546] | clears −0.03 |
| only `single-session-assistant` | 56 | −0.6071 | [−0.7143, −0.5000] | — |

**This does not rescue H1.** H1 is defined over all 422 questions and it failed.
The subgroup was chosen after seeing the per-category table, which is exactly the
selection effect the pre-registration exists to prevent. What it legitimately
establishes is a *direction for the next freeze*: if the speaker gap is closed,
non-inferiority becomes plausible for the first time — as a hypothesis to
pre-register and test on fresh data, not as a result.

## What to do next

`scene-read` can now reach the `a1` assistant extractor
(`--assistant-version a1 --gate-assistant`, added 2026-07-30 with
`tests/test_scene_read_assistant_cli.py`), so the speaker gap is measurable on
the H1 arm for the first time. Measuring it on all 422 needs a full a1
extraction pass — the v4x2 cache does not cover a1, so that run is not
pre-paid. A 3-question functional check confirms composition fires: scene grows
~1058 → ~2148 words with `--assistant-version a1`.

Any confirmatory claim still needs a new freeze and a fresh held-out set
(`NEXT_PHASE.md` §2, items 5–6). LongMemEval is exhausted.

## Files

- `scene_read.json` — scene arm, 422 rows, bm25, v4×2
- `e2e.json` — `topk` + `topk_rec`, 422 rows each, bm25, k=5
- `h1_verdict.json` — bootstrap vs `topk` (the pre-registered comparison)
- `h1_verdict_topk_rec.json` — bootstrap vs `topk_rec` (secondary)
