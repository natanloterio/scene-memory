# Pré-registro: avaliação held-out da camada de cena

**Data do congelamento:** 2026-07-26 · **Pipeline congelado no commit:** `f534352`
(este documento é commitado ANTES de qualquer run em dado held-out; runs usam o
código deste commit + habilitadores neutros de carga de dados listados abaixo).

## Por que este teste

Todo o desenvolvimento (§2c–§2l) foi afinado nas MESMAS 78 perguntas de
knowledge-update do LongMemEval-S e nas escalas sh_6k/32k/64k do MAB. Três
fraquezas impedem alegações fortes: (1) seleção de mecanismos no conjunto de
teste; (2) n pequeno (efeitos de 2-5 acertos ≈ ruído); (3) variância de
re-extração (±3 acertos) da ordem dos efeitos medidos. Este protocolo remove as
três: dados nunca inspecionados, n=422, comparações pareadas dentro do mesmo
cache, e banda de variância medida por re-extração em subamostra.

## Dados held-out (nunca inspecionados além dos metadados abaixo)

- **lme_heldout_s**: as 422 perguntas do LongMemEval-S que NÃO são
  knowledge-update: multi-session (133), temporal-reasoning (133),
  single-session-user (70), single-session-assistant (56),
  single-session-preference (30). Inclui as 30 perguntas de abstenção (ids
  `_abs`). Metadados inspecionados para o loader: contagens e nomes de campos,
  nada de conteúdo/respostas.
- **mab_fact_sh_262k**: a escala máxima do FactConsolidation (100 perguntas).

## Protocolo congelado

Pipeline: BM25 top-5 → extração v4 ×2 passadas (seeds 42/43) → seleção de slot
gemma4:12b com `--strict-select` → merge de irmãos (Jaccard ≥ 0.5) →
`--prev-aware`. Leitores: gemma4:12b (`think:false`, seed 42). Matchers
congelados: `substring_match_relaxed` (respostas geradas), `obj_match`
(estrutural). Nenhum hiperparâmetro, prompt ou regex pode mudar após este
commit; qualquer desvio invalida o teste e precisa ser reportado como tal.

Comandos exatos (na ordem; a extração é compartilhada via cache):

```bash
python3 -m scene_memory.cli scene-query-conv --dataset lme_heldout_s \
    --resolver-model ollama:gemma4:12b --select-model ollama:gemma4:12b \
    --version v4 --extract-passes 2 --prev-aware --strict-select
python3 -m scene_memory.cli scene-read --dataset lme_heldout_s \
    --resolver-model ollama:gemma4:12b --reader-model ollama:gemma4:12b \
    --version v4 --extract-passes 2
python3 -m scene_memory.cli e2e --dataset lme_heldout_s \
    --model ollama:gemma4:12b --conditions topk topk_rec --k 5
python3 eval/fetch_mab.py sh_262k
python3 -m scene_memory.cli scene-query --dataset mab_fact_sh_262k \
    --resolver-model ollama:qwen2.5-coder:14b
python3 eval/mab_bootstrap.py sh_6k sh_32k sh_64k sh_262k
```

## Hipóteses (fixadas antes dos runs; α=0.10, CI90 por bootstrap pareado 10k, correção de Holm sobre H1–H4)

- **H1 — compressão (a tese central), não-inferioridade:** acurácia do
  scene-reader (cena ~550 palavras) ≥ acurácia do leitor cru mesmo-modelo
  (`topk`, ~9000 palavras) − 0.03, no agregado das 422. Sucesso: limite
  inferior do CI90 de (scene-reader − topk) > −0.03.
- **H2 — escala:** no MAB, Δconflito(scene−top1) no sh_262k > 0 com CI90 acima
  de zero, e Δ(262k) ≥ Δ(64k) observado (+0.119).
- **H3 — abstenção calibrada:** nas `_abs` do held-out, o strict-select abstém
  corretamente em > 1/3 (base de abstenção geral observada em KU: 0.026–0.128;
  >1/3 indica calibração real, não taxa de base).
- **H4 — contagem:** no subconjunto "count" das 422, estrutural ≥ scene-reader
  − 0.03 (não-inferioridade; em KU o estrutural venceu).

**Previsões por categoria (registradas para honestidade, sem critério de
sucesso):** esperamos a cena mais forte em multi-session e temporal-reasoning
(prev-aware), e mais fraca em single-session-assistant — o prompt de extração
mira fatos do USUÁRIO por design; registrar essa fraqueza é parte do teste.

## Variância e poder

- Comparações sempre pareadas por pergunta, dentro do MESMO cache de extração.
- Banda de variância: re-extração de subamostra pré-fixada (as primeiras 150
  perguntas de lme_heldout_s na ordem do dataset) com seeds 1042/1043; a banda
  observada acompanha todo número reportado.
- Com n=422 pareado, o efeito mínimo detectável estimado é ~4–5 pontos — pela
  primeira vez menor que os efeitos alvo.

## Resultado-métrica final

A fronteira custo-acurácia: acurácia × palavras lidas por pergunta para
{estrutural: 0, scene-reader: ~550, topk cru: ~9000}, agregado e por categoria.
A alegação publicável, SE H1 segurar: "iguala o leitor cru a ~16× menos
entrada em dados held-out". Se H1 falhar: reportar a falha com o mesmo destaque
que daríamos ao sucesso — este parágrafo é o compromisso.

## O que este teste NÃO prova

Replay estático ≠ agente interativo (escrita incremental, latência, memória
crescendo por meses). Generalização além de dois benchmarks ingleses
conversacionais também não. Essas fronteiras ficam explícitas em qualquer
relato do resultado.

**Emenda 2026-07-26 (antes de qualquer run):** o loader revelou que das 30
`_abs` do dataset, 24 estão no held-out (6 pertencem ao conjunto KU já usado
no desenvolvimento). H3 aplica-se às 24 held-out; nenhuma outra mudança.
