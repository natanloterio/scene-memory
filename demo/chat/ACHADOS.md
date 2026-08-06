# API findings — what the demo discovered by consuming the library from outside

The chat in `demo/chat/` exists as an **instrument**: it is the first consumer of
`scene_memory` written from the outside, under the rule of importing only from
the top of the package. Every time it had to reach below that line, or work
around a behaviour, it became an item here. This list is the input to the
redesign of `__init__.py` — each finding was born from real use, not from
speculation.

State as of 2026-07-27, against commit `ab84f85`.

> English translation. The Portuguese original — where new findings are written
> first — is [`ACHADOS.pt.md`](ACHADOS.pt.md). Where the two disagree, the
> Portuguese is authoritative.
>
> Slot keys, values and scenario text appear as they exist in the scene, in
> Portuguese, because that is the data. Code identifiers are likewise
> untranslated (`so_pergunta`, `Resposta.fatos`, `valor_superado`, …).

## What is right (do not touch)

- **The LLM client is duck-typed.** It only has to expose `.complete(system,
  user)`, `.model` and `.seed`. The replay bench (`eval/bancada_replay.py`)
  already exploits this with a client that refuses calls, and it works. "Bring
  your own LLM" is already true — it just is not declared (see finding 4).
- **`repair_triples` returns a new dictionary**, without mutating the caller's
  cache. The demo depends on this to rebuild the scene every turn.
- **`Scene` is inspectable out of the box**: `slots`, `slot.current`,
  `slot.superseded`, `conflicts()`, `open_slots()`, `stats()`. The demo's panel
  is almost pure serialisation of that. This part is consumer-ready.

## Findings

### 1. The input type was not exported — RESOLVED
`extract_session_facts` takes `list[MemoryUnit]`, and `MemoryUnit` lives in
`scene_memory.types`. There was no public path to build the input of the only
public function.

**Resolved by elimination:** `SceneMemory.remember(text)` takes TEXT and
assembles the unit — id, ts and speaker — internally. No consumer needs to know
the type any more.

### 2. Reading was not public — RESOLVED
`__init__` exports `Scene` and `extract_session_facts` — how to *write*. Nothing
about how to *ask*. `resolve_query_llm_select` lives in
`scene_memory.scene.query`. The library published half the cycle.

**Resolved:** `SceneMemory.ask(question)` returns a `Recollection` with the
readable value, the value the matcher would see, the slot and the source turn.

**Revised afterwards:** it was the wrong method to publish. `ask()` resolves ONE
slot, and nothing in the signature said so — a question whose answer spans two
facts got half an answer wearing the face of a whole one. Worse: it sat next to
`FactStore.recall()` (which does not even call a model) and `answer_from_scene()`
(which reads the whole scene and is where ALL measured numbers come from —
`eval/` calls nothing else). Three public paths, three behaviours, no hint which
to pick. The first two became `_ask` and `_recall`; the public read is
`SceneMemory.answer(question)` — a method of the memory, not of the scene,
because only the memory knows how to run the second extraction and apply the
gate.

### 3. The accepted mechanisms were off the public path — RESOLVED
All of the research gain (composition by speaker, coalescences, clause repair,
enumeration recomposition — from 13.7% to 29.6%) lives in `repair_triples`
(`scene_memory/scene/value_repair.py`), applied inside `_retrieve_scene`, a
function **private to the eval harness**. Anyone following the documented public
API assembles the scene with `Scene.from_multi(units, facts)` and gets the
pre-research pipeline, with no warning.

**Resolved:** `build_scene(units, triples)` (`scene_memory/scene/assembly.py`,
exported at the top) assembles the already-repaired scene, and `_retrieve_scene`
now calls it — one path, measured, for inside and outside alike.
`Scene.from_multi` remains the RAW constructor, and it should: multi-hop has a
pre-registered scene and must not receive the repair.

Verified without an LLM, which is what removes the doubt: the scenes assembled by
the two paths are identical in **422 of 422**, slot by slot, value by value.

### 4. The client protocol was implicit — RESOLVED
There was no `Protocol` declaring the contract, and `make_client` only knew
`ollama:`, `openai:` and `echo` — plugging in another provider required reverse
engineering the extractor.

**Resolved:** `scene_memory/client.py` declares `LLMClient` and what is mandatory
(`model`, `complete`) versus what is honoured if present (`seed`, `num_predict` —
`OpenAIClient` has neither and works). `check_client` validates at the boundary,
naming what is missing, instead of blowing up with an AttributeError in the
middle of cache assembly; `SceneMemory` calls it at construction.
`register_client(scheme, factory)` opens the factory, and `make_client` became
public.

### 5. The cache was all-or-nothing, and the default is not installable — RESOLVED
`extract_session_facts` caches per file `(cache_key, version, passes, model)`. If
the file exists, it is returned **whole** and the new units are **silently
ignored**. A chat that passes the growing list of turns with a fixed key freezes
memory at the first turn and never complains.

**Resolved:** `extract_session_facts` now extracts only the missing units,
merging into the existing file. And it preserves anchoring: v3/v4 extraction is
GUIDED — each unit receives a menu of the labels already seen — so the menu is
rebuilt from the cache before extracting the new ones. Without that, each turn
would go out with an empty menu and the extractor would invent a new label for an
already-named fact.

That was exactly the demo's bug while it extracted turn by turn with a key per
turn: "me mudei para o Porto" created `user|location` instead of updating
`user|residence`. With the menu preserved, the turn started writing `residence ·
porto` and supersession happened — finding 9 disappears in the across-turns case
(it remains when the extractor emits both labels in the SAME unit, like `name`
and `nome` together).

Measured: over the 422 of the dev set the cache already covers everything (422 of
422), so the eval path returns the whole cache as before, byte for byte.

On top of that: the `_CACHE` default points at `<repo>/data/session_facts`,
resolved from the module file. Installed as a wheel that path is not writable —
`ingest`'s own docstring already admits it.

