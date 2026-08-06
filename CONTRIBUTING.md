# Contributing

This is a research repository before it is a library. The result it reports —
477/500 on LongMemEval-S — is only worth something because every mechanism behind
it was predicted in writing before it was measured, and because the arms that
failed are published next to the ones that worked. Contributions are welcome on
exactly those terms.

Read this page before opening a PR. It is short, and most of it is about how to
make a change *believable*, not about style.

## The one rule that is not negotiable

**The frozen protocol is `v4`, `passes=2`, `merge_sim=0.5`.** Every published
number was measured under it. Changing a default breaks comparability with all of
them at once.

This does not mean the protocol is sacred — it means changing it is an explicit,
measured decision, never a side effect. If your change would alter behaviour on
the measured path:

- ship it **opt-in**, with the default path byte-identical (see
  `enumerate_totals` for the pattern), or
- come with the re-measurement, paired, against the same dev set.

A PR that silently moves the default path will be asked to become one of those
two. It is not a rejection; it is the shape the change has to take.

## How a claim becomes acceptable here

The project has a habit worth keeping: **write the prediction and the
falsification bar before running the thing that produces the number.** Finding 23
in [`demo/chat/ACHADOS.md`](demo/chat/ACHADOS.md) is the cautionary tale — the
same finding was written three times in one day because the first two drafts
concluded from small n, and the third had to retract both.

Practically, for any change that claims an improvement:

1. State what you expect, and what result would prove you wrong. Commit that
   first.
2. Measure. Paired comparison against the same set, not a fresh sample.
3. Report the number you got, including if it kills your hypothesis. Falsified
   arms get merged into the record with the same prominence as wins — ten of them
   already are.

Changes that fix a *corruption* rather than chase accuracy (finding 12, for
example) do not need to clear an accuracy bar. They need to show they moved
nothing: measured delta indistinguishable from zero is a passing result.

## Setup

Python ≥ 3.11. Working on the library itself means a clone, not the PyPI
package. The core is pure stdlib, so the tests need no dependency beyond
`pytest` — and they must stay that way: CI runs them on 3.11, 3.12 and 3.13
with nothing else installed, which is how the suite's numpy dependency and a
3.11-only crash were both caught.

```bash
python3 tests/test_core.py          # core tests, no LLM, seconds
python3 -m pytest tests/ -q         # full suite, 475 tests, no network, ~1s
```

