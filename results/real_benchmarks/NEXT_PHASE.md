# Next phase — run instructions (self-contained)

Written 2026-07-29 for a fresh session with no prior context. Read
`results/real_benchmarks/REPORT.md` for the full findings; this file is only
what to run next and what not to break.

> **Update 2026-07-30 — §1 is DONE. H1 FAILED.**
> scene-reader 0.2844 vs topk 0.3436, delta **−0.0592**, CI90
> **[−0.0948, −0.0237]** — the upper bound is below zero, so the scene-reader is
> significantly *worse*, not just non-inferiority-unproven. The whole deficit is
> the 56 `single-session-assistant` questions (−0.607); the scene wins or ties
> every other category. Full write-up: **`h1_rerun/VERDICT.md`**.
> Backlog items **4 and 7 are also done** (see below).

---

## 0. State of the repo — READ FIRST

**All work below is UNCOMMITTED, on branch `master` (HEAD `bc7207c`).**

```
 M scene_memory/commands/e2e.py       # --retriever default grep -> bm25
 M scene_memory/eval/e2e.py           # is_rubric_gold, E2ERow, per-example rows
 M scene_memory/eval/sq_reader.py     # _ReadRow gains id/category/unscoreable
 M scene_memory/eval/sq_results.py    # ReaderResult gains per_example/retriever
 M scene_memory/eval/sq_shared.py     # _by_kind reads row.kind, not row[0]
?? tests/test_eval_instrumentation.py # 16 tests covering the above
?? results/real_benchmarks/           # this directory

# added 2026-07-30 (backlog items 4 and 7)
 M scene_memory/commands/scene_read.py     # --assistant-version, --gate-assistant
 M docs/prereg-heldout.md                  # Emenda 2026-07-30 (post-hoc record fix)
?? tests/test_scene_read_assistant_cli.py  # 10 tests covering the flags
?? results/real_benchmarks/h1_rerun/       # the H1 verdict and its inputs
```

Verify before doing anything else:

```bash
/home/loterio/anaconda3/bin/python3 -m pytest tests/ -q
```

Expect **254 passed, 1 failed** (244 before the 2026-07-30 additions). The one failure is
`tests/test_chat_demo.py::test_protocolo_com_devolve_copia_sem_mutar` and it is
**pre-existing** — confirmed failing on the stashed tree and in isolation.
`Protocolo.com()` mutates the frozen global instead of returning a copy. It is
unrelated to this work; fix it separately if you want.

## Environment

- **Corrected 2026-07-30:** use **`/home/loterio/anaconda3/bin/python3`**. The
  original advice here ("use the system `python3`") is wrong on this machine —
  `/usr/bin/python3`, the pyenv shim, and `.venv/` *all* lack numpy, and a bare
  `python3` resolves to `.venv` when it is active. Verify with
  `python3 -c "import numpy, scene_memory"` before trusting any interpreter.
  Linuxbrew's python3 has numpy but no pytest.
- Ollama must be running with `gemma4:12b` (`curl -s localhost:11434/api/tags`).
  It is **not** running by default and the systemd unit is inactive — start it
  with `ollama serve` (backgrounded) and wait for the port.
- The v4x2 extraction cache in `data/session_facts/` already covers all 422
  held-out questions, so extraction is pre-paid and `scene-read` is fast
  (measured 2026-07-30: scene arm 7 min, e2e both conditions 38 min).
- The `a1` assistant extractor is **not** cached — any run passing
  `--assistant-version a1` pays full extraction cost.

---

## 1. ~~The task: resolve H1~~ — RESOLVED 2026-07-30, H1 FAILED

**Ran as written below; verdict in `h1_rerun/VERDICT.md`. The commands are kept
verbatim so the run is reproducible — you do not need to run them again.** The
original framing follows unedited.

H1 (`docs/prereg-heldout.md`) is non-inferiority of the compressed scene-reader
against the raw reader:

> Sucesso: limite inferior do **CI90** de (scene-reader − topk) > −0.03

The 2026-07-29 run could **not evaluate this**. The CLI emitted aggregates
only, and a CI on a *paired* difference needs per-example rows. Point estimate
was −0.0237 (clears the −0.03 margin by 0.006), but the criterion is the CI90
lower bound, which was uncomputable. **H1 is open, and leaning fail.**

The instrumentation now emits those rows. Two commands and a bootstrap resolve it.

### Run it