### 6. The client was tuned for extraction and truncated generation — RESOLVED
`OllamaClient` has `num_predict=32`, sized to return triples. Reusing it to
generate the answer sentence cut it off mid-way, with no error at all.

**Resolved:** `make_client(spec, max_tokens=...)`. Naming the ceiling is the
library's problem, not the caller's — Ollama says `num_predict`, OpenAI says
`max_tokens`, and `set_token_budget` finds whichever exists. Asking for a ceiling
from a provider that models none is an **error**, not a no-op: silently ignoring
it would return exactly the truncated sentence the parameter exists to prevent.

The default is still the extraction one, deliberately — that is the measured
path. Whoever is going to generate text asks for the ceiling explicitly.

### 7. The library did not separate what is asserted from what is asked — RESOLVED
In a chat, the same text is a conversation turn *and* a possible question. **A
question asserts nothing**, but the extractor does not know that and invents a
fact from it.

Observed live, and it is destructive:

| turn | text | triple written |
|---|---|---|
| 1 | "Olá, eu me chamo natan" | `(user, name, natan)` |
| 2 | "eu me chamo loterio" | `(user, name, loterio)` |
| 3 | "e como que se chama meu nome?" | `(user, name, **não informado**)` |

By turn 4 the `não informado` ("not stated") was the slot's **current** value,
with `natan` and `loterio` pushed into history: memory started answering *"You
did not state your name"* with something it had invented itself.

Mitigating by answering against the scene as of before the turn does not fix it —
it only delays the damage by one turn. The correction is at the cause: the demo
started ingesting **only the assertive part** of the turn (split by punctuation,
not by vocabulary), so `"Fui ao médico ontem. O que você acha?"` still writes the
doctor's visit, and a turn that is only a question never reaches the model.

And punctuation is not enough. `"me mudei para porto, onde eu moro?"` is **a
single sentence** — the split reads it as a pure question and the move to Porto is
lost. No punctuation rule solves this, and a list of interrogative words would be
the keyword table that the research already proved to be overfit. The demo started
calling the model itself as an arbiter, only on the turns punctuation marks as
doubtful, with two guards: if the arbiter returns text that is not in the
original, or if it fails, the turn counts as a pure question — an assertion may be
lost, an invention is never written.

**Resolved in the library** (`scene_memory/scene/utterance.py`, exported as
`split_utterance` / `Utterance`): separating assertion from question required a
module, an optional LLM call and eleven tests, and it is a prerequisite for ANY
conversational consumer — without it everyone would reimplement it, probably
without noticing they needed to. The demo deleted its two local copies and now
consumes from the top of the package, which is the proof that the finding closed.

Without a client, `split_utterance` is just the punctuation: deterministic, free,
and correct on most turns. With a client, the ambiguous ones go to the arbiter.
Nothing on the measured research path imports the module, so the frozen protocol
is untouched — this is addition, not change.

In the eval the problem does not exist because corpus and query are separated by
construction — one more case where the benchmark protects the pipeline from an
input that any real consumer produces in the first minute.

### 8. The slot value was optimised for the matcher, not for display — RESOLVED
`repair_triples` concatenates the source clause's modifiers onto the value. That
raises accuracy against the benchmark's lexical `obj_match`, but what comes out
is:

```
user|residence -> "lisboa; eu moro em lisboa e trabalho como engenheiro de software."
```

No consumer shows that to a user.

**Resolved:** `SlotValue` now carries both. `obj` is the enriched value, which
the matcher sees and which nothing changed; `display` is the core the extractor
copied. The pairing is POSITIONAL, done in `build_scene` — not by cutting at the
separator, because 0.56% of objects already come out of extraction with '; '
inside and cutting there would truncate legitimate value. Measured over 6,080
values: 90.6% have enrichment, and in 100% of those the core is an exact prefix
of `obj`.

    displays  'home office'
    matches   "home office; i've recently converted my guest room into a home office"

Nothing in `scene_memory/` reads `display` or `core` — the eval only reads `obj`.
The change is structurally incapable of moving any measured number.

### 9. Split slot: a renamed relation does not supersede — OPEN
The most interesting case, reproduced in a 5-turn conversation:

| turn | text | effect on the scene |
|---|---|---|
| 1 | "Eu moro em Lisboa…" | creates `user\|residence = lisboa` |
| 3 | "Na verdade me mudei para o Porto…" | creates `user\|location = porto` — **a new slot** |

The extractor named the same relation two different ways, so no supersession
happened: the scene keeps both as current facts. And the result depends on how
the question is phrased:

- *"Onde eu moro agora?"* ("Where do I live now?") → **Porto** (`user|location`, turn 3) ✅
- *"Qual é a minha cidade de residência?"* ("What is my city of residence?") → **Lisboa** (`user|residence`, turn 1) ❌

Same conversation, same fact, two contradictory answers. The sibling merge in
`merged_pool` does not save it because it decides by Jaccard over the relation's
tokens, and `residence` and `location` share none.

This is not a demo bug: it is exactly the frontier the `melhoria-leitor` loop
chases, and the hypothesis that attacked it (coverage coefficient, l3c4/l3c5) is
the one that did not pass. It is worth keeping as a live test case for the next
batch — far more readable than a LongMemEval id.

### 10. Six raw protocol parameters, across two signatures — RESOLVED
`version`, `passes`, `assistant_version` on the write side; `merge_sim`,
`prev_aware`, `strict` on the read side. Nobody on the outside knows what `v4` or
`a1` is.

**Resolved:** `SceneMemory` has all of them keyword-only with the frozen protocol
as default — whoever does not know what they are doing chooses nothing, and
changing it remains an explicit decision.

### 11. Composition by speaker (`a1`) was unreachable — RESOLVED
It is conditional on the question (`wants_assistant_facts`) and lived inside
`_retrieve_scene`. A consumer had no way to activate it without reimplementing
the harness logic, and therefore ran a different write side from the measured one
— the library promised "the research pipeline" and delivered almost that.

