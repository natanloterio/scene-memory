# Speaker gap closed: scene-reader 0.3315 → 0.3904

Run 2026-07-30. `scene-read --version v4 --extract-passes 2 --retriever bm25
--assistant-version a1 --gate-assistant`, 7.5 min (68 questions needed uncached
a1 extraction; the gate spared the other 354).

Prediction registered **before** the run: `../a1_prediction.json`.

**EXPLORATORY.** The held-out set is spent and this runs at HEAD, not the
pre-registered commit. See `../h1_rerun/VERDICT.md` for both reasons.

## Result

Paired against the frozen baseline `../h1_rerun2/scene_read.json`, same 356
scoreable questions.

| | n | baseline | a1 gated | topk | delta |
|---|---|---|---|---|---|
| **overall (scoreable)** | 356 | 0.3315 | **0.3904** | 0.4045 | **+0.0590** |
| single-session-assistant | 56 | 0.196 | **0.571** | 0.804 | **+0.375** |
| multi-session | 131 | 0.282 | 0.282 | 0.275 | +0.000 |
| temporal-reasoning | 99 | 0.182 | 0.182 | 0.152 | +0.000 |
| single-session-user | 70 | 0.743 | 0.743 | 0.686 | +0.000 |

Paired bootstrap, 10k, seed 42: **delta +0.0590, CI90 [+0.0393, +0.0815]**.
Lower bound above zero — **accepted** by the loop's own criterion.

**Zero regressions.** No question that was correct before became wrong.

## Why this one is believable

**The control had zero drift.** 303 scoreable questions where
`wants_assistant_facts` does not fire get a byte-identical scene, so any change
there would be LLM nondeterminism. **0 of 303 changed.** The noise floor is
literally zero, so every observed change is attributable to the intervention.

**The prediction was registered first and located the effect exactly.** 34 ids
were named in advance as "gated, scoreable, scene wrong, raw reader right — the
information demonstrably exists and only the scene lacks it." Result:

- **21 of 34 predicted ids flipped to correct (62%)**
- gated scoreable went 11 → 32 correct: **+21 net, entirely inside the
  predicted set**
- **zero unpredicted gains, zero losses**

Magnitude was over-predicted; direction and location were exact. The 13 that did
not flip are where the a1 extractor still misses the assistant fact — the
remaining, real part of the speaker gap.

## Effect on H1

| | delta | CI90 | vs −0.03 margin |
|---|---|---|---|
| before (`h1_rerun2`) | −0.0730 | [−0.1152, −0.0337] | FAIL, and significantly worse |
| **after a1 gated** | **−0.0140** | **[−0.0506, +0.0225]** | **FAIL, but no longer significant** |

H1 still does not pass: the criterion is a CI90 lower bound above −0.03 and the
bound is −0.0506. But the character of the failure changed. Before, the CI
excluded zero — the scene reader was *significantly worse* than the raw reader.
Now the CI **includes zero**: the two are statistically indistinguishable, and
the point estimate (−0.014) sits inside the non-inferiority margin. What is
missing is precision, not performance.

The prereg predicted this weakness in writing a month before it was measured
(*"esperamos... mais fraca em single-session-assistant — o prompt de extração
mira fatos do USUÁRIO por design"*). Closing it recovered almost exactly the
deficit `../h1_rerun/VERDICT.md` localized to that category.

## Caveats that must travel with these numbers

1. **The comparison arm is handicapped.** `topk` runs at `num_predict=32`, this
   arm at 64 (`../AUDIT_2026-07-30.md` §2). The asymmetry favours the scene
   reader, so the true gap is wider than −0.0140. This confound must be fixed
   before the H1 comparison is re-run; it now matters, because the result is
   close enough for 32 tokens of output budget to decide it.
2. **Compression got worse again.** 1287 → **1395 words/scene** (+8%), against
   the raw reader's ~9000–10300. The ratio is now ~7.4×, down from the ~15×
   originally published. The scene layer is converging on the raw reader's
   accuracy partly by converging on its size.
3. **3 of the 56 assistant questions are unreachable.**
   `wants_assistant_facts` fires on 53; the other 3 cannot improve by this
   mechanism.
4. **15 gated questions are rubric-unscoreable** and excluded, so the gate did
   real extraction work that no metric can see.

## What this does and does not establish

Establishes: the single-session-assistant deficit was a **write-side omission**,
not a reading failure — the v4 extractor takes USER facts only, and supplying
assistant facts recovers 21 of 34 identified questions with no collateral
damage. That is a mechanism, confirmed by a pre-registered prediction against a
zero-drift control.

Does not establish: non-inferiority. H1 fails. And this is exploratory on a
spent dataset — the result is a hypothesis worth pre-registering on fresh data
(LoCoMo, `../NEXT_PHASE.md` item 5), not a confirmatory finding.
