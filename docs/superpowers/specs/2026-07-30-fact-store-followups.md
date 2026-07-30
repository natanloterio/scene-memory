# Fact store — tracked follow-ups

From the seven-task build of `scene_memory/facts/` and its whole-branch review,
2026-07-30. None of these blocked merge. Recorded here because the execution
workspace they lived in is scratch and does not survive.

## Worth doing before anyone embeds this

- **`test_excess_rejections_are_capped_and_the_loss_is_reported` does not pin
  what it appears to.** All 1005 candidates it builds are structurally
  identical, so `len(rejected) == MAX_REJECTED` passes whether the code keeps
  the newest or the oldest. Vary them (`object=f"Porto{i}"`) and assert the kept
  set is the tail. The shipped behaviour is correct — verified by running the
  slice arithmetic directly — but the test does not prove it.
- **`StructuredFacts` bypasses grounding entirely** (`store.py`). A statement
  with `provenance=TextSpan("some-other-source", 9999, 10005, "nope")` and an
  unrelated `object` is accepted with zero rejections. Spec §2 exempts
  `FieldRef` from span validation, which is right, but it does not sanction
  skipping the checks for a `TextSpan` arriving through the structured path.
  For a store whose thesis is "facts that know where they came from", two entry
  points with different integrity guarantees needs either a validation pass or
  an explicit contract line.
- **No timezone contract.** Mixing naive and aware datetimes raises
  `TypeError: can't compare offset-naive and offset-aware datetimes` from inside
  `project()`. `render.py`'s `.timestamp()` and `store.changes()` have the same
  exposure. One sentence on `Statement.observed_at` plus a check in `write()`.
- **`history()` is incomplete, not merely arbitrary, under a SPLITTING
  `group_key`.** It returns the first group containing a match; with a key that
  appends the date, `history("user","lives_in")` returned `['Lisbon']` while
  Porto sat in the log. Either union the matching groups or narrow the
  docstring, which currently promises "every value this slot has held".

## Library-embedding sharp edges

- **`RelationRegistry({...})` constructed with an explicit dict is still
  mutable.** Only the zero-arg default and `with_spec` results are proxied.
  Spec §11a deferred this as "worth closing if the constructor becomes public
  API" — it already is, since `RelationRegistry` is exported.
- **Registries cannot be pickled or deep-copied** (`MappingProxyType`). No
  consumers today. Add `__reduce__` if a host needs it; do not revert the proxy.
- **"Dependency-free" is true statically and false at runtime.**
  `import scene_memory.facts` executes `scene_memory/__init__.py`, which pulls
  in 18 scene/reader modules — including the two the facts docstrings name as
  deliberately avoided. The stated constraint holds and the coupling is not
  functional, but an embedder gets the whole package. Not fixable inside
  `facts/`.
- **Three different normalisations live in the package** — `grounding.normalize`
  (punctuation-stripping, for span containment), bare `.strip().lower()`
  (identity), and `text.tokenize` (stopword-dropping, for BM25). Each is right
  for its job, but exporting exactly one of them as `normalize` at the package
  front door invites a caller to assume it is the package-wide rule.

## Smaller

- `is_unscoreable_gold` (`eval/e2e.py`) hardcodes `substring_match_relaxed`
  while `evaluate_e2e` may run `substring_match`. Latent, not live — the markers
  do not fire on MAB gold. Worth a docstring line.
- `cmd_e2e`: `if args.num_predict:` silently ignores `--num-predict 0`. Use
  `is not None`.
- `E2ERow` and `_ReadRow` are mutable dataclasses while `facts/` freezes
  everything. `frozen=True` satisfies the `asdict` requirement equally.
- `h1_bootstrap.py`: `dropped = (len(scene) | len(base)) and ...` is a bitwise
  OR used as a truthiness guard. It works; it is not what anyone meant.
  `_load_e2e` also discards the e2e arm's `unscoreable` flag and nothing checks
  the two arms agree.
- `render_budgeted` re-measures the joined string each iteration — O(n·k), not
  O(n). Correct by construction, and correctness was the point; revisit only if
  profiling says so.
- Zero-length spans are rejected with the reason "outside the source text",
  which is imprecise — they are degenerate, not out of bounds.

## The pattern worth carrying to the next build

Ten defects were found across seven tasks. **Every one was an identity or
liveness rule applied at one place and not at its matching place:**

| | |
|---|---|
| grounding | compared characters where it meant words |
| supersession | dropped the relation, then dropped the group |
| `history` | matched a representative instead of a member |
| qualifier lookup | normalised one side of a comparison |
| registry | froze the binding but not the contents |
| `render_budgeted` | measured the parts, returned the join |

A single invariant test asserting that every identity comparison in `facts/`
goes through one normaliser would have caught four of the ten. That is the
cheapest thing on this page and the most valuable.

The second pattern: **the default configuration hid three of them.**
`estimate_tokens` makes newlines free, so the budget looked exact.
`default_group_key` embeds the relation, so cross-relation eviction was
invisible. Lowercase qualifier kinds in every test hid the case-sensitive
lookup. Test the non-default path, or the guarantee only holds where you looked.