**Resolved:** `SceneMemory._scene_for(question)` mirrors `_retrieve_scene`. When
the question addresses the assistant, a second extraction (version `a1`) is
merged into the first and the scene is reassembled. The merge is READ-side and
conditional on purpose: rendering assistant facts into every scene tripled the
text and sank the questions about the user (0.641 -> 0.590 measured).

**Declared limit:** the default gate is an ENGLISH regex
(`you|your|yours|assistant`), ported verbatim and measured there (0/336
activations outside the target class). In a Portuguese conversation it **never
fires** — hence the `assistant_gate` parameter, for whoever needs another
language. Changing the default would change the frozen measurement, so it stays
as it is.

A hygiene finding along the way: `wants_assistant_facts` and its regex were
defined TWICE in `answer.py`, byte-for-byte identical, the second shadowing the
first. Duplicate removed.

### 12. A relation canonicalised to empty collided facts with no relation at all — RESOLVED
`canon.slot_key` treats some words as **empty** relations — the list includes
`name`, `who`, `which`, `where`, `current`. It exists for the benchmark, where
*"the name of the current head of X"* has to reduce to *"current head"*.

In a chat, `name` is the real relation — and the result is that the slot key ends
up with a blank relation:

```
(user, name,      loterio)     -> key 'user|'
(user, who,       engenheiro)  -> key 'user|'
(user, current,   no porto)    -> key 'user|'
```

All three fall into the **same slot**, and each supersedes the previous one. The
scene keeps `no porto` as the current value and marks `loterio` and `engenheiro`
as old versions *of the same fact*. Name, profession and city become a single
self-overwriting field. That is how the demo came to show `user|` instead of
`user|name`.

Measured over the 422 dev-set scenes with `eval/bancada_replay.py`: **0 of 19,522
slots** have an empty relation. The benchmark never produces the case, and that
is why the research never tripped over it — it is a consumer bug, invisible to
the eval.

**Resolved:** with no token left over, the key falls back to the raw tokens; the
reduction still applies where it leaves something standing (`"the name of the
current head"` -> `user|head`).

A correction to a measurement of mine: I had counted `slot.relation` — the RAW
relation, which is never empty — and reported 0 occurrences. Counting the
canonical key gives **46 slots out of 19,522**, 4 of them swallowing values: in
`29f2956b` the friend's name, "alex", was superseded by "not stated".

Measured over the 422 against l3c6: delta −0.00237, CI90 [−0.00948, +0.00474] —
does not separate from zero. Three ids moved and all three are selector variance
(two on the measured list of unstable ones; `gpt4_5438fa52` also flipped on a run
with PROVABLY identical code). Zero stable attributable changes. It does not pass
the loop's acceptance criterion and does not try to: it is a corruption fix at
measured zero cost.

### 13. Reading is of ONE slot only — SIGNALLED (composition stays out of scope)
`resolve_query_llm_select` returns a `SlotValue`, not a set. Observed:

```
t1 "meu nome é natan"        -> user|           = natan
t2 "meu sobrenome é lotério" -> user|sobrenome  = lotério
t3 "qual é meu nome?"        -> "Seu nome é Natan."          ✅
t4 "qual é meu nome completo?" -> "Seu nome é Natan."        ❌ surname missing
```

The selector picks the best slot and stops there. No question whose answer
crosses two facts can be answered, and the consumer gets no signal that the
answer is incomplete — it arrives wearing the same face as a complete one.

In the benchmark this does not show up: LongMemEval-S questions aim at a single
fact, and the multi-hop case is a separate experiment, frozen in `feat/multihop`.
For a conversational memory library, though, "full name", "address" and "how much
did I spend in total" are daily bread.

This is not a packaging fix — it is a scope decision, and it was taken in two
parts.

**Done:** the misleading half is closed. `Recollection.may_be_partial` is true
when the question matches slots beyond the one answered, and
`other_matching_slots` names them. The consumer stops receiving a half answer
with the face of a whole one. The signal is deterministic and LLM-free — it
reuses the same token-overlap score as the heuristic resolver, exposed as
`matching_slots`.

Measured in the demo: *"qual é meu sobrenome?"* → `parcial=False`; *"qual é meu
nome e meu sobrenome?"* → `parcial=True, outros=['user|sobrenome']`. The signal
is specific; marking every answer would turn it into noise.

**Out of scope, by decision:** composing the answer from several slots. That is
the multi-hop path, a separate experiment frozen in `feat/multihop` — it enters
as a hypothesis in a loop batch, with paired comparison, not as a library change.

**Residue closed (2026-08-05), by a path other than the expected one.** When
reading moved from one-slot (`ask`) to whole-scene (`answer`), the demo's
`Resposta` was left with `slot` and `turno_de_origem` at `None`: there was no ONE
source slot to point at, because the answer could come from several. Read
provenance solved this — but **not by filling in those two fields**, which remain
`None` and should stay that way. Filling them would be going back to pretending a
single origin exists.

What exists now is `Resposta.fatos`: the list of facts the reader said it used,
each with slot, value, turn, unit and whether it is the slot's CURRENT value. An
answer composed of three facts returns three. The question "where did this answer
come from?" now has an answer; the question "which slot?" still does not — and
that is the right shape.

Not to be confused with multi-hop composition, which remains out of scope: the
reader still does not COMPOSE across facts. Provenance says what it used; it does
not teach it to use more.

### 14. The question leaks into the scene through the question-only turn's unit — RESOLVED
Found in the inspection panel's first real test (2026-08-05): the turn *"Quando
for que eu ligue o meu cão para passear?"* was classified as question-only
(`so_pergunta=True`, nothing extracted on that turn) — and even so the scene has
the fact `(user, action performed, "ligue o meu cão para passear")` with `ts=6`,
confirmed in the cache `chat.v4x2.gemma4_12b.json`.

