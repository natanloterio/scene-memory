# scene-memory

MVP + benchmark harness para a **camada de cena** em memória de agentes: uma
memória que não só *acha* o fato certo, mas resolve *qual versão ainda vale*.
Spec completa: `../memoria-longo-prazo-agentes/spec-scene-memory-mvp.md`.
Jornada navegável (gráficos + glossário): `docs/journey.html`.

**Estado: consolidado no Estágio 2h.** Tudo offline (Ollama local), métricas sem
juiz-LLM, com validação held-out e guardas anti-overfit ao longo de toda a jornada.

## Resultado (a conclusão, no topo)

Testado em dois regimes, contra baselines duros (full-context + busca lexical):

| regime · métrica | baseline | nossa arquitetura | Δ |
|---|---|---|---|
| Conversa real · **scene-reader** (lê a cena comprimida) | 0.513 † | **0.615** | **+0.102** · 16× menos entrada |
| Conversa real · resolução na **leitura** (afogado) | 0.462 | 0.577 | +0.115 |
| Templado · conflito 32k | 0.773 | **0.833** | +0.060 |
| Conversa real · cena pura **sem leitor** (`obj_acc`) | — | 0.513 | ~89% do leitor |
| Conversa real · cena pura · só **contagem** | — | 0.632 | ≈ leitor |

† mesmo modelo (gemma4:12b) lendo as 5 sessões cruas (~9000 palavras); o
scene-reader lê a cena comprimida (~556 palavras). Ressalva honesta: um leitor cru
*mais forte* (qwen2.5-coder:14b, prompt limpo) também chega a 0.615 — a cena
**iguala** um leitor forte a 16× menos entrada, e supera o *mesmo modelo* no cru
(+0.102). O ganho é "nivela um leitor barato ao forte, com muito menos entrada",
não "bate todo leitor cru".

**Veredito:** a camada de cena vence de duas formas. (1) Como **camada de leitura**,
resolve validade e supera o baseline ingênuo (+11.5 pts, iguala o oracle). (2) Como
**compressão**, transforma 123k tokens de conversa em ~550 palavras deconflitadas
que um leitor pequeno responde **melhor que lendo o texto cru** (+0.102 no mesmo
modelo, 16× menos entrada) — porque a cena tira exatamente o ruído que confunde o
leitor. E há um caminho **sem leitor** (0.513, ~89% do leitor) para quem quer custo
zero de inferência. **Recuperação nunca foi o gargalo** (recall@5=1.000 mesmo
afogado em 123k tokens).

## Rodar

```bash
cd scene-memory
python3 -m scene_memory.cli list
python3 tests/test_core.py                                          # 16 testes
# recuperação (sem LLM):
python3 -m scene_memory.cli run --dataset lme_ku_s --retriever bm25 grep vector --k 1 5
# cena estrutural em conversa real (precisa de Ollama local + gemma4:12b):
python3 -m scene_memory.cli scene-query-conv --dataset lme_ku_s \
    --resolver-model ollama:gemma4:12b --select-model ollama:gemma4:12b
```

Núcleo em stdlib pura (sem `pip install`, sem rede). LLM local via Ollama para
extração/seleção; dados baixáveis via `eval/fetch_*.py`.

## Estágio 0 — as peças do chão (histórico da jornada)

_Abaixo, o ponto de partida. Os estágios seguintes (§1–§2h) evoluem estes stubs
para o sistema medido na tabela de resultado acima._

| Peça | Arquivo | Estado (no Estágio 0) |
|---|---|---|
| Tipos (MemoryUnit, Example, Scene, Slot) | `scene_memory/types.py` | ok |
| Métrica primária `recall@k` + MRR (exata, sem juiz) | `scene_memory/metrics/recall.py` | ok |
| Probe caseiro de update de entidade (12 casos, anotado à mão) | `scene_memory/datasets/probe.py` | ok |
| Baselines de recuperação: BM25, grep, vector (hashing offline) | `scene_memory/retrieve/` | ok |
| `scene_stub` — cena-como-query (STUB, sem resolução real) | `scene_memory/retrieve/scene_stub.py` | stub |
| Resolução de entidade (heurística boba) | `scene_memory/scene/resolver.py` | stub |
| Harness + CLI + agregação por categoria | `scene_memory/harness.py`, `cli.py` | ok |
| Full-context / seam de LLM (E2E) | `scene_memory/baselines/full_context.py`, `reader/` | precisa de chave |

## Resultado do Estágio 0 (probe, offline)

Categoria `update` (o alvo do probe — um fato é dito e depois atualizado):

| retriever | recall@1 | recall@5 | MRR |
|---|---|---|---|
| bm25 | 0.20 | 0.50 | 0.33 |
| grep | 0.40 | 0.50 | 0.45 |
| vector (hashing) | 0.20 | 0.50 | 0.33 |
| scene_stub | 0.20 | 0.50 | 0.33 |

Categoria `stable` (fato dito uma vez, sem update): recall@1 = 1.00 para todos.

**Leitura:** a recuperação lexical/vetorial não ranqueia o fato **atualizado**
acima do antigo — é o problema que a camada de cena deve atacar. `scene_stub`
empata com BM25, que é o estado **correto** antes da resolução de entidade real
(Estágio 1). O sinal de valor está em `recall@1` e MRR; `recall@3/5` são menos
seletivos mesmo com padding.

## Avisos honestos (dívidas conhecidas)