For anything touching extraction or reading you need a local
[Ollama](https://ollama.com) with the model the frozen protocol uses:

```bash
ollama pull gemma4:12b
ollama serve                        # in another terminal
python3 demo/chat/servidor.py       # http://127.0.0.1:8000
```

Benchmark datasets are not shipped. Fetch scripts are in `eval/` — `fetch_mab.py`
for MemoryAgentBench, and LongMemEval per its
[official instructions](https://github.com/xiaowu0162/LongMemEval) into
`data/lme_raw/`.

## Three ways in, by effort

### 1. Break the demo (an evening)

The chat in `demo/chat/` exists as an **instrument**, not a product. Run it, have
a real conversation with it — one where facts change, get corrected, get referred
to obliquely — and watch the scene panel for a slot that goes wrong.

This is the highest-yield thing an outsider can do. Twenty-four findings came out
of it so far and fifteen are already fixed upstream. Findings 18, 20, 21 and 24 —
four of the seven currently open — were all found this way, by someone just
talking to it.

What makes a good report: the turns you typed, the slot that went wrong, and what
the scene shows now versus what it should show. If you can get it to happen twice,
say so; if you got it once, say that instead — an honest n=1 is more useful than
an inflated claim.

### 2. Take an open finding (a weekend or more)

Seven are open. They are written up in detail — mechanism, minimal repro, what was
already tried, and what the fix would cost — in
[`demo/chat/ACHADOS.md`](demo/chat/ACHADOS.md).

| # | What breaks | Shape of the work |
|---|---|---|
| **18** | A question in quotes (`"Does Lucas use Go?"`) is classified as an assertion, ingested, and supersedes a correct slot value | **Best first issue.** Deterministic repro, both split paths fail, and the punctuation fix is obvious (ignore trailing quotes when testing for the final `?`). Touches `scene/utterance.py` |
| **21** | Partial names create parallel entities — `lucas` and `lucas almeida` drift apart, so "what do we know about Lucas Almeida?" misses half of it | Fix already designed, not implemented: deterministic token-subset normalisation on the write side, no LLM. Needs measuring against finding 20 |
| **23** | The enumerated read lists a *superseded* value when a slot has collided — 5/5 deterministic, and it produces a confidently wrong total | Acceptance gate already fixed in advance (Mercúrio 2,110,000 → 1,080,000; Atlas stays at 910,000; the other 19 do not regress). Two candidate fixes named |
| **9** | The extractor names one relation two ways (`user\|residence`, `user\|location`), so no supersession happens and the answer depends on phrasing | Research, not packaging. The obvious hypothesis (coverage coefficient) already failed |
| **20** | The known-attributes menu pulls neighbouring content into existing labels, and supersession then erases a correct fact | Careful: the same force that errs here is what makes coreference work. Touching one without measuring the other is a blind regression |
| **24** | A model typo (`projeto mercúário`) becomes its own entity; finding 21's subset rule does not catch it | Edit distance is the obvious remedy and carries a real risk of gluing distinct entities together |
| **15** | Reported speech becomes a full fact — "they *said* there was gold" is stored as there being gold, and the negation survives only as a string | The largest. Needs a modality channel through the triple, the extraction prompt, `SlotValue`, supersession and the render — all four together, and a v5 extractor means re-measuring |

Finding 13 (reading resolves a single slot) is **signalled, not open**:
multi-slot composition is the multi-hop path, a separate experiment frozen in
`feat/multihop`. Please do not send a PR that makes `answer()` compose across
slots without discussing it in an issue first.

### 3. Replicate somewhere the numbers do not claim to hold (open-ended)

This is the most valuable and the least glamorous. The README's
[Limits](README.md#limits) section is not fine print — it is a list of things
nobody has measured:

- **Another language.** The router triggers, the absence gate and the date
  anchors are regexes calibrated on LongMemEval's English corpus. The assistant
  gate is literally `you|your|yours|assistant` — in a Portuguese conversation it
  never fires. There is an `assistant_gate` parameter for this. Nobody has
  measured what the numbers look like re-calibrated.
- **Another model.** The findings above are confirmed as a property of the
  (scenario, model) pair — extraction runs at temperature 0, so identical prompts
  give identical outputs, which is cheap determinism. Whether the defects survive
  another model or another seed is genuinely unknown.
- **Another domain.** Everything is measured on LongMemEval-S plus two
  hand-written scenarios.

A clean negative result here is a real contribution and will be published as one.

## Reporting a finding

Open an issue, or add an entry to [`ACHADOS.pt.md`](demo/chat/ACHADOS.pt.md) and
its English translation in a PR. The format that the existing entries follow, and
that makes a finding actionable:

- **What broke**, concretely — the turns, the slot, the wrong answer.
- **A minimal repro**, ideally 2–3 sentences of input rather than a whole
  conversation.
- **Where the mechanism is**, if you found it. "I don't know" is a fine answer.
- **n**. How many times you saw it. One is fine; say it is one.
- **Status**: OPEN, RESOLVED, or SIGNALLED (a real limit, deliberately not being
  fixed).

Findings that turn out to be wrong are edited in place with the correction
visible, not deleted.

## Pull requests

- **Commits:** conventional format — `feat:`, `fix:`, `docs:`, `test:`,
  `refactor:`, `chore:`. Existing history is mostly Portuguese subject lines;
  English is fine and preferred for new contributions.
- **Tests:** the suite must stay green (475 and counting), and a bug fix comes
  with the regression test that fails without it. Tests must not require network.
- **Scope:** one finding or one mechanism per PR. The measurement discipline
  above only works if a number can be attributed to a single change.
- **Style:** `ruff`, line length 100. Many small focused files over few large
  ones.

## A note on language

The library, README, and this file are in English. The research record — the
campaign report in `results/extractor_experiment/RELATORIO_ARQUITETURAS.md` and
the findings log's original — is in Portuguese, because that is where it was
written as it happened and translating it after the fact risks smoothing over
what it actually said at the time.

The findings log has an English translation at
[`demo/chat/ACHADOS.md`](demo/chat/ACHADOS.md), kept alongside the Portuguese
original. The paper is in English at
[`docs/research-journey.md`](docs/research-journey.md).

Slot keys and scenario text in the examples stay in Portuguese throughout,
because that is the data, not the prose.

You do not need Portuguese to contribute. If you hit a document you need and
cannot read, open an issue and it will get translated — that is a legitimate
contribution request, not an imposition.

## Releasing (maintainer)

Publishing runs from `.github/workflows/publish.yml` using **PyPI Trusted
Publishing** (OIDC). GitHub proves its own identity to PyPI, so there is no API
token in a secret, nothing to rotate, and nothing to leak.

**One-time setup, before the first release.** The project does not exist on PyPI
yet, so register a *pending* publisher at
<https://pypi.org/manage/account/publishing/>:

| Field | Value |
|---|---|
| PyPI project name | `scene-memory` |
| Owner | `natanloterio` |
| Repository name | `scene-memory` |
| Workflow name | `publish.yml` |
| Environment name | `pypi` |

Repeat at <https://test.pypi.org/manage/account/publishing/> with environment
name `testpypi` if you want the dry run. Then create both environments under
the repo's Settings → Environments. Until this is done the publish job fails
with an authentication error — deliberately, rather than falling back to
something weaker.

**Each release:**

1. Bump `version` in `pyproject.toml`. PyPI versions are permanent: a release
   can be yanked, never replaced.
2. Commit, then tag `vX.Y.Z` matching that version exactly — the workflow
   fails the build if they disagree.
3. Publish a GitHub Release on the tag. That triggers the workflow.

Before uploading anything the build must clear four gates, three of which exist
because the corresponding bug was real:

- the suite passes on 3.11, 3.12 and 3.13;
- `twine check` passes on wheel and sdist;
- the wheel **imports in a bare virtualenv with no third-party packages**, and
  declares no runtime dependencies — 0.1.0 nearly shipped broken because two
  unused `import numpy` lines sat on the import path while `pyproject.toml`
  declared `dependencies = []`; it passed locally only because numpy happened
  to be installed;
- the sdist stays under 1 MiB — without an explicit include list the build
  swept the whole repository in, 12 MB of raw benchmark JSON included.

For a dry run, use Actions → publish → Run workflow → target `testpypi`.

## License

MIT. By contributing you agree your contribution is licensed under it.
