# The first unconfounded H1 — and why H1 cannot be settled here

Run 2026-07-30. `e2e --conditions topk topk_rec --k 5 --retriever bm25
--num-predict 64`, 38 min. Compared against the a1 scene arm
(`../a1_gated/scene_read.json`).

This is the **first H1 comparison in this repo with no known confound**:

| | 2026-07-29 | h1_rerun2 | **this run** |
|---|---|---|---|
| retriever, both arms | grep vs bm25 ✗ | bm25 ✓ | bm25 ✓ |
| output budget, both arms | 32 vs 64 ✗ | 32 vs 64 ✗ | **64 ✓** |
| per-example rows | none ✗ | ✓ | ✓ |
| assistant facts in scene | none | none | a1 gated |

**EXPLORATORY.** Spent dataset, run at HEAD, not the pre-registered commit.

## My prediction was wrong, and the falsifier fired the other way

Registered before the run (`../numpredict_prediction.json`): *"topk recovers at
most its 6 truncated misses… H1 delta should WIDEN from −0.0140 toward roughly
−0.031, i.e. the a1 result is partly an artifact of the raw arm being cut off
mid-answer."*

| arm | 32 tokens | 64 tokens | change | predicted recoveries hit |
|---|---|---|---|---|
| `topk` | 0.4045 | 0.4073 | **+1 question** | 1 of 6 |
| `topk_rec` | 0.4242 | 0.4298 | +2 questions | 2 of 2 |

The gap moved from −0.0140 to −0.0169 — **0.003, not the 0.017 I predicted.**
The registered falsifier said: *"If topk does not improve, the truncation was not
costing accuracy and the a1 gain stands undiminished."* That is what happened.

Two consequences, and the second is the one that matters:

1. My truncation signature over-counted. 11 answers ended mid-word, but only 3
   of them were losing a *scoreable* answer — the rest were wrong regardless of
   budget.
2. **The a1 result was not borrowed from a handicapped baseline.** I flagged
   that risk when reporting it; the check says the risk did not materialise.

## H1, cleanly measured

| comparison | scene | raw | delta | CI90 | H1 (>−0.03) |
|---|---|---|---|---|---|
| vs `topk` (pre-registered) | 0.3904 | 0.4073 | **−0.0169** | [−0.0534, +0.0197] | **FAIL** |
| vs `topk_rec` (secondary) | 0.3904 | 0.4298 | −0.0393 | [−0.0758, −0.0028] | **FAIL** |

Against `topk`, the pre-registered comparator: the criterion is not met, because
the CI90 lower bound is −0.0534. But the point estimate is **inside** the −0.03
margin and the interval **includes zero** — the two readers are statistically
indistinguishable at ~7× less input.

Against `topk_rec`, the scene reader remains significantly worse.

## H1 is not answerable on this benchmark

At the observed effect size the criterion needs an interval less than half as
wide:

```
point estimate  −0.0169
CI90 half-width  0.0365   (SE 0.0222)
needed half-width for a lower bound above −0.03:  0.0131
required n:  ~2747 paired questions
available:   356 scoreable, from a 500-question benchmark
```

**H1 as written needs roughly 5.5× the entire LongMemEval-S corpus.** The prereg
estimated a minimum detectable effect of 4–5 points at n=422
(`docs/prereg-heldout.md:83-84`); the true effect is 1.7 points, well under that
floor. The hypothesis was underpowered by construction and no amount of care in
running it here can fix that. A fresh 500-question set would not fix it either.

This is the honest terminal state of H1 on LongMemEval: **not passed, not
refuted, not answerable.** Anyone continuing it needs either a much larger
paired corpus or a criterion stated as an interval rather than a bound.

## Where the scene arm now stands, by category

| category | n | scene (a1) | topk@64 |
|---|---|---|---|
| single-session-user | 70 | 0.743 | 0.686 |
| multi-session | 131 | 0.282 | 0.275 |
| temporal-reasoning | 99 | 0.182 | 0.157 |
| single-session-assistant | 56 | 0.571 | 0.804 |

The scene reader **beats the raw reader in three of four categories** and loses
only on single-session-assistant, where a1 closed most but not all of the gap.
The aggregate deficit is now almost entirely that one remaining category.

## The cost side has moved the wrong way

| | published | today |
|---|---|---|
| words/scene | ~597 | **1395** |
| ratio vs raw (~9000–10300) | ~15× | **~7×** |

Accuracy converged; input size converged too. Half the compression advantage
that motivated the thesis has been spent — `value_repair` took it from 597 to
1287, a1 from 1287 to 1395. A claim of "matches the raw reader at 15× less
input" is no longer supportable; "statistically indistinguishable from the raw
reader at ~7× less input, on a spent dataset, exploratory" is.