1. **O probe mistura duas dificuldades.** Alguns fatos-ouro são reformulados
   sem a palavra-chave da query (ex.: "comprei um Honda Civic" para "qual carro
   tenho?"), então testam **lacuna de vocabulário** além de new-vs-old. Para um
   teste limpo de H1, garantir que o ouro contenha o termo-chave da query — aí a
   única forma de acertar é por recência/entidade, não por keyword. _(próximo
   refinamento do probe.)_
2. **`scene_stub` e o resolver são placeholders.** Números de "cena" não são
   significativos até a resolução de entidade real (Estágio 1) + E1b passar o
   piso. Isso está marcado no código.
3. **Vector é um hashing embedder offline** (fraco de propósito). Trocar por um
   embedder real — e mantê-lo **fixo em todas as condições** (lição MemDelta).
4. **Full-context / E2E precisam de chave.** O seam de LLM está fiado
   (`reader/base.py`), mas `default_client()` devolve `EchoClient` sem chave.
   A acurácia ponta-a-ponta (juiz estrito, FAMA, abstenção) entra no Estágio 0.5.

## O loop de busca (search)

Busca variações de um retriever parametrizado (`retrieve/candidate.py`) até
achar uma que **supere o baseline — mas com guarda contra overfitting**.

```bash
python3 -m scene_memory.cli search --dataset probe --target update --guard stable --k 1 --quiet
```

Cada variação é uma config: `lexical` × `w_r` (peso de **warmth/recência**, um
multiplicador de re-ranking) × `w_e` (boost de entidade). O baseline (plain
BM25) é o ponto `w_r=w_e=0` do mesmo espaço.

Duas guardas evitam decorar a prova:

1. **Bootstrap pareado** — um candidato só "vence" se o CI de 90% do ganho
   por-exemplo tiver o limite inferior acima da margem. Descarta ganhos de sorte.
2. **Held-out leave-one-out** — o número honесto. Para cada exemplo, a busca
   inteira é refeita nos outros e o config escolhido é medido no exemplo que
   nunca viu. Estima o *procedimento de busca*, não um config cherry-picked.

### Achado do Estágio 0 (probe)

| | update recall@1 |
|---|---|
| baseline (BM25) | 0.20 |
| **in-sample** (busca nos 12 exemplos) | **0.50** |
| **held-out** (leave-one-out, honesto) | **0.40** |

A queda 0.50 → 0.40 é a **inflação por viés de seleção**, quantificada. O lever
de **recência/warmth** é **real e estável** (9/10 folds escolheram o config de
recência forte) e melhora o held-out em +0.20 — **mas o CI encosta em 0**: com
n=10 não há poder estatístico para cravar significância. Direção certa (é o
warmth do diagrama do controller), confirmação exige os benchmarks reais.

> **Aviso:** "superar a performance" em 12 exemplos é gerador de hipótese, não
> resultado. O `w_r=8` extremo explora a estrutura do probe (o update é sempre
> a última menção) e não conserta os casos de lacuna de vocabulário (o ouro sem
> keyword). Confirmar em STALE / MemoryAgentBench com correção para múltiplas
> comparações antes de qualquer alegação.

## Testado contra MemoryAgentBench (dados reais)

FactConsolidation (Conflict Resolution), baixado do HuggingFace via
datasets-server (JSON, sem parquet lib). Loader: `datasets/mab.py`.

```bash
python3 eval/fetch_mab.py sh_6k                       # cacheia offline
python3 -m scene_memory.cli run    --dataset mab_fact_sh_6k --retriever bm25 grep vector --k 1 3
python3 -m scene_memory.cli search --dataset mab_fact_sh_6k --target conflict --guard stable --k 1 --quiet
```

**Métrica: retrieval-recall PROXY** (units = os 455+ fatos; gold = a linha de
evidência que suporta a resposta-ouro; conflito = mesmo sujeito+relação aparece
com valor diferente). **Não é** a acurácia oficial do MAB (`substring_exact_match`
de um leitor LLM) — é judge-free e mede a recuperação, que é o que iteramos.

Resultado do loop de busca (`conflict recall@1`, held-out leave-one-out):

| escala | n conflito | baseline (BM25) | selecionado (held-out) | delta | CI 90% | veredito |
|---|---|---|---|---|---|---|
| sh_6k | 74 | 0.811 | **0.946** | +0.135 | [+0.054, +0.216] | **significativo** |
| sh_32k | 66 | 0.758 | **0.924** | +0.167 | [+0.061, +0.273] | **significativo** |

O vencedor é `grep` (score lexical grosseiro → mais empates entre linha
antiga/nova → o tie-break de recência resolve), estável em 66-73/74 folds. A
vitória **aguenta e cresce** de 6k → 32k; o baseline cai com a escala (reproduz
degradação escala-dependente, arXiv:2605.07313).

### O achado que importa mais

Retrieval-recall aqui é **0.76–0.95**, mas a acurácia end-to-end real do MAB
(Mem0) é **~18%**. O gap gigante **não está na recuperação — está na montagem /
leitura pós-recuperação.** O harness reproduziu, de forma independente, a
conclusão de arXiv:2606.01435 ("o gargalo é a montagem pós-recuperação, não o
armazenamento nem a busca"). Ou seja: a linha certa quase sempre é recuperável;
os sistemas falham *depois*. O próximo experimento de valor é **end-to-end** (com
leitor LLM) para reproduzir os ~18% e testar se dar ao leitor um sinal explícito
de recência/validade fecha o gap.

### Ressalvas honestas

- Proxy de recuperação, não a métrica oficial (esta precisa de leitor LLM).
- Só single-hop (`sh`); falta multi-hop (`mh`) e as escalas 64k/262k.
- A "vitória" é BM25 → grep: real e significativa, mas no regime de recuperação,
  que **não** é onde o campo falha (o gargalo é downstream).

## End-to-end: atrás dos ~18% (leitor LLM real, local via Ollama)

Métrica oficial-style do MAB (`substring_exact_match`, judge-free). Três
condições isolam ONDE o leitor falha (`eval/e2e.py`):

```bash
python3 -m scene_memory.cli e2e --dataset mab_fact_sh_6k --model ollama:qwen2.5-coder:14b \
    --conditions full topk topk_rec --k 8
```

- **full**: leitor vê todos os 455 fatos (baseline full-context).
- **topk**: top-8 recuperado (grep), ordem de score.
- **topk_rec**: os mesmos 8 fatos, ordem **cronológica** + regra "o fato
  posterior prevalece" — o sinal de recência entregue ao leitor **por instrução**.
- **topk_resolved**: dedup por (sujeito, relação) mantendo só o mais recente
  **antes** do leitor (invalidação estilo Zep no read time) — a "Correção 2"
  feita **estruturalmente**, sem depender de o leitor obedecer regra.

`conflict` accuracy (n=74 conflitos, sh_6k):

| condição | qwen2.5:0.5b | qwen2.5-coder:14b |
|---|---|---|
| full (455 fatos) | **0.149** | 0.446 |
| topk (score order) | 0.608 | 0.014 |
| topk_rec (instrução) | 0.29 | 0.905 |
| **topk_resolved (estrutural)** | **0.743** | **0.892** |

**Achados:**

1. **Reproduzimos os ~18%.** O leitor full-context (0.5b) faz **0.149** em
   conflito — quase exatamente os ~18% do Mem0 no campo. E não é recuperação
   (recall era 0.95): é o leitor **se afogando em 455 fatos**.
2. **O gargalo é a montagem/leitura, consertável no read time.** A mesma seleção
   de 8 fatos, apresentada certo, leva o conflito de 0.01 para ~0.9.
3. **Resolução estrutural > instrução, e é robusta ao leitor.** `topk_resolved`
   (dedup keep-newest) é a melhor ou empatada nos DOIS modelos (0.743 / 0.892),
   enquanto `topk_rec` (instrução) só funciona no leitor capaz (0.905) e falha no
   fraco (0.29, não segue a regra). Tirar o conflito **antes** do leitor não
   depende de ele obedecer nada — é a invalidação por contradição do Zep,
   validada no read time.
4. **Vence até o prior paramétrico.** FactConsolidation tem gold contra-factual
   (goaltender→"pesäpallo" sintético vs "ice hockey" do mundo real). Quando o
   dedup deixa só o valor novo, o 14b confia nele (0.892) e larga o próprio prior
   — a resolução estrutural resolve o override de conhecimento de mundo.

### Resolver de entidade real (Stage 1) + escala 32k

`scene/resolver_llm.py` substitui o `slot_key` templado por **extração de triplas
(sujeito, relação, objeto) via LLM em lote, cacheada** — o mecanismo de Mem0/Zep.
Condição `topk_resolved_llm`. Rodado no 14b como leitor E extrator:

| conflict acc | sh_6k (n=74) | sh_32k (n=66) |
|---|---|---|
| topk (sem resolução) | 0.014 | 0.076 |
| topk_resolved (heurístico exato) | **0.892** | **0.909** |
| topk_resolved_llm (resolver LLM real) | 0.878 | 0.848 |
| **acurácia do resolver LLM** | **0.473** | **0.470** |

**Achados (o gargalo de resolução, medido):**

1. **Na data templada, o heurístico exato ganha do resolver LLM** (0.909 vs
   0.848 no 32k). O resolver LLM agrupa só **~47%** dos pares de conflito: como
   extrai cada fato independente, a string da relação varia de leve ("is
   associated with the sport of" vs "associated with…") e o match exato de slot
   erra ~53%. É a "resolução de entidade é o gargalo" (§9) virando número.
2. **A acurácia do resolver é estável na escala** (0.473 → 0.470 de 6k → 32k), e
   a vitória da resolução estrutural **aguenta o 32k** (topk 0.076 → resolved ~0.85–0.91).
3. **Confound honesto:** o resolver LLM ainda chega a 0.848 apesar de 47% de
   agrupamento porque, quando falha o dedup, `resolve_latest` cai na apresentação
   cronológica, que o 14b já usa bem (topk_rec=0.905). Num leitor fraco (que não
   usa ordem cronológica) o gap heurístico-vs-LLM seria maior — é lá que a
   qualidade do resolver pesa de verdade.
4. **O que faltaria pro resolver LLM valer:** canonicalização das relações
   (vocabulário controlado ou cluster por embedding) em vez de match exato de
   string. Na data templada o heurístico já é exato; o resolver LLM só compensaria
   em dados parafraseados/não-templados — que o FactConsolidation não é.

Bug corrigido no caminho: o cliente extrator usava `num_predict=32` (default do
Ollama), cortando cada lote de 40 fatos em ~1 tripla (12/455 extraídas). Com o
limite ajustado, 2310/2311 no 32k.

Custo honesto: no 0.5b, `topk_resolved` derrubou `stable` de 1.0 → 0.885 —
o heurístico de `slot_key` às vezes funde slots demais e descarta um fato
necessário. É o gargalo de **resolução de entidade** (§9) aparecendo: a
qualidade da resolução limita o ganho. O `slot_key` é um stand-in templado; o
resolver real (Estágio 1) reduz esse custo.

Ressalvas: single-hop / 6k / dois modelos locais; `gpt-oss:20b` não roda no
`/api/generate` (formato de reasoning) — pulado. O seam OpenAI existe
(`reader/clients.py`) mas não foi usado (não gastar créditos sem pedir).

## Construtor de cena (Stage 1 — finalizado)

`scene/scene.py` é a estrutura de verdade: ingere fatos + triplas e os organiza
em **slots** por (sujeito, relação) canônicos. Cada slot guarda seus valores no
tempo; o **atual** é o mais novo, os antigos ficam **superseded** (não deletados
— invalidação estilo Zep). Expõe `current_units()` (a visão deconflitada),
`slot_of()` (resolver drop-in), `conflicts()` e `open_slots()`.

A peça que faltava era **canonicalização de relação** (`scene/canon.py`): a
relação colapsa no conjunto de tokens de conteúdo (copulas/preposições/artigos
fora), então "is associated with the sport of" e "associated with the sport of"
caem no mesmo slot **sem precisar de embedding**. É o conserto do gargalo dos 47%.

**Agrupamento dos pares de conflito** (o resolver acerta o slot?):

| | match exato (LLM cru) | **canonicalizado (Scene)** | heurístico templado |
|---|---|---|---|
| sh_6k | 0.473 | **0.703** | ~1.00 |
| sh_32k | 0.470 | **0.697** | ~1.00 |

**A qualidade do resolver é o gate — confirmado no leitor** (0.5b, sh_6k, conflict acc):

| resolução | grouping | conflict acc |
|---|---|---|
| topk (sem resolução) | — | 0.608 |
| topk_resolved (heurístico) | ~1.00 | **0.757** |
| topk_resolved_scene (canônico) | 0.70 | 0.635 |
| topk_resolved_llm (cru) | 0.47 | 0.527 |

A acurácia em conflito **rastreia monotonicamente o agrupamento**. A
canonicalização recuperou +11 pontos (0.527 → 0.635). Notas honestas:

- O **resolver LLM cru (0.527) fica ABAIXO de não-resolver (0.608)** — um resolver
  ruim é ativamente prejudicial (dedup erra e derruba `stable`).
- Na data **templada**, o heurístico exato ainda ganha (agrupa ~100%). A Scene
  canônica só compensaria em dados **parafraseados/não-templados**, onde o
  heurístico quebra — que o FactConsolidation não é. É a próxima coisa a testar.
- Canonicalizar por conjunto-de-tokens às vezes **funde slots demais** (perde
  ordem/identidade), derrubando `stable` para ~0.85. Melhorar: incluir o sujeito
  canônico com mais cuidado, ou clusterizar relações por embedding.

## Dados não-templados: LongMemEval (o teste que humilha a conclusão do MAB)

`datasets/lme.py` carrega o LongMemEval **oracle** (conversa natural real),
categoria **knowledge-update** (78 conflitos, 2 sessões de evidência cada: valor
antigo + atualizado). Matcher relaxado (aceita alternativas de resposta livre).

Leitor 14b, conflict/knowledge-update accuracy:

| condição | MAB sh_6k (templado, 455 fatos) | LongMemEval KU (real, 2 sessões) |
|---|---|---|
| full / drowning | 0.149–0.446 | **0.590** |
| + recência / resolução | **0.90** | 0.577 (sem ganho) |

**O achado que fecha a etapa — e bota limite na tese:**

No LongMemEval oracle, o leitor já faz 0.59 sozinho e a recência **não acrescenta
nada**. Isso não contradiz o MAB — **explica** o MAB. A vitória dramática lá
(0.01 → 0.9) vinha de **dois artefatos do design do FactConsolidation** que o
LongMemEval oracle não tem:

1. **Afogamento:** MAB tinha 455 fatos no contexto; o oracle tem só as 2 sessões
   de evidência. Sem distratores pra afogar o leitor, não há o que resolver.
2. **Gold contra-paramétrico:** MAB usa updates sintéticos que brigam com o
   conhecimento de mundo (goaltender→"pesäpallo"); o LongMemEval tem respostas
   reais plausíveis ("$400,000", "25:50"), então o leitor não luta contra o
   próprio prior.

**Conclusão honesta:** o valor da camada de cena / resolução é **real mas
dependente de regime** — ela paga quando o leitor está **afogado em distratores**
(os 455 fatos do MAB, ou o haystack completo de 115k tokens do LongMemEval-S),
não no cenário oracle limpo. O teste de verdade da cena em dados não-templados é
o **LongMemEval-S com haystack completo** (recuperar as 2 sessões de evidência
entre ~30–50 distratoras, depois resolver) — aí o afogamento volta e a
recuperação + resolução deveriam importar de novo. Isso é a próxima empreitada
(o `_s` são 278 MB; o `_m` 2.7 GB).

E o `slot_key` templado, como esperado, **colapsa** em texto conversacional (não
há "N. sujeito relação de objeto" pra cortar) — só o resolver semântico (triplas
+ canonicalização) tem chance nesse regime, mas medi-lo precisa do haystack
completo pra ter o que resolver.

## Estágio 2 — o afogamento volta (LongMemEval-S) e o `scene_query` de verdade

### 2a. Afogamento em dado real recupera o ganho da recência

`datasets/lme.py` passou a carregar o **LongMemEval-S** (`lme_ku_s`): haystack
completo, **~50 sessões / ~123k tokens por pergunta**, 2 de evidência afogadas
entre ~48 distratoras. É o teste que a etapa anterior apontou como decisivo.

Primeiro, a recuperação (sem LLM, judge-free) — ela **não** é o gargalo nem
afogada: `bm25 recall@1=0.949 recall@5=1.000 MRR=0.971` (grep@1=0.885,
vector@1=0.410). Lexical acha a evidência quase sempre, mesmo a 123k tokens.

Leitor 14b, estreitando 50→5 sessões e depois lendo (knowledge-update, n=78):

| condição | LME oracle (2 sessões) | **LME-S (afogado, top-5 de ~50)** |
|---|---|---|
| `topk` (ordem de score) | 0.590 | **0.462** |
| `topk_rec` (cronológico + "o recente vence") | 0.577 (sem ganho) | **0.577** (+0.115) |

**A recência volta a pagar — e recupera o nível do oracle.** No oracle limpo
(2 sessões) ordenar por recência não muda nada. Com o afogamento de volta, o
`topk_rec` dá **+0.115** sobre o `topk` e reencontra 0.577 ≈ oracle 0.59. Ou
seja: a "Correção 2" (validade na leitura) é **provada em dado conversacional
real**, e a dependência-de-regime que a etapa anterior diagnosticou está agora
confirmada nos dois sentidos — sem afogamento não ajuda; com afogamento, ajuda.

### 2b. `scene_query`: indexar DENTRO da cena (judge-free E reader-free)

Até aqui a cena era só **pós-filtro** de um top-k do BM25. `scene/query.py` +
`eval/scene_query.py` fazem o caminho de verdade do diagrama WARMTH: a query
mapeia para um **slot** `(subject, relation)` e devolve `slot.current`
**direto** — validade resolvida no índice, sem leitor pra desempatar, sem top-k.
Métrica: o fato retornado contém o gold? (mesma base para BM25 top-1, então são
comparáveis). `None` = abstenção (nenhum slot casou) — contada como erro, nunca
um erro silencioso.

MAB FactConsolidation (extração de triplas 14b, cacheada):

| método | 6k conflito (n=74) | 32k conflito (n=66) | 32k stable | abstenção |
|---|---|---|---|---|
| `top1:bm25` | 0.811 | 0.773 | 0.941 | 0.000 |
| **`scene-query`** | **0.865** | **0.833** | **1.000** | 0.000 (32k) |
| `scene+fallback` | 0.865 | 0.833 | 1.000 | 0.000 |

O scene-query **nunca perde** para o top-1 lexical e ganha mais em escala (mais
distratores → o top-1 do BM25 erra mais; o índice de cena é imune ao volume,
vai direto ao slot). No 32k resolve **todas** as queries (0 abstenção) e domina
conflito **e** stable.

**Ressalva honesta (o número que não infla):** bootstrap pareado, o delta
scene−top1 é **consistentemente positivo mas não-significativo** — 6k conflito
+0.054 `CI[-0.068,+0.189]`, 32k conflito +0.061 `CI[-0.061,+0.182]`. Direção
certa nos dois tamanhos e nas duas categorias, mas n≤100 (e perguntas correlacionadas
pelo pool compartilhado) não cravam significância. Para provar de verdade
precisaria de mais linhas de contexto do MAB. O **mecanismo** funciona; a
**força estatística** ainda não está lá.

### 2c. `scene_query` em conversa real — o "gate" é o teto (go/no-go)

O teste que a spec marcou como decisão: indexar DENTRO da cena em dado
conversacional. Pipeline (`scene/session_facts.py`, `Scene.from_multi`,
`resolve_query_heuristic` unificado, `eval_scene_query_conv`): recupera top-5
sessões → extrai fatos do usuário de cada uma (query-agnóstico, 14b, cacheado) →
monta cena multi-slot → mapeia a pergunta a um slot por overlap de relação →
devolve `slot.current`. **Reader-free E judge-free.**

Descoberta que simplifica: as perguntas "how many" **não são agregação** — são
updates de um valor numérico ("I've tried **three**… [depois] **four**"), então
o mesmo `slot.current` resolve contagem e valor.

LongMemEval-S, 78 KU (reader-free):

| resultado | n | frac |
|---|---|---|
| **FULL OK** — obj extraído bate o gold, sem leitor | 23 | **0.295** |
| sessão certa, valor errado (gate de extração) | 19 | 0.244 |
| slot errado (gate de resolução) | 27 | 0.346 |
| abstenção (terceiros sem slot) | 9 | 0.115 |

`scene-query session=0.538 obj=0.295` vs `bm25 top-1 session=0.513`.

**O go/no-go, honesto:**

- **~30% resolve puramente pela estrutura** — extrai, mapeia, devolve o valor
  atual, zero leitor, zero contexto. Isso é real e não-trivial.
- **Mas não bate o baseline com leitor** (`topk_rec`=0.577, §2a). O gargalo agora
  é o **gate de extração+resolução**, exatamente o risco da spec §9: slot errado
  (0.35) + valor errado (0.24) = ~59%. Muitos "valor errado" são o **update
  perdido** (devolveu "three" bikes em vez de "four"; "6 months" em vez de "9"):
  a extração não capturou o fato mais novo, então `slot.current` ficou no velho.
- Como *seletor de sessão*, a cena empata com o BM25 top-1 (0.538 vs 0.513) e
  fica muito abaixo do recall@5=1.000 — focar em 1 sessão perderia recall.

**Conclusão que delimita a tese:** o valor da camada de cena depende do regime da
*extração*, não só do afogamento. Em fatos limpos/templados (MAB) o índice
estrutural **vence** o lexical no conflito. Em conversa fiada, a extração de
triplas perde fidelidade demais e o índice estrutural **não** alcança um leitor
sobre as sessões recuperadas. O ganho robusto nos dois regimes é a **validade na
leitura** (`topk_rec`, mantendo as sessões e sinalizando recência: +0.115), não a
cena como respondedor autônomo. Melhorar o gate (extração/resolução) é o que
moveria o número reader-free de 0.30 pra cima — é o próximo alvo concreto.

### 2d. Atacando o gate — a extração deixa de ser o teto; a resolução vira

Decompondo a perda do §2c (reader-free, `obj_acc` inicial 0.295), com matcher
justo pro objeto (`obj_match`: bidirecional + stem de plural + número-palavra↔
dígito, guardado contra gold-frase):

| gargalo | v1 | após ataque |
|---|---|---|
| **teto de extração** (algum obj extraído == gold) | 0.45 | **0.705** |
| **realizado** (`slot.current.obj` == gold) | 0.295 | **0.410** |
| perda de resolução (valor extraído mas slot errado) | — | 0.27 |
| abstenção | 0.115 | 0.038 |

**Ataque 1 — extração recall-focada (`session_facts` v2).** A resposta de uma KU
costuma ser um aside enterrado ("by the way, I've tried four…") e o update precisa
das DUAS menções. O prompt v2 extrai exaustivamente asides/quantidades/nomes com
orçamento maior. Teto de extração **0.45 → 0.705**; realizado **0.295 → 0.397**.
Custo: ~35 slots/cena (mais ruído).

**Ataque 2 — matcher justo.** ~5 pts do "teto 0.40" eram artefato ("10-12" vs
"10-12 hours", "fridays" vs "Friday", "four" vs "4"). Corrigido, sem inflar
gold-frase. Realizado **0.397 → 0.410**.

**O gargalo inverteu — e abriu espaço.** Extração deixou de dominar; agora a perda
é **resolução** (0.27): o valor foi extraído mas a query mapeou pro slot errado.
Crucialmente, **o teto (0.705) passou o leitor (`topk_rec`=0.577)** — a cena TEM a
resposta em 70% dos casos; se a resolução fosse perfeita, o scene-query reader-free
**bateria o leitor**.

**Por que a resolução ainda perde (honesto).** Inspeção dos 21 casos: (a)
**slots-split de update** — bereavement `three`|`five`, converse `four`|`six` caem
em slots com relações fraseadas diferente pelo v2, não agrupam, e a heurística pega
o valor velho; (b) **query→slot ambíguo** — "obsessed with"→`obsession` (não
`favorite sauce`), "how long have I had my cat"→`duration with cat` (não `cat
owned`=Luna); (c) **teto parcialmente espúrio** — "yes"/"no" e substrings numéricos
casam por acaso. Um **seletor LLM de slot** (lê query + menu de relações) deu
exatamente o mesmo 0.410 — não ajudou. O que falta é agrupamento/entity-resolution
robusto (o problema difícil), e afiná-lo nas 78 arriscaria overfit.

**Placar do gate:** `obj_acc` reader-free **0.295 → 0.410** (+39% rel.), teto de
extração acima do leitor. A camada de cena passou de "não alcança o leitor" para
"tem a resposta, mas erra o slot" — o próximo alvo é agrupamento de slots, não
extração.

### 2e. Agrupamento de slots — merge no tempo de query

O gargalo do §2d era resolução: o valor certo existia num slot-irmão que o
extrator v2 fraseou diferente ("...times worn"→four vs "new black converse
worn"→six), e a heurística pegava o slot com o valor VELHO. `resolve_query_merged`
ataca isso **no tempo de query, com escopo** — não um merge global (que destruiria
a estrutura de conflito): pega o slot vencedor da heurística, junta os valores dos
**irmãos** (mesmo sujeito canônico, Jaccard de tokens de relação ≥ `merge_sim`) e
devolve o **valor mais novo do pool**. Irmãos são variantes da MESMA relação, então
"bikes owned" não absorve "road bike miles".

Realizado `obj_acc` **0.410 → 0.449** (`session` 0.551, abstenção 0.038). Não é
knife-edge: `merge_sim` ∈ [0.4, 0.6] dá o mesmo 0.449 (0.3 mais agressivo dá 0.462,
0.7 cai a 0.423). Ganho limpo: +4 acertos, −1. Segmentado, **contagem obj=0.526**
(perto do leitor) vs **valor obj=0.375** — updates numéricos são mais limpos de
extrair e casar.

**A única perda do merge é honesta e conceitual:** *"What was my **previous**
personal best time?"* — o merge devolveu o valor mais novo (26:30), mas a pergunta
quer o **superado** (27:45). Resolução-por-recência assume que a query quer o
atual; perguntas sobre estado anterior precisam do histórico do slot (`superseded`),
não do `current` — é o eixo forgetting-aware (FAMA) que a cena guarda mas o
`scene_query` ainda não explora.

### 2f. Seleção query→slot com outro modelo local (gemma4:12b)

O resíduo do §2e era resolução: o valor certo existia num slot que a heurística
lexical não escolhia ("obsessed with" tem mais overlap com `favorite sauce` do que
com o slot certo `obsession`). Ataque: trocar o seletor query→slot lexical por um
**generalista** (`gemma4:12b`) que lê a pergunta + o menu de relações e escolhe o
slot; o merge do §2e resolve a recência em volta. **Só a seleção muda** — a extração
segue em cache (qwen), então são 78 chamadas baratas.

Armadilha resolvida no caminho: `gemma4` é modelo de **raciocínio** e retornava
resposta VAZIA via `/api/generate` (gastava todo o `num_predict` "pensando"). Fix:
`OllamaClient` agora manda `think:false` (auto para modelos `gemma*`) — aí responde
o número em 2 tokens. Sem isso, o seletor caía 100% no fallback (dava exatamente o
número da heurística, mascarando o efeito real).

Realizado **0.449 → 0.474** (abstenção 0.000 — o gemma sempre resolve). Ganhos
limpos onde o generalista lê semântica melhor que overlap: `page number→220` (não
"pages per day"), `duration with cat→9 months` (não "luna"=nome do gato),
`bird species→32`. Segmentado, **contagem obj=0.553** (era 0.526). Shortlist do menu
não ajudou (top-10 corta candidatos bons; menu completo é melhor).

### 2g. Gemma para tudo — extração + seleção, e uma interação que importa

Trocar também a **extração** (não só a seleção) para `gemma4:12b`. Com `think:false`
a extração sai limpa. Isolando o efeito (extração vs seleção), reader-free:

| extração ↓ · seleção → | teto | heurística | gemma |
|---|---|---|---|
| qwen2.5-coder | 0.705 | 0.449 | 0.474 |
| **gemma4:12b** | **0.731** | **0.308** | **0.513** |

**A interação é o achado, não o número isolado.** Gemma extrai um teto mais alto
(0.731) — mas produz mais slots (44 vs 35) com relações mais verbosas, então a
**heurística lexical desaba para 0.308** (pior que qwen!). O **seletor gemma resgata
isso** e explora o teto maior → **0.513**. Extração e resolução são **acopladas**:
gemma-extração só compensa com gemma-seleção; com resolvedor lexical, regride. Não é
"gemma extrai melhor" — é "gemma-extração + gemma-seleção **juntos** são melhores".

**Placar do gate (reader-free, estrutural):**

| passo | `obj_acc` |
|---|---|
| v1 baseline (§2c) | 0.295 |
| v2 extração recall + matcher justo (§2d) | 0.397 |
| + número-palavra↔dígito | 0.410 |
| + agrupamento de slots (§2e) | 0.449 |
| + seleção gemma4:12b (§2f) | 0.474 |
| **+ extração gemma4:12b (§2g · gemma para tudo)** | **0.513** |

**0.295 → 0.513, +74% relativo.** Teto 0.731, leitor `topk_rec` 0.577. A cena chega a
**~89% do nível** do leitor **sem leitor nenhum**; em contagem (0.632) **quase o
iguala**. O resíduo até o teto (0.513→0.731) é resolução ainda mais fina, slots de
terceiros, e o eixo forgetting-aware — não mais extração.

### 2h. Consertando o query→slot — o que funcionou, o que não (resultado honesto)

O gargalo pós-§2g é resolução query→slot (0.218 = 17/78: valor na cena, slot errado).
Diagnóstico dos 17: quase todos **update dividido** — o extrator rotula o mesmo
atributo de jeitos sem overlap (`personal_best_time`→25:50 vs `charity 5k run
result`→27:12, similaridade 0.00), e a seleção pega o slot velho.

Tentativas, medidas honestamente:

| ataque | obj_acc | veredito |
|---|---|---|
| **bug de tokenização** (`\w+` tratava `personal_best_time` como 1 token) | — | **corrigido** (correção real, neutra na métrica, sem regressão MAB) |
| merge mais frouxo (Jaccard 0.3) | 0.487 | pior (over-merge) |
| pool ancorado na query | 0.449 | pior |
| ensemble "mais novo dos dois" | 0.526 | +1 (ruído) |
| ensemble confidence-gated (heurística quando confiante) | 0.526 | +1 (ruído) |
| **normalização de relação** (clustering LLM no build) | **0.500** | **net −1** |

**Conclusão:** o resíduo query→slot **não é movível** por reparo do lado do
resolvedor NEM por normalização post-hoc, a n=78. A normalização (§2h) é
conservadora demais (não funde os splits reais — 5K ficou 38→38) ou over-merge
(polui slots: 3 perdas vs 2 ganhos). A causa é **inconsistência de extração** — os
rótulos de relação variam demais pra qualquer reparo confiável depois. O único
lever real é **extração guiada por esquema** (vocabulário fixo de relação no momento
da extração), uma mudança maior. `scene/normalize.py` fica como experimento negativo
documentado, fora do pipeline.

### 2i. Scene-reader — a cena como COMPRESSÃO que melhora o leitor

O §2h fechou a resolução *estrutural* (escolher um slot, devolver `slot.current`)
em 0.513, travada em query multi-faceta e no teto inextraível (0.167 de gold que é
frase/sim-não). Ângulo novo (`scene/answer.py`): em vez de escolher um slot, deixar
um **leitor pequeno ler a cena inteira comprimida** — cada slot com seus valores em
ordem cronológica, ~550 palavras — e responder, com "o mais recente vence, exceto se
a pergunta for sobre estado anterior".

Medido, mesmo modelo (gemma4:12b), mesma evidência (top-5), só muda a representação:

| leitor lê… | entrada | acurácia |
|---|---|---|
| cena estrutural (sem leitor) | — | 0.513 |
| **sessões cruas** (gemma, mesmo modelo) | ~9000 pal. | 0.513 |
| sessões cruas (qwen-14b, prompt limpo) | ~9000 pal. | 0.615 |
| **cena comprimida** (gemma) | **~556 pal.** | **0.615** |

**A cena é uma compressão que nivela um leitor barato a um forte.** Ler a cena
deconflitada/agrupada/ordenada faz o gemma pular de 0.513 (lendo o texto cru) para
**0.615** — mesmo modelo, +0.102, e **16× menos entrada**. Isso **iguala** um leitor
cru mais forte (qwen-14b, 0.615) usando uma fração do input: a cena tira o ruído que
confunde o leitor no texto bruto. Como gera texto livre, **quebra o teto inextraível**
(count 0.658, value 0.575); e mostrar o histórico completo (não só `current`) resolve
de graça as perguntas sobre estado *anterior* (forgetting-aware).

Ressalva honesta: a cena **não bate** um leitor forte no cru — ela o **iguala** a
16× menos entrada. E o fallback para recuperar os casos que a cena erra **não vale**:
o union oráculo (scene-reader OU qwen-14b-cru) sobe a 0.731 (+0.115, os leitores são
complementares), mas capturar isso exige um seletor que só sabe quem acertou **lendo
o cru** — não há oráculo barato. Um ensemble juiz realizável pega só +0.026 (0.641)
a 2-3× o custo; deixado pra trás.

Isto é a melhor resposta ao "consertar query→slot": a resolução vencedora não é
escolher um slot — é um leitor barato sobre a cena comprimida. Fica um caminho
**sem leitor** (0.513) para custo-zero e um **scene-reader** (0.615) para acurácia.
`python3 -m scene_memory.cli scene-read --dataset lme_ku_s`.

### 2j. Extração guiada por esquema (v3) — o mecanismo funciona, o número empata

O §2h concluiu que o resíduo query→slot só cairia com **extração guiada por
esquema**. Testado: `session_facts.py` v3 processa as sessões em ordem
cronológica e injeta no prompt o menu de `(sujeito, relação)` já extraídos, com
instrução de **reusar o rótulo exato** quando o fato atualiza um atributo
conhecido (append → upsert, o ADD-vs-UPDATE de Mem0/Zep). `--version v3` no
`scene-query-conv` e `scene-read`; extração cacheada à parte.

Estruturalmente o mecanismo faz o que promete (gemma-tudo, lme_ku_s, n=78):

| | v2 | v3 |
|---|---|---|
| slots/cena | 44.2 | **28.7** (−35%) |
| teto de extração | 0.731 | **0.756** |
| `obj_acc` | 0.513 | **0.513–0.538** (duas rodadas) |

E conserta exatamente os casos-diagnóstico do §2h — o exemplar
`personal_best_time` (devolve 25:50, não 27:12), Starbucks 120, Ticket to Ride
132 — **13 consertos no total. Mas quebra 11**: com menos slots e mais
consolidados, cada erro de seleção custa mais ("gym time"→dias em vez de hora;
"MCU films"→12 de outro slot), e o anchoring do menu perdeu 1 caso no teto (o
update "five sessions" do bereavement não foi extraído). Saldo: **+0 a +2
acertos ≈ ruído a n=78** — e as duas rodadas idênticas diferindo 0.513 vs 0.538
mostram que o próprio seletor via Ollama tem ruído run-to-run dessa ordem
(temperature 0 não garante determinismo).

**Leitura honesta:** a causa raiz do §2h (rótulos inconsistentes) é real e o v3
a corrige — mas o erro não some, **muda de lugar**: de "slot dividido" para
"seleção em cena consolidada". O ganho líquido é indistinguível de zero neste n.
O v3 fica como opção (cena 35% menor com teto igual/maior pode pagar no
scene-reader, que lê a cena inteira — não medido), e qualquer avanço real aqui
precisa de mais dados, não de mais engenharia no resolvedor.

### 2k. Subconjunto de valor (worktree) — sim/não derivado paga; abstenção é inerte

Ataques ao pior segmento (`value` obj=0.400–0.475), medidos com v4+prev-aware:

| condição (reader-free) | obj_acc geral | value (n=40) |
|---|---|---|
| v4 + prev-aware | 0.577 (= leitor) | 0.475 |
| **+ derivação sim/não (`--yesno`)** | **0.641** | **0.600** |

- **`--yesno`** (EXPLORATÓRIO): pergunta sim/não-shaped + slot resolvido →
  deriva polaridade do objeto (negação → "no", senão "yes"). +5 acertos — os 5
  sim/não do conjunto. **Ressalva grave:** 4/5 golds são "Yes"; presença→yes
  explora o viés do benchmark. Só vale como mecanismo se validar em conjunto
  com "No" reais.
- **`obj_acc_abs`** (abstenção-correta quando o gold é "not enough info"):
  **inerte** — o pipeline com seletor gemma + fallback merged tem abstain=0.000,
  então nunca abstém nos 3 casos em que abster é o certo. Capturá-los exigiria
  abstenção calibrada (ex.: aceitar o -1 do seletor sem fallback) — trade-off
  novo, não medido.
- 0.641 passa o leitor (0.577) e o scene-reader (0.615) — mas v4, prev-aware E
  yesno foram todos derivados de falhas nomeadas destas MESMAS 78: número de
  hipótese até validar em perguntas nunca inspecionadas.

### 2l. Frentes 1–3 — abstenção calibrada, funil, escala; e a variância de extração como gargalo de medição

Três frentes atacadas em paralelo (gemma + qwen simultâneos na GPU), com um
meta-achado dominando tudo: **re-extrair as mesmas sessões (código idêntico)
moveu obj_acc em ±3 acertos** (0.577→0.538) — a variância da extração é maior
que o efeito da maioria dos mecanismos medidos. Respostas e resultados:

| mecanismo | resultado (cache novo, base comparável) | veredito |
|---|---|---|
| **extração 2-passadas** (`--extract-passes 2`, união c/ seeds distintos) | obj 0.538→**0.577** · obj_abs **0.603** · contagem **0.711** | **paga; novo default recomendado** |
| **abstenção calibrada** (`--strict-select`) | obj igual (0.538=0.538) · obj_abs +2 (0.564) | domina: custo zero |
| slot-reader (micro-leitor por slot) | 0.526 vs 0.538 estrutural | **aposentado**: geração só paga com a cena inteira |
| escada roteada (`route`) | 0.603 — bate estrutural (+5) c/ metade das leituras | ponto de **custo**, não de acurácia (scene-reader completo: 0.641) |
| funil scene-narrow (`--union-top1`) | recall 0.782 c/ **2.01 sessões** (top-5: 0.808) | ~97% do teto com 40% da entrada |
| seed fixo no OllamaClient (42) | — | reduz mas NÃO elimina a variância (GPU/batching) |

**MAB em escala (Frente 3)** — série sh_6k/32k/64k, bootstrap pareado
(`eval/mab_bootstrap.py`), conflito:

| escala | top1 → scene | Δ | CI 90% |
|---|---|---|---|
| 6k | 0.811 → 0.811 | +0.000 | [−0.122, +0.122] |
| 32k | 0.773 → 0.818 | +0.045 | [−0.061, +0.152] |
| 64k | 0.657 → **0.776** | **+0.119** | **[+0.000, +0.239]** |
| pooled (n=207) | 0.749 → 0.802 | +0.053 | [−0.014, +0.121] |

A dependência-de-regime vira série monotônica: sem afogamento (6k) não há o que
consertar; no 64k o baseline desaba e a cena segura (+0.119, borderline exato).
**Significância formal ainda pendente** — o pooled dilui com o 6k (sem efeito
por construção); cravar exige sh_262k ou múltiplas sementes por escala.
Ressalvas honestas: (a) proveniência mista das triplas (64k pré-seed, 6k/32k
pós-seed); (b) o 6k regenerado PERDEU o ganho que tinha (0.865→0.811 conflito)
— a mesma variância de extração, agora medida no MAB; (c) scene-reader também
oscilou entre caches (0.615→0.641). Toda comparação fina daqui em diante deve
ser feita dentro do MESMO cache de extração, e idealmente com `x2`.

## §3 — Avaliação HELD-OUT pré-registrada: **a tese central não passou**

Protocolo congelado em `docs/prereg-heldout.md` (commit `f534352`) ANTES de
qualquer run, com hipóteses, margens, α e o compromisso explícito de reportar
falha com o mesmo destaque de um sucesso. Dados: as **422 perguntas não-KU**
do LongMemEval-S (nunca inspecionadas; todo o desenvolvimento §2c-§2l usou as
78 de knowledge-update) + MAB `sh_262k`. Bootstrap pareado 10k, CI90, Holm.

**Placar: 1 de 4 hipóteses passou.**

| hipótese | critério pré-registrado | resultado | veredito |
|---|---|---|---|
| **H1** compressão | scene-reader ≥ topk − 0.03 (limite inf. CI90) | 0.284 vs 0.308, Δ=−0.024 CI90[−0.059,+0.012] | **FALHA** |
| **H2** escala | Δ(262k) > 0 com CI90 acima de zero **e** ≥ +0.119 | Δ=+0.064 CI90[−0.051,+0.179] | **FALHA** |
| **H3** abstenção | > 1/3 das 24 `_abs` | 12/24 = 0.500 | **PASSA** |
| **H4** contagem | estrutural ≥ scene-reader − 0.03 | 0.086 vs 0.231, Δ=−0.145 CI90[−0.194,−0.097] | **FALHA** |

**H1 — a leitura precisa.** O ponto estimado (−0.024) está DENTRO da margem de
−0.03; o que reprova é a largura do intervalo (−0.059). Ou seja: não medimos
inferioridade, medimos **falta de poder** — n=422 com acurácias na casa de 0.30
não separa 3 pontos. A previsão de poder do próprio pré-registro (~4-5 pontos
detectáveis) era otimista. Reportar isso como "empate" seria trapaça: o critério
que eu mesmo congelei diz FALHA.

**H4 — derrota limpa, sem álibi.** Em KU o caminho estrutural VENCIA o leitor em
contagem; no held-out perde por 14,5 pontos (0.086 vs 0.231). O `obj_match`
exige o valor verbatim, e fora de KU os golds de contagem quase nunca são um
número isolado. A vitória do estrutural era um artefato da categoria em que
afinamos.

**H3 — passa, com ressalva que enfraquece a interpretação.** A taxa nas `_abs`
(0.500) supera o critério, mas a **premissa do critério quebrou**: assumimos
taxa base de 0.026-0.128 (observada em KU) e no held-out ela é **0.314**. O
sinal real é 0.500 vs 0.314 — discriminação modesta, não a calibração forte que
o número absoluto sugere.

### Quebra por categoria — e a previsão registrada que se confirmou

| categoria | n | scene-reader | leitor cru topk | Δ | estrutural |
|---|---|---|---|---|---|
| single-session-user | 70 | **0.714** | 0.629 | +0.086 | 0.500 |
| multi-session | 133 | **0.293** | 0.248 | +0.045 | 0.068 |
| single-session-preference | 30 | **0.067** | 0.033 | +0.033 | 0.033 |
| temporal-reasoning | 133 | **0.135** | 0.128 | +0.008 | 0.053 |
| single-session-assistant | 56 | 0.196 | **0.625** | **−0.429** | 0.161 |

O pré-registro previu por escrito: *"esperamos a cena mais forte em
multi-session e temporal-reasoning, e mais fraca em single-session-assistant —
o prompt de extração mira fatos do USUÁRIO por design; registrar essa fraqueza
é parte do teste."* **A previsão se confirmou nas duas pontas.** A cena vence
ou empata em 4 das 5 categorias; a única derrota é a categoria que a
arquitetura, por design declarado, não indexa — e ela sozinha derruba o
agregado.

**Suplementar EXPLORATÓRIO** (previsto por escrito, mas NÃO uma hipótese
testada — não sustenta claim forte): excluindo single-session-assistant,
scene-reader **0.298 vs 0.260** do leitor cru, Δ=**+0.038** CI90[+0.005,+0.071]
— passaria a não-inferioridade e ainda a superioridade. É a hipótese a
pré-registrar no próximo ciclo, não um resultado deste.

### Fronteira custo-acurácia (a métrica-resultado do pré-registro)

| condição | palavras lidas/pergunta | acurácia |
|---|---|---|
| estrutural (zero leitor) | 0 | 0.145 |
| **scene-reader** | **597** | **0.284** |
| leitor cru topk | ~9.000 | 0.308 |
| leitor cru topk_rec | ~9.000 | 0.315 |

A **15× menos entrada**, o scene-reader entrega 92% da acurácia do leitor cru.
Isso é um trade-off de custo defensável — mas é a alegação fraca, não a
publicável, e o pré-registro proíbe promovê-la a partir de um teste reprovado.

### Incidentes e honestidade de processo

- **Merge no meio do run.** Um merge das branches `palheiros`/`multihop` entrou
  entre os passos do job. O passo 1/3 (processo vivo) e o 3/3 (caminho e2e, não
  tocado) ficaram válidos; o 2/3 (scene-read) rodou código contaminado. Foi
  **re-executado num checkout congelado** (`1d39835`) e deu **exatamente o mesmo
  0.284** — o número prereg está confirmado.
- **Validação da instrumentação:** os baselines reproduziram ao terceiro decimal
  (0.308 e 0.315, ambos OK), provando fidelidade do caminho e2e.
- **Não-determinismo do seletor descoberto:** o conv re-executado com extração
  cacheada e mesma seed deu obj=0.145 (run limpo: 0.137) e abstain 0.325
  (vs 0.282). A seleção de slot via Ollama **não é reprodutível entre runs** —
  banda de ±1 ponto, análoga à variância de re-extração do §2l. Vale para o
  prereg o run limpo; as linhas por pergunta (H3/H4) vêm da realização 0.145 e
  estão rotuladas assim.

### O que este resultado significa

A camada de cena **não** demonstrou, em dados held-out, que iguala um leitor
crú lendo 15× mais texto. Demonstrou que (i) o custo cai 15× por ~8% de
acurácia relativa, (ii) ela vence na maioria das categorias e perde
catastroficamente na única que não indexa por design, e (iii) o mecanismo de
validade temporal (`Slot.current`) segue sem erro medido (§palheiros). O
caminho honesto adiante não é reescrever a hipótese até ela passar: é atacar
single-session-assistant (extrair fatos do ASSISTENTE), recuperar poder
estatístico (n maior ou acurácias maiores), e pré-registrar de novo.

### §3b — Re-teste EXPLORATÓRIO contra o código atual (pós-merge)

O pré-registro já foi gasto, então nada aqui é confirmatório: um "passaria"
mede que a engenharia funcionou, não significância. Re-rodamos as três
hipóteses reprovadas com o master (palheiros: canonicalização, especificidade
antes da recência, stemming; multihop: struct_norm, índice `by_subject`, menu
restrito).

**H2 — passaria com folga, e agora em todas as escalas.** Com o merge de
irmãos ligado (S1), o Δ de conflito vira significativo nas quatro escalas:

| escala | top1 | cena | Δ | CI90 |
|---|---|---|---|---|
| 6k | 0.811 | 0.973 | +0.162 | [+0.081, +0.243] |
| 32k | 0.773 | 0.924 | +0.152 | [+0.061, +0.242] |
| 64k | 0.657 | 0.925 | +0.269 | [+0.179, +0.373] |
| **262k** | 0.718 | **0.923** | **+0.205** | **[+0.115, +0.295]** |
| pooled | 0.740 | 0.937 | +0.196 | [+0.151, +0.242] |

Os dois critérios de H2 passariam (CI acima de zero **e** Δ ≥ +0.119). Nota
importante: o master **sem** o merge não bastaria (Δ=+0.115, um triz abaixo do
limiar) — o ganho decisivo é do S1.

**H1, H3, H4 — nada se move no LongMemEval.**

| hipótese | congelado | master | veredito |
|---|---|---|---|
| H1 scene-reader vs topk | 0.284, Δ=−0.024 CI90[−0.059,+0.012] | **0.284, idêntico** | FALHA nos dois |
| H3 abstenção `_abs` | 12/24 | 12/24 | PASSA nos dois |
| H4 estrutural (count) | 0.086, Δ=−0.145 | 0.081, Δ=−0.151 | FALHA nos dois |

O scene-reader mudou de resultado em **4 de 422 perguntas** e o estrutural em
2 — ruído, não efeito.

**A causa mecânica, medida.** `denominalize` é chamado em `Scene.from_triples`
(caminho MAB) e nunca em `from_multi` (caminho conversacional). Diagnóstico
sem LLM sobre as 21.285 triplas cacheadas das 422 held-out: **apenas 0.2% têm
relação vazia** (contra 6-11% no MAB) e **nenhuma** casa com os moldes de
denominalização — zero slots fundidos, zero valores resolvidos alterados.

Conclusão que vale registrar: **o modo de falha do §palheiros era específico do
benchmark, e a correção também.** O extrator conversacional (prompt v4) não
engole predicados no sujeito; o gargalo do LongMemEval é outro — o já
decomposto no §2g (resolução query→slot, extração perdida, golds inextraíveis)
mais a categoria `single-session-assistant`, que ninguém indexa por design.
Transferir o ganho do MAB para o LME **não é questão de portar a mesma
correção**.

### §3c — Onde está o teto: decomposição em três camadas (diagnóstico, CPU)

Para responder "conseguimos melhorar?" sem palpite, decompusemos o erro das 422
em recuperação → representação → leitura, por categoria (cache, zero LLM):

| categoria | n | recuperação | cena carrega | cena lê | topk |
|---|---|---|---|---|---|
| multi-session | 133 | 0.511 | 0.496 | 0.293 | 0.248 |
| single-session-assistant | 56 | **0.821** | **0.214** | 0.196 | 0.625 |
| single-session-preference | 30 | 0.333 | 0.167 | 0.067 | 0.033 |
| single-session-user | 70 | 0.814 | 0.771 | 0.700 | 0.629 |
| temporal-reasoning | 133 | 0.331 | 0.271 | 0.143 | 0.128 |
| **TOTAL** | 422 | **0.533** | 0.410 | 0.284 | 0.308 |

Dois fatos estruturais: **o teto do recuperador é 0.533** — em quase metade das
perguntas o gold nem chega no top-5, limite duro para cena E leitor cru; e
`single-session-assistant` é uma falha de REPRESENTAÇÃO explícita (a
recuperação entrega 0.821, a cena carrega 0.214).

**As 75 perguntas em que a cena carrega o gold e o leitor errou**, investigadas
uma a uma (respostas cruas em `results/diagnostico_leitor_subset.json`):

- **Truncamento: descartado.** Zero respostas truncadas; quadruplicar o
  orçamento do leitor (64→256 tokens) recupera 1 de 75.
- **Métrica: absolvida.** Só 1 de 75 é a matcher recusando resposta correta
  ("18th birthday" vs gold "18"). O `substring_match_relaxed` não está mentindo.
- **55 de 75 (73%) são erro real de leitura** — e com padrão mecânico único:
  perguntas de CONTAGEM em multi-session onde o leitor **subconta
  sistematicamente** (gold 3 → responde 1; gold 5 → responde 4; gold 3 → 2).
  Contar exige varrer e AGREGAR slots distintos; a cena é desenhada para
  resolver validade de UM slot. É a mesma fraqueza que H4 mediu, agora com o
  mecanismo nomeado.
- **19 de 75 (25%) o leitor diz "not stated"** — e aqui uma **auto-crítica**:
  45 dos 75 golds têm ≤4 caracteres ("3", "18", "Sarah"), então "o gold aparece
  na cena de 597 palavras" tem falso-positivo alto. **O 0.410 da tabela acima
  está superestimado** e o "75 perdidas na leitura" é inflado. Registrado como
  limite do próprio diagnóstico.

**Alavancas ordenadas por ganho máximo no agregado** (teto, não promessa):

1. **Agregação/contagem em multi-session** — 33 perguntas, até **+0.078**. É
   trabalho de RENDERIZAÇÃO (dar ao leitor os itens agrupados e contados), não
   de arquitetura. A mais barata de testar.
2. **Extração de fatos do ASSISTENTE** — 34 perguntas, até **+0.081**. Muda o
   prompt de extração, que hoje mira o usuário por design declarado.
3. Leitura em temporal-reasoning — 25 perguntas, até +0.059, mas a recuperação
   ali já limita em 0.331: mexer no leitor sem mexer no recuperador tem teto baixo.

Somadas, (1)+(2) levariam 0.284 → ~0.44, acima do leitor cru (0.308) por
margem que sobreviveria a H1. Nada disso está testado — é a agenda, e ela
precisa de pré-registro novo em dados novos para virar claim.

**Alavanca (1) TESTADA E REPROVADA** (branch `agregacao`, commit `0023e12`).
Implementação: bloco "Item counts" no fim da cena listando slots que acumulam
itens distintos (slots de valor numérico excluídos — são atualizações, donas da
recência) + prompt estendido. A/B pareado no mesmo cache v4x2:

| conjunto | sem tallies | com tallies | Δ |
|---|---|---|---|
| dev KU (78) | 0.628 (count 0.711) | 0.564 (count 0.632) | **−0.064 REGRIDE** |
| held-out (422) | 0.282 | 0.289 | +0.007 (12↑ 9↓ = ruído) |

multi-session, o alvo, moveu só +0.015 — longe do teto de +0.078. Diagnóstico
do fracasso: a subcontagem NÃO vem majoritariamente de itens empilhados num
mesmo slot (o que o bloco lista); os itens se espalham por slots com relações
diferentes, e agregá-los exigiria agrupamento semântico entre slots — motivo
plausível de o §2l já ter visto o slot-reader empatar. No KU, o bloco só
adiciona distração (+195 palavras) a um leitor que já resolvia. A flag fica
(default off, render byte-idêntico sem ela); a alavanca de leitura barata está
descartada — sobra a (2), extração de fatos do assistente, que é write-side.

**Alavanca (2) TESTADA E APROVADA** (branch `assistant-facts`) — em três
iterações que valem registrar, porque cada falha nomeou o mecanismo seguinte:

| config | alvo ss-assistant (56) | dev KU (78) |
|---|---|---|
| v4 (baseline) | 0.196 | 0.641 |
| v5 prompt único (dois falantes) | 0.500 | 0.590 ✗ |
| v5 + portão de leitura | 0.482 | 0.564 ✗ |
| **v4 + a1 composto, gated** | **0.518** | **0.641 por construção** ✓ |

1. **v5 prompt único**: +0.304 no alvo, mas regrediu o KU — e o portão de
   leitura provou que a regressão era WRITE-side: a cena KU gated tem 441
   palavras vs 592 do v4 — pedir dois falantes fez o extrator perder ~25% dos
   fatos do USUÁRIO. Diluição era só metade do diagnóstico.
2. **Correção arquitetural: um extrator por falante, composição na leitura.**
   Fatos do usuário ficam no cache v4 intacto; o extrator `a1` (só assistente)
   é buscado apenas quando a pergunta se dirige a ele (`you/your/assistant`).
   O portão é cirúrgico nos dados: ativa em 53/56 do alvo, 15/30 de
   preference, e 0/336 das demais — regressão zero por construção.
3. **Agregado exploratório das 422** (composição: 68 perguntas re-medidas +
   354 cenas byte-idênticas ao run anterior):

| | scene-reader | topk cru | Δ | CI90 |
|---|---|---|---|---|
| antes (v4) | 0.284 | 0.308 | −0.024 | [−0.059, +0.012] |
| **com a alavanca** | **0.329** | 0.308 | **+0.021** | **[−0.014, +0.057]** |

O sinal de H1 VIROU: a cena agora vence ou empata o leitor cru em TODAS as
categorias exceto ss-assistant (0.518 vs 0.625 — gap fechado de −0.429 para
−0.107). A não-inferioridade passaria; superioridade ainda não (limite
inferior −0.014). Números exploratórios — o held-out está gasto; é ESTA
configuração (v4+a1 gated) que o próximo pré-registro deve testar.

## Próximos passos (da spec)

- **Ciclo pós-held-out (§3):** (a) extração de fatos do ASSISTENTE — a única
  categoria perdida, −0.429, e a que derruba o agregado; (b) poder estatístico:
  a margem de 0.03 exige n muito maior nesta faixa de acurácia; (c)
  pré-registrar a hipótese exploratória (cena > leitor cru fora de
  single-session-assistant); (d) H2 correto exige benchmark de **cadeias de
  atualização** (PI-LLM 2506.08184 / DKI 2603.12271), não palheiro — ver
  `docs/duplo-diamante-palheiros.md`.
- **Resíduo do §2g (decomposto, reader-free):** o maior gargalo recuperável é
  **resolução query→slot** (0.218 = 17/78: valor na cena, slot errado) — consertá-la
  leva 0.513→0.731. Depois, **extração perdida** (0.103 = 8/78: valor no texto-gold,
  não virou tripla) sobe o teto p/ 0.833. NÃO recuperável por obj-match: **0.167**
  (13/78) são gold inextraível (frase/derivado/sim-não) — teto da métrica, só cairia
  mudando a representação da resposta (gerar do slot = mini-leitor). Nota: slots de
  terceiros são só 2 casos (o gemma já extrai quase tudo como "user") — não é alavanca.
- **Forgetting-aware:** explorar `superseded` para perguntas sobre estado anterior.
- **Poder estatístico no MAB:** mais linhas de contexto para cravar o ganho
  já medido do `scene_query` (hoje CI toca 0, §2b).
- **Estágio 0.5:** provedor de LLM real → full-context e acurácia E2E; embedder real.
- Depois: invalidação contestada (E3), esquema induzido, campo de ativação.