```bash
OUT=results/real_benchmarks/h1_rerun
mkdir -p "$OUT"

# ~7 min (extraction cached)
python3 -m scene_memory.cli scene-read --dataset lme_heldout_s \
    --resolver-model ollama:gemma4:12b --reader-model ollama:gemma4:12b \
    --version v4 --extract-passes 2 --retriever bm25 \
    --out "$OUT/scene_read.json"

# ~41 min for both conditions (~20 min each)
python3 -m scene_memory.cli e2e --dataset lme_heldout_s \
    --model ollama:gemma4:12b --conditions topk topk_rec --k 5 \
    --retriever bm25 \
    --out "$OUT/e2e.json"

# instant
python3 results/real_benchmarks/h1_bootstrap.py \
    "$OUT/scene_read.json" "$OUT/e2e.json" --condition topk \
    --out "$OUT/h1_verdict.json"
```

`--retriever bm25` is passed **explicitly on both arms**. Do not omit it. The
previous run left it defaulted, and `e2e` defaulted to `grep` while
`scene-read` defaulted to `bm25` — the two H1 arms silently ran on different
retrieval quality (recall@5 0.882 vs 0.960) and the comparison was confounded.
The default is now bm25 on both, but passing it explicitly keeps the record
unambiguous.

`h1_bootstrap.py` prints the paired delta, CI90 (10k resamples, seed 42), and a
PASS/FAIL against the −0.03 margin — twice: over all questions, and excluding
the 30 rubric-gold questions. It exits loudly if either input lacks
`per_example` rows, so pointing it at the old `prereg/` files fails cleanly
rather than guessing.

### How to report the result — this matters

**This re-run is EXPLORATORY, not confirmatory.** Say so in any write-up. Two
independent reasons:

1. **The held-out set is spent.** All 500 LongMemEval questions have been used
   (78 knowledge-update + 422 non-KU). `lme_heldout_s` was consumed by the
   2026-07-29 run. A second look cannot be confirmatory.
2. **This runs at HEAD, not at the pre-registered commit.** The frozen run
   point is `fdd08fe` (freeze `f534352` + the sanctioned enabler commit
   `b7cedb4`). HEAD is **68 commits** past it — `git diff --shortstat
   fdd08fe..HEAD -- scene_memory/` reports 43 files, +4307/−136, much of it
   inside the evaluation path (`eval/sq_reader.py`, `eval/sq_shared.py`,
   `eval/sq_slot.py`, `scene/query.py`, and a new `scene/value_repair.py` that
   runs between extraction and scene). Running at HEAD measures the *current*
   pipeline, which is a legitimate and useful question — just not the
   pre-registered one.

Numbers will **not** match the 2026-07-29 run (topk 0.308 / topk_rec 0.315 /
scene-reader 0.284). Those used grep retrieval and the older pipeline. Expect
higher, and do not present the difference as an improvement — it is a different
configuration, not a better one.

> **What actually happened (2026-07-30):** half right. The raw arms rose as
> predicted (topk 0.308 → 0.3436, topk_rec 0.315 → 0.3649), but the scene arm
> did **not** move — 0.284 → 0.2844, identical to four decimals — while its
> scene doubled from ~597 to ~1287 words. So the gap widened from −0.024 to
> −0.059 entirely because the raw arm improved, and the compression ratio
> regressed from ~15× to ~7× with no accuracy change to show for it.

---

## 2. Backlog, in priority order

Ranked by evidence in `REPORT.md`. The headline: **BM25 puts the gold session
in the top-5 96.0% of the time, and the reader then answers correctly 30.8% of
the time.** ~65 points are lost after retrieval succeeds. The scene retrieval
layer measured **exactly 0.000** lift over BM25 across four datasets. Do not
spend effort there.