**Mechanism, located:** `SceneMemory.remember` (memory.py:175) stores
`spoken.asserted or clean` in the unit's text. On a question-only turn, `asserted`
is empty and the fallback writes the WHOLE QUESTION into the unit. On that turn
the guard works (`_extract` does not run) — but the poisoned unit stays in
`units`, and the PER-CONVERSATION re-extraction of the next assertive turn reads
all units, including that one, and extracts a fact from the question. The comment
two lines above says "the question must not get in there"; the `or clean` lets it
in through the back door. It is exactly the measured defect that motivated the
split ("e como que se chama meu nome?" → `(user, name, "não informado")`), coming
back one turn later.

**Resolved (2026-08-05):** a question-only turn **creates no unit at all** — the
turn is recorded (`Turn` with `asserted=""` and normal numbering), the memory is
not. It is the semantics the docstring already declared ("a question asserts
nothing"); the alternative `text=spoken.asserted` would leave an empty-text unit
in the store, an artefact with no meaning. Orphan facts from old caches (the
dirty `t6`) are inert: `from_multi` iterates the units, not the dictionary.
Regression covered by two tests (`test_turno_so_pergunta_nao_cria_unidade` and
`test_pergunta_nunca_chega_ao_extrator`, which records the extraction prompts and
proves the question appears in none of them); the library's whole suite green
(446). The `remember()` path feeds no published number — the eval builds units
straight from the datasets — so no re-measurement is owed.

### 15. Reported speech becomes a full fact; the negation is lost — OPEN, model limit
In the same test: the dragon story says *"**Diziam que** … havia um baú cheio de
ouro"* ("**They said that** … there was a chest full of gold") and later *"**não
havia ouro**, só livros"* ("**there was no gold**, only books"). The scene
recorded `treasure contents|items = "ouro, joias e pedras preciosas"` as a full
fact, and *"aonde estava o ouro?"* ("where was the gold?") answered *"no alto da
montanha azul"* ("at the top of the blue mountain") — the rumour served as truth.

**Minimal repro (2 sentences, real v4 extractor):** *"Diziam que havia um baú
cheio de ouro no alto da montanha. Miguel abriu o baú: não havia ouro, só livros
antigos."* →
`('baú','conteúdo original','cheio de ouro')` + `('baú','conteúdo real','não
havia ouro, só livros antigos')`. The extractor does NOTICE the difference, but
encodes it as an ad-hoc label that varies from run to run ("items"/"actual items"
in the test; "original"/"real" in the repro) — they become distinct canonical
keys, with no link and no status; the negation survives only as a string inside
the value.

**Refined in the second test (2026-08-05, a new session of the same story):** the
extractor labelled the modality ON ITS OWN this time — `baú | conteúdo da lenda`
("chest | legend contents") vs `baú de madeira | conteúdo real` ("wooden chest |
real contents") (yesterday it was `items`/`actual items`, in English; today in
Portuguese: improvisation-by-chance confirmed, and even the SUBJECTS diverged,
"baú" vs "baú de madeira"). And even with "da lenda" written into the render,
*"aonde estava o ouro?"* answered *"no alto da montanha azul"* with no caveat —
but *"era de verdade?"* ("was it real?") answered **"Não."** In other words:
**the modality information does reach the reader, and it only weighs it when the
question interrogates it directly.** That changes the design of an eventual v5:
the bottleneck is less about extracting the mark (the extractor already produces
it, informally) and more about (a) making it a CONTRACT instead of a coin flip
and (b) having the read declare it alongside the answer ("according to the
legend, at the top of the mountain — but the chest held books"), not only under
explicit interrogation.

**Where a modality channel would have to go in (all together, it is not a
patch):** (1) the triple — today a 3-tuple with no place for
`reported/negated/hypothetical`; (2) the extraction prompt — asking for the mark
is a v5 extractor, and v4 is frozen protocol: changing it requires an explicit
decision and re-measurement; (3) `SlotValue` carrying the mark, and
supersession/co-temporal weighing it (the real should beat the reported within
the SAME turn, something the ts-based supersession model does not represent); (4)
the render/read showing the mark so the reader can weigh it. LongMemEval barely
tests reported speech — which is why the gap never showed up in the numbers; the
existing palliative is citation provenance from `facts/`, which audits but does
not decide.

### 16. Exporting the scene deadlocked the entire server — RESOLVED
Symptom reported in testing: a new turn stays on "loading" forever. The process's
threads in `futex_do_wait`, no connection to Ollama, and the last `generate`
completed successfully — the hang was local. Cause: the `/download/cena` handler
did `with sessao._lock:` and, inside it, called `sessao.estado()` — which takes
the SAME lock. `threading.Lock` is not reentrant: the thread deadlocks against
itself while HOLDING the lock, and every subsequent request (`/turno`,
`/estado`) waits forever. One click on "Cena Completa" killed the whole session.

**Resolved (2026-08-05):** no handler touches the lock; `Sessao` exposes methods
that manage it (`estado`, `historico_exportavel`, `fatos_exportaveis`,
`analise_de`). Regression: `test_exportar_cena_nao_deadlocka` (fails in 5s if it
comes back). And the server now registers `faulthandler` on SIGUSR1 — the next
hang prints every thread's stack with `kill -USR1 <pid>`, no archaeology needed.

### 17. A new server inherited facts from the previous conversation — RESOLVED
Confirmed by reproduction: with yesterday's conversation cache in the directory,
a new turn *"levei o meu cão para passear no parque"* answered **"Guardei —
dog's name: mel"**. The conversation key was the literal `"chat"` and the
extraction cache is keyed by (key, version, model) with facts by `unit.id`: the
new server restarts numbering at `t1`, collides with the old ids, and
`extract_session_facts` — correctly incremental — returns the old facts without
calling the model. In-memory history resets on restart; the cache does not:
always a bug, never continuity.

**Resolved (2026-08-05):** the conversation key gets a per-process stamp
(`chat-YYYYmmdd-HHMMSS`). The cache stays incremental within a session — and
never collides across sessions.

### 18. A question IN QUOTES becomes an assertion — and poisons a good slot — OPEN
Third test (2026-08-05, "projeto Atlas" scenario): the turn `"Lucas usa Go?"`
("Does Lucas use Go?") — with quotes — was classified as assertive
(`so_pergunta=False`), ingested, and the extractor produced `(lucas almeida, uso
de go em novos projetos, "go")` — which **superseded the correct value** of the
slot ("apenas para manutenção de sistemas legados" / "only for legacy system
maintenance", t7). The current value became garbage derived from a quoted
question. The next answer (a turn without quotes) still came out right because
`answer()` reads the whole scene with history — but the slot is corrupted.

**Deterministic repro (BOTH paths fail):** `split_utterance('"Lucas usa Go?"',
client)` → `asserted` = the entire text; the same with `client=None` (the
punctuation path — which requires a FINAL `?`, and the string ends in `"`).
Without quotes, both classify it as a question. The obvious fix for the
punctuation path is to ignore quotes/closers when testing for the final `?`; the
LLM path needs a citation example in the split prompt. It touches the library
(`scene/utterance.py`) — fix decision pending.

### 19. "Current total budget?" answers with the INITIAL one, confidently — known limitation, new face
In the same scenario: after updates that changed three line items (marketing
80→110k, infra 200→170k, research 120→150k), *"Qual é o orçamento atual total?"*
("What is the current total budget?") answered **R$ 850,000** — the `orçamento
inicial` ("initial budget") slot, which matches "orçamento" lexically and is
semantically OUT OF DATE (the current one would be the sum of the line items'
current values: 450+170+110+150 = R$ 880,000, or R$ 850,000 under another reading
of the reserve — the text is ambiguous, but the answer came from no arithmetic at
all: it came from the "initial" slot). This is the already-measured multi-slot
aggregation limitation (H4 of the held-out; the scene resolves the validity of
ONE slot), with the aggravating factor of answering with the old value
**confidently** instead of signalling. Aggregative questions ("total", "all
together") are detectable by form — a `may_be_partial`/abstention warning on them
would be more honest than a wrong number said with certainty. Recorded as a limit
plus a read-guard candidate, not as a slot bug.

**Attacked (2026-08-05), with ground truth supplied by the user** (Development
450 + Infrastructure 170 + Research 150 + Marketing 110 + Reserve 30 = **R$
910,000**): the library gained opt-in enumerated reading (`answer(...,
enumerate_totals=True)`, the enumerate-before-counting recipe that paid +6 in the
research — the default path stays byte-identical to what was measured) and the
demo triggers it by the question's FORM (`AGREGATIVA`, PT+EN). Two discoveries
along the way: (a) gemma+think via Ollama returns an empty response — the §2f trap
confirmed again; think stayed OFF, and (b) the model enumerates well and SUMS
badly (it listed items adding to 1,790,000 and wrote 1,840,000) — the sum became
CODE (`recompute_total`), deterministic.

**Final result: R$ 940,000** — the four line items correct with their CURRENT
values, the "initial budget" excluded (second draft of the prompt, positive
clause), exact sum. The 30k difference from ground truth is the RESERVE: the slot
says 60k and the 30k withdrawal lives in another slot — multi-slot derivation
that the 12B without reasoning does not apply even when instructed. That is the
frontier that remains: from "R$ 850,000, flat, confident and wrong" to an
auditable enumeration correct in 4 of 5 items, with the failure mode visible in
the answer.

**Reproduced in a new conversation (2026-08-05, fourth round of exports):** same
answer, R$ 940,000, same four line items correct with CURRENT values, exact sum in
code — the enumerated path is stable across conversations. And the 30k residue was
RE-JUDGED with the scenario's author: the reserve sentence is genuinely ambiguous
(see finding 22) — under the reading the model adopted (60k already net of the
withdrawal), 940 is the COHERENT total; under the ground truth's canonical reading
(60k contribution, 30k withdrawal), 910. What remains a defect of OURS under any
reading is in finding 22: the reserve fragmented into two entities and a derived
number entering as a stated fact.

**Outcome (2026-08-05):** with the scenario disambiguated, finding 22 closed and
the total started coming out exact, **R$ 910,000 in 66 of 67 reads** — and
byte-identical across the 60 measured under control. This finding 19's disease,
answering with the `orçamento inicial`, reappeared ONCE, from a correct scene, and
did not reproduce in 60 attempts. In other words: enumeration with the sum in code
solved finding 19 for real, not by luck of the sample. The single event and its
probable cause are in finding 23.

### 20. The menu attracts facts to existing labels — and supersession erases truth — OPEN

Fourth round of the Atlas scenario (new conversation, 2026-08-05). The same menu
of known attributes ("Known attributes — reuse exact wording") that SOLVES
coreference ("aquele projeto" → `projeto atlas`, measured on 2026-08-04) has a
dark side, now measured three times in the same conversation: content NEIGHBOURING
an existing label is pulled inside it, and supersession turns the wrong label into
the ERASURE of a correct fact:

1. "**Em abril de 2026** ocorreram algumas mudanças" ("**In April 2026** some
   changes occurred" — narrative framing, not an assertion about the project) →
   `projeto atlas|data de início = abril de 2026`, superseding "12 de março de
   2026". The scene started answering WRONG a question it used to answer right.
   The framings "Em maio/junho/julho de 2026:" in turns 3–5 did NOT fire — only
   the full-sentence form "Em X ocorreram mudanças" was read as an assertion.
2. "Ana Beatriz **criou o novo sistema de identidade visual**" ("created the new
   visual identity system" — an achievement) → `ana beatriz|cargo no projeto
   atlas` ("role in project atlas"), superseding "substituiu pedro martins" — the
   real role left the current value, replaced by something that is not a role.
3. "Lucas **começou a utilizar Go, mas apenas para manutenção de sistemas
   legados**" ("started using Go, but only for legacy system maintenance") →
   `lucas almeida|uso de go em novos projetos` ("use of go in new projects"),
   superseding "não utiliza go em novos projetos" — which is still TRUE (the same
   turn says the preference for new projects is still Python and Rust).

4. **Mercúrio scenario (2026-08-05) — the first time this breaks an ANSWER.** "A
   empresa aprovou um **aporte adicional de R$ 80.000**, destinado exclusivamente
   à criação de uma reserva financeira" ("The company approved an **additional
   contribution of R$ 80,000**, earmarked exclusively for creating a financial
   reserve") → was pulled into the existing label `projeto mercúrio|orçamento
   inicial aprovado` ("approved initial budget"), whose current value became the
   whole contribution sentence and whose `r$ 1.000.000` became superseded. Two
   unrelated facts — the initial budget and the contribution — collided in a single
   slot. Measured consequence: the total's enumeration lists `orçamento inicial
   aprovado: r$ 1.000.000` as if it were a line item and gets the total wrong in 5
   of 5 repetitions (finding 23). In cases 1–3 the wrong supersession spoiled the
   slot; here it spoils the aggregated answer, which is the product. **Re-ingested
   from scratch in a new conversation: the collision reappears identically** — the
   entire scene came out byte-identical across both ingestions (see finding 24).

Mechanism: the v4 prompt orders reuse of the exact label, without the
counter-instruction — reuse ONLY when the sentence asserts THAT attribute.
Candidate (not launched): a negative clause in the prompt plus a probe with the
three cases above. Cost to watch: the same force that errs here gets finding 21's
coreference right — touching one without measuring the other is a blind
regression.

### 21. A partial name creates a parallel entity — entity correlation, measured in the wild — OPEN

Turn 5 used only first names ("Lucas tirou férias", "Carlos assumiu", "Mariana
decidiu") and the extractor created NEW subjects — `lucas`, `carlos`, `mariana` —
parallel to `lucas almeida`, `carlos menezes`, `mariana costa`, even with the full
names available in the menu. Consequence: the holiday, the temporary leadership
and the strategic-meeting rule were DISCONNECTED from the canonical entities
("what do we know about Lucas Almeida?" does not see the holiday). As a bonus,
`carlos|liderança técnica temporária = "durante esse período"` ("during that
period") — a deictic that lost its referent (10–24 July) on becoming a slot value.

This is the natural case of the coreference question (2026-08-04): the menu
resolves the demonstrative ("aquele projeto"); the PARTIAL NAME it does not — the
extractor copies the turn's spelling. A cheaper candidate than a prompt change:
DETERMINISTIC subject normalisation on the write side — a short name whose tokens
are a subset of EXACTLY ONE known subject canonicalises to it ("lucas" ⊂ "lucas
almeida", sole candidate); with two candidates, it stays as it came. Zero LLM,
auditable, and the 1-candidate case is the one that showed up.

### 22. A forward reference fragments the reserve — and an INVENTED value enters the scene — RESOLVED IN ATLAS, DOES NOT GENERALISE

> **Caveat (2026-08-05, after the measurement below).** The "resolved" label holds
> for the Atlas text, and only that. The Mercúrio scenario was born with the
> disambiguation recipe already applied — explicit contribution, reserve created
> BEFORE the withdrawal, final value stated out loud — and **even so** it
> fragmented the reserve into five records under four subjects (finding 24). What
> the rewrite fixes is that one sentence; the entity-identity defect on the write
> side remains open. Do not read what follows as "fragmentation is over".

The turn 2 text has a FORWARD reference: "retirando R$ 30.000 da reserva
financeira **criada posteriormente**. Foi criada uma reserva de R$ 60.000 para
despesas inesperadas." ("withdrawing R$ 30,000 from the financial reserve
**created later**. A reserve of R$ 60,000 was created for unexpected expenses.")
The extractor produced three records for ONE reserve:

- `reserva de despesas inesperadas|valor = r$ 60.000` (entity 1);
- `reserva financeira|status = retirou r$ 30.000` (entity 2 — the SAME reserve
  under another name; the delta became a status);
- `reserva financeira|valor original = r$ 90.000` — a number that DOES NOT EXIST
  in the text (arithmetic reconciliation of 60+30 under one of the readings). The
  first FABRICATED value observed entering the scene as a fact.

**Re-judged with the scenario's author (2026-08-05):** the sentence is genuinely
ambiguous — the text does not say where the 60k came from nor whether it is the
creation value or the already-discounted one. The author confirmed as canonical
the reading "additional contribution of 60k, then 30k moved to Marketing" (final
reserve 30k; total R$ 910,000) and proposed a disambiguated rewrite for the
scenario ("A empresa aprovou um aporte adicional de R$ 60.000, destinado
exclusivamente à criação de uma reserva para despesas inesperadas."). In that
light, the model adopted a THIRD defensible reading (60k already net → original
90) — and under it the 940 total of finding 19 is coherent. What remains OUR
defect, under any reading: (a) the SAME reserve became two entities; (b) a number
that is not in the text entered the scene as a stated fact — the scene does not
distinguish derived from asserted. The fix belongs to the WRITE side (entity
identity, the same family as finding 21), not to the reader; and the scenario,
with the disambiguated wording, starts measuring memory instead of interpretation.

**Measured with the rewrite applied (2026-08-05).** The disambiguated scenario
became a file — `demo/chat/cenario_atlas.json`, with ground truth and the original
text preserved alongside — reusing byte for byte the t2 that already existed in
`results/sonda_v5_delta/sonda_v5_delta.py`. Four new conversations through the
demo's path. Both defects vanished:

| defect | before | with the rewrite |
|---|---|---|
| `reserva financeira\|valor original = r$ 90.000` (fabricated) | present | **absent** |
| the same reserve as two entities | 2 | **1** (`reserva para despesas inesperadas`) |
| the final 30k in the scene | absent | `valor após retirada = r$ 30.000` |

And `marketing` started superseding correctly (80 → 110k). The scene came out
IDENTICAL across all four conversations, compared slot by slot.

The prediction that fragmentation would survive the rewrite was WRONG, and the
reason matters: the rewritten t2 changes two things, not one — the explicit
contribution (which undoes the VALUE ambiguity) and the REORDERING, which creates
the reserve before the withdrawal and undoes the forward reference. What killed
the fragmentation was the reordering. This finding's title already said what the
disease was; the value ambiguity was the neighbouring lesion, not the cause.

**Residue, open:** the same 60k stays in the scene TWICE, under two subjects —
`empresa|aporte adicional aprovado = r$ 60.000` and `reserva para despesas
inesperadas|valor inicial = r$ 60.000`. It is not an invented value (both are in
the text): it is the same money counted as two facts, the smaller version of
finding 21's entity-identity problem. If it enters the arithmetic, the total
becomes 970k — but the enumeration ignored it in **67 of 67** reads (finding 23),
including the one that erred for another reason. Trap armed, never sprung: the
double record is in the scene, not in the answer.

### 23. The enumeration lists the SUPERSEDED value when the scene collides — deterministic, 5/5 — OPEN

> **This finding was written three times in the same day. The sequence is worth
> reading; it is instructive about the cost of concluding from small n.**
>
> 1. *"It is not deterministic, 5 out of 6"* — n=7, with the count wrong (there
>    were 7 reads, not 6). It proposed fixing the reader.
> 2. *"Deterministic and correct, 60/60; the single failure is probably an Ollama
>    cache artefact"* — n=60 on the Atlas scenario. It concluded that the
>    structural fragility described below was NOT firing, and that touching the
>    reader would be a bad deal.
> 3. **This one.** The Mercúrio scenario (2026-08-05) falsified draft 2: the same
>    failure fires **5 out of 5**, byte-identical. The reader was never
>    non-deterministic. It is deterministically RIGHT when the scene is clean and
>    deterministically WRONG when a slot has collided. The 60 Atlas measurements
>    measured a clean scene and were read as if they measured the reader.

With the scenario disambiguated (finding 22), the scene came to contain everything
the answer needs. The read matched ground truth in **66 of 67** measurements:

```
orçamento para desenvolvimento:    r$ 450.000
orçamento para infraestrutura:     r$ 170.000
orçamento para pesquisa:           r$ 150.000
orçamento para marketing:          r$ 110.000
reserva para despesas inesperadas: r$  30.000
Total: 910.000
```

A single read — the FIRST of them all — returned **R$ 1,700,000**, erring in two
ways at once: it included `orçamento inicial: r$ 850.000` as if it were a line
item — the double counting that finding 19's second prompt draft had eliminated —
and it listed the SUPERSEDED marketing, r$ 80,000, instead of the current r$
110,000.

That read's scene is **identical** to the ones that got it right, slot by slot,
zero differences. There is no memory defect to fix here.

**Measured with n=60 (2026-08-05), across two arms:**

| arm | condition | result |
|---|---|---|
| turn 6 | new conversation per trial, question as the first read | **30/30** |
| re-read | one scene only, question repeated | **30/30** |

And the number that settles it: the 60 answers are **a single string** —
textually distinct ones: 1. Byte-identical, with the five line items correct,
without a single appearance of the `orçamento inicial` or the superseded
marketing. This is not "almost always right, with variance": it is a
deterministic reader. The re-read arm, which I had designed as a control to
separate "the first read is fragile" from "1 in N fails at any position",
separated nothing — because there was nothing to separate.

By the rule of three, 0 failures in 60 puts the ceiling of the 95% interval at
~5%; with the single failure at the beginning, the observed rate is 1/67 ≈ 1.5%.
Cost: 12.8 min of wall clock, median 24.8 s per complete conversation.

**The hypothesis that remains, and that I did NOT test.** What was unique about
the read that failed: it ran on a freshly started server while the same Ollama
slot had just processed the OLD scenario's conversation — the ambiguous version,
whose turns 1, 3, 4 and 5 are identical to the new one's. The Ollama log shows
context reuse by prefix similarity (`selected slot by LCP similarity, sim_best =
0.734`). Two versions of the same scenario share a long prefix, and the wrong
answer, 850k with the old marketing, is literally the answer from finding 19's
FIRST round. That is suggestive, not demonstrated: I never reproduced the
condition. The deciding test is cheap and specific — run the old scenario and,
without restarting Ollama, run the new one right after, a few dozen times. Until
that runs, the most honest statement is: one divergence, cause not established,
outside the reader.

**The mechanism is in the shared component.** `render_scene` (in
`scene_memory/scene/answer.py`) dumps ALL values of each slot — current and
superseded — into a numbered list in chronological order, with no mark of which
is which. This is on purpose: the normal reader needs the history to answer
"where did I live BEFORE?" (that is `prev_aware`). But it means the enumeration
receives both marketing lines, 80k and 110k, indistinguishable, and
`SYSTEM_ENUMERATE` asks the MODEL to resolve both things by instruction: "Use the
MOST RECENT value of each part" and "a line that already represents the whole (an
overall or initial total) is the answer to recompute, never an item to list".
Both rules are prompt clauses over a structure that does not guarantee them — and
both failed together in the same read.

**In Atlas this fragility did not fire**: 60 reads applied both rules correctly,
without varying by a comma (reproduction in
`results/taxa_achado23/taxa_achado23.py`; the 60 raw answers in
`taxa_achado23.json` next to it). Hence draft 2 concluding the risk was
theoretical. It was not — it just needed a scene where the rule was hard.

**Falsification, Mercúrio scenario (2026-08-05).** A scenario written by the
author, structurally parallel to Atlas, 6 turns. Twenty memory questions; 18
correct. The total one:

```
orçamento inicial aprovado: r$ 1.000.000   <- SUPERSEDED, and not a line item
valor para desenvolvimento: r$ 500.000
valor para infraestrutura:  r$ 220.000
valor para pesquisa:        r$ 180.000
valor para marketing:       r$ 130.000
aporte adicional aprovado:  r$ 80.000      <- the contribution, not the reserve
Total: 2.110.000                            (ground truth: 1.080.000)
```

**5 out of 5 repetitions, byte-identical.** The prompt's two rules failed
together, as in the single Atlas read: it listed the overall total as a line item
AND used a superseded value. The difference between the scenarios is not in the
reader — it is in the scene. In Mercúrio the slot `projeto mercúrio|orçamento
inicial aprovado` had its current value OVERWRITTEN by the contribution sentence,
pushing `r$ 1.000.000` into superseded (this is case 4 of finding 20). The reader
received both lines indistinguishable and took the wrong one — exactly the
mechanism described above, now with an established cause.

Two pieces of evidence that the problem is one of READING and not of knowledge:
the same scene answers **"Reserva = R$ 50.000"** correctly when asked in
isolation, and answers 18 of 20 correctly. The information is there; it is the
enumeration that does not use it.

**Candidates, now with a measurable target:** (a) mark the current value in the
rendering — `render_scene` already knows which is `slot.current` and today throws
that information away; the mark serves both reads, because a question about a
previous state still sees the whole history; (b) filter in CODE the lines the
enumerated read must not list, as the sum is already recomputed in
`recompute_total`. Both touch a component SHARED with the measured path, so they
go in as opt-in, with the default byte-identical — the same discipline as
`enumerate_totals`.

**Acceptance gate, fixed BEFORE running:** Mercúrio 2,110,000 → 1,080,000; Atlas
STAYS at 910,000; the other 19 Mercúrio questions do not regress. Failing any one
of these kills the hypothesis and throws the fix over to the write side.

**Read provenance does NOT close this finding (2026-08-05).** The library gained
verified citation — the reader says which facts it used and the code flags when
one of them is not the slot's current value (`valor_superado`). That is exactly
the failure mode described here. But it **does not reach the enumerated path**,
which is where this finding lives: `answer(enumerate_totals=True)` returns
without requesting or resolving a citation, by declared decision — stacking the
citation request on top of `SYSTEM_ENUMERATE`, which is already a replacement of
the last sentence, is the stacking that cost −15 in 156.

In other words: Mercúrio's aggregative question still returns 2,110,000 with no
alert at all. The instrument exists and is pointed somewhere else.

**What changed in favour of extending it one day:** the prereg gate measured the
cost of asking for a citation on the DEFAULT path and it was nil — 120/422 →
122/422, 10 discordant, McNemar p = 0.754, against a minimum detectable effect of
4–5 points (`results/portao_citacao/RESULTADO.md`). The fear of stacking
instructions, which came from the −15 in 156, was not confirmed on that pass. That
does not authorise stacking on the enumerated path — it is another prompt and
another route — but it makes the question cheap to test rather than theoretical:
run the enumerated path with citation and compare paired, as this gate did.

### 24. A parallel entity born from CORRUPTED SPELLING — finding 21's fix does not catch it — OPEN

Mercúrio scenario, turn 2. The extractor produced the subject **`projeto
mercúário`** — a spelling that **does not exist in the source text** (verified by
code: `'mercúário' in source` is `False`; the text only has `Mercúrio`). It is not
a partial name nor an abbreviation: it is a model typo becoming an entity.

This separates finding 24 from 21. The cheap candidate recorded in 21 —
deterministic normalisation by token SUBSET ("lucas" ⊂ "lucas almeida") — **does
not catch this case**: "mercúário" is not a subset of "mercúrio", it is a
character corruption. The remedy would be edit distance, which is another class of
risk: merging by string similarity can glue genuinely distinct entities together
("projeto atlas" / "projeto atlas nexus"), and that risk does not exist in the
subset rule. Recorded separately so that finding 21's fix is not credited with
solving something it does not.

**The context in which it appeared**, which is the real damage: the SAME Mercúrio
reserve ended up spread across five records under four subjects —

```
projeto mercúrio  | aporte adicional aprovado  = r$ 80.000
projeto mercúrio  | uso da reserva financeira  = utilizando r$ 30.000 dessa reserva
projeto mercúrio  | reserva financeira         = passou a possuir r$ 50.000
projeto mercúário | reserva financeira         = destinado exclusivamente à criação…
reserva financeira| valor atual                = r$ 50.000
```

This is finding 22 (the reference that fragments the reserve) reappearing in a NEW
scenario, written to be unambiguous from the start — which shows that the
fragmentation was not an effect of the Atlas text's ambiguity, but of the way an
amount that changes within the same turn is written. The fix is still entity
identity on the WRITE side, and it now has two families of cause: partial name
(21) and corrupted spelling (24).

**Reproduction of the WRITE (2026-08-05).** The scenario was re-ingested from
scratch, in a new conversation (new key, no cache reuse — extractions took from
1.9 to 7.0 s, model time, not cache time). The scene came out **byte-identical**:
34 slots in both, no slot present in only one of them, no divergent current value.
The entity `projeto mercúário`, the reserve's four subjects and the `orçamento
inicial aprovado` collision all reappeared. Validation repeated 18/20, with the
SAME two failures and the same wrong total of 2,110,000.

This takes findings 20 (case 4), 23 and 24 out of the "accident of one extraction"
category: with n=1 ingestion they could have been sampling noise, and they are not.
Scope caveat, so as not to inflate the conclusion: extraction runs at temperature
0, so identical prompts producing identical outputs is CHEAP determinism. It
confirms the defects are a property of the (scenario, model) pair; it says nothing
about their surviving another model or another seed. Reproduction in
`results/mercurio/` — `revalida_mercurio.py` (ingestion + validation, comparing the
two rounds), `perguntas_mercurio.py` (the 20 questions with the author's ground
truth) and the JSON of both rounds.

## Proposed shape for the public API

A suggestion to validate, not a decision:

```python
from scene_memory import SceneMemory, Protocolo

memoria = SceneMemory(cache_dir=..., protocolo=Protocolo())   # defaults = frozen protocol
memoria.escreve(texto, falante="user", ts=...)                # incremental, cache by content
resposta = memoria.pergunta("onde eu moro?")                  # -> value, slot, source unit
memoria.cena                                                   # inspection ready to use
```

This solves 1, 2, 3, 5, 7 and 10 at once, because the object becomes the owner of
the cache, of the repair and of the write/read separation. Left out — and
deserving their own decision — are findings 8 (canonical vs enriched value) and 9
(split slot), which are research, not packaging.