1. **temporal-reasoning — 133 questions at 0.128.** The largest recoverable
   pool. These need date arithmetic ("how many days between X and Y", "how many
   weeks ago"). Retrieval finds the sessions; the reader cannot compute over
   them. This is where a structured scene *should* beat prose — check whether
   the scene even preserves normalized dates and ordering. Start here.
2. **multi-session — 133 questions at 0.248.** Cross-session aggregation. With
   temporal, that is 63% of the held-out set at or below 0.25, while
   single-session questions already work at ~0.63.
3. **Over-abstention.** `scene-query` abstains on 32.2% of questions; only
   24/422 (5.7%) warrant it — ~5.6× too eager, and a large part of why the slot
   leg scored 0.289 against BM25's 0.434. Look at `--strict-select`.
4. **~~Wire the a1 flag through `scene_read.py`~~ DONE 2026-07-30 — now go
   measure.** The flag exists: `scene-read --assistant-version {a1,none}` plus
   `--gate-assistant`, covered by `tests/test_scene_read_assistant_cli.py`.
   Default is `none`, deliberately unlike `scene-query-conv`'s `a1`, so H1's arm
   keeps measuring what it measured. **This is now the highest-value experiment
   in the list**: the 2026-07-30 run showed the speaker gap is the *entire* H1
   deficit (−0.607 on 56 questions; every other category is positive). Excluding
   it, the paired delta is +0.0246, CI90 [−0.0055, +0.0546] — post-hoc, but it
   says closing this gap is the one change that could make non-inferiority real.
   Cost: a1 extraction is uncached, so budget a full extraction pass over 422.
   Original note, still accurate as background: The
   frozen v4 extractor takes USER facts only ("EVERY fact **the user**
   states"), so the 56 `single-session-assistant` questions were structurally
   unanswerable by the scene path; the raw reader gets 0.625 on them. HEAD adds
   an `a1` assistant extractor, exposed as `--assistant-version {a1,none}` on
   **`scene-query-conv` only**. `scene-read` does **not** expose it —
   `eval_scene_reader()` accepts an `assistant_version` argument but no CLI
   flag reaches it (`grep -c assistant scene_memory/commands/scene_read.py`
   → 0). So the a1 fix currently cannot be tested on the H1 arm from the
   command line. Wire the flag through `scene_read.py` before measuring, or the
   speaker gap stays unmeasured where it matters most.
5. **Get a fresh held-out set before any new confirmatory claim.** LongMemEval
   is exhausted. LoCoMo is the obvious candidate — the spec exists at
   `benchmark_testing/full_benchmarks/locomo/LOCOMO_DATASET_SPEC.md` but the
   dataset was never fetched. There is no LoCoMo data in this repo.
6. **Re-freeze and re-pre-register.** 68 commits of pipeline work are untested.
   A new prereg needs a new freeze commit and a new held-out slice from (5).
7. **~~Amend `docs/prereg-heldout.md`~~ DONE 2026-07-30.** "Emenda 2026-07-30"
   appended (nothing above it rewritten). It records the `f534352` /
   `--extract-passes` contradiction and `fdd08fe` as the real run point — and a
   second deviation found while verifying: the prereg's protocol says "BM25
   top-5", but its own literal command list omits `--retriever`, and at
   `fdd08fe` `e2e` defaulted to **grep** while `scene-read` defaulted to
   **bm25**. By the doc's own rule ("qualquer desvio invalida o teste"), the
   2026-07-29 H1 comparison was confounded before it ran.

## 3. Things that will bite you

- **`lme_ku` (the oracle split) cannot discriminate.** 2 units per question, 2
  gold units — the whole corpus is the answer, so every retriever scores 1.000,
  including a random one. Never report it as a headline number.
- **MAB metrics are a retrieval-recall PROXY**, not MAB's official answer
  accuracy. `scene_memory/datasets/mab.py` says so; keep the label.
- **`single-session-preference` gold is an LLM-judge rubric** (median 58 words,
  all 30 contain "would prefer"). Substring matching can never satisfy it.
  `is_rubric_gold` flags exactly those 30 and nothing else; `acc_scoreable`
  reports accuracy over the rest. Do not "fix" this by flagging on length
  alone — that sweeps in long enumeration and gold-abstain answers, which are
  real checkable answers, and hides 34 genuine failures.
- **Do not trust anything in a file named `*BENCHMARK*` from before
  2026-07-29.** Eleven fabricated artifacts were deleted; their accuracy was
  `correct_answers += 1` executed unconditionally, and every "85% / +15-20%"
  figure traced to a hardcoded `return 0.85  # placeholder`. Backups are in the
  session scratchpad only.

## 4. Reproducing what is already done

```bash
python3 results/real_benchmarks/sweep.py            # retrieval sweep, 8 datasets x 4 retrievers
python3 results/real_benchmarks/paired_bootstrap.py # scene_stub vs bm25, CI90
bash    results/real_benchmarks/prereg/run_prereg.sh <worktree> <outdir>
```

The prereg script needs a detached worktree at `fdd08fe` with `data/`
symlinked in (`data/` is gitignored, so a fresh worktree has none):

```bash
git worktree add --detach /tmp/prereg_run fdd08fe
ln -sfn "$(pwd)/data" /tmp/prereg_run/data
```
