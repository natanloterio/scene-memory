# Pré-registro — Multi-hop (FactConsolidation mh_*)

Estado: **RASCUNHO — mecanismos congelados neste branch; números do mh_6k são
EXPLORATÓRIOS** (o mh_6k foi o dev set: o alias map, a regra de parada e os
padrões wh foram calibrados nele). A confirmação exige o run held-out abaixo,
sem NENHUMA mudança de mecanismo após o freeze.

## Contexto

Origem: pesquisa duplo diamante de 26/07/2026 (23 agentes; relatório no
artifact da sessão). Conclusão central: o gargalo do multi-hop é write-side
(slot split da extração), não a leitura — a travessia sobre uma cena
bem-formada é quase determinística.

## Mecanismos congelados (commit deste branch)

- `scene/struct_norm.py` — normalização write-side determinística; parse-rate
  reportado; irrecuperáveis em `needs_reextraction` (mh_6k: só f200), nunca
  adivinhados.
- `scene/chain.py` — travessia: âncora por substring maximal (lookarounds),
  consumo de sinal + token do tipo-alvo, alias map pergunta→fato (19 entradas,
  CONGELADO — ver `_QUESTION_ALIASES`), hop escondido só com fan-out 1 +
  wh-type insatisfeito + sinal restante, menu LLM restrito só em empate com
  sinal (zero-LLM quando client=None). Regra de parada testada em
  q22/q58/q62/q82 (tests/test_chain.py).
- `scene/walk.py` — baseline estrutural zero-LLM: enumeração current-only +
  cobertura lexical de canon_relation (SEM tabela de keywords — a ablação da
  pesquisa apontou overfit) + bônus wh 0.5; empate = abstenção.
- Loader `mab_fact_mh_6k` — gold de cadeia por backward chaining sobre linhas
  cruas (nunca triplas LLM); exclusões mecânicas contadas em LAST_STATS.
- Matcher: `obj_match` congelado de `eval/e2e.py`. MERGE_SIM=0.5, MAX_HOPS=4.

## Teto declarado e exclusões

Teto estrutural: **0.96** — q44/q67/q86/q98 têm gold que exige valor
superseded em hop intermediário (interferência de edits do gerador MQuAKE,
contradiz o latest-wins do próprio benchmark). Excluídas por regra mecânica e
reportadas por id. q62 tem label corrompido (pergunta pede 'position', gold é
pessoa) — mantida no denominador, falha esperada registrada.

## Números exploratórios (mh_6k = dev set; triplas 14B reais, cache sh_6k ≡ pool mh_6k)

| condição | acurácia | abstain | erro silencioso |
|---|---|---|---|
| chain_norm (sistema)          | 85/96 = 88.5% | 4  | 7 |
| chain_raw (ablação write-side)| 77/96 = 80.2% | 5  | 14 |
| walk_norm (baseline estrutural)| 66/96 = 68.8% | 28 | 2 |
| bm25_top1 (baseline lexical)  | 1/96 = 1.0%   | 0  | 95 |

Nota: números APÓS o merge do ciclo palheiros (stemming + denominalização no
canon) — os mecanismos compõem: antes do merge era 76.0/64.6/60.4/1.0. O Δ da
ablação encolheu de +11.5 para +8.3 porque o canon novo recupera no slot_key
parte do que struct_norm recupera nas triplas (sobreposição esperada).

Sobre triplas de template (extração perfeita): chain zero-LLM 95/96 (único
erro: q62); walk 69/96 com 25 abstenções.

## Hipóteses (α=0.10, bootstrap pareado 10k, Holm sobre {H-mh1, H-mh1b})

Run confirmatório: **held-out mh_32k** (fetch via `eval/fetch_mab.py mh_32k`;
nunca inspecionado além de metadados), extração qwen2.5-coder:14b cacheada,
mecanismos byte-idênticos a este freeze.

- **H-mh1 — composição multi-hop:** acurácia por-pergunta do valor final de
  chain_norm > bm25_top1. Sucesso: limite inferior do CI90 de Δ > 0.
- **H-mh1b — write-side é o gargalo (claim característica):** Δ(chain_norm −
  chain_raw) > 0 com CI90 acima de zero. Esperado +0.10 a +0.25 (proxy dev:
  +0.115).
- **E-mh2 — profundidade (EXPLORATÓRIA, sem critério):** registrar acurácia
  por profundidade {2,3,4} para as quatro condições. Previsão registrada:
  bm25 ≈ 0 em depth≥3; a vantagem de chain não decai.

Previsões céticas pré-registradas como testáveis:
(a) análogos de interferência de edits falham com resposta errada, não
abstenção; (b) walk held-out cai abaixo dos 60.4% do dev (scoring é lexical
puro); (c) o alias map (calibrado no dev) perde eficácia em paráfrases novas —
o Δ(chain_norm − walk_norm) held-out estima esse custo.

## Escopo declarado

- Nada acima do 6k foi medido; claims de 262k proibidas até artefato existir.
- O vocabulário fechado de relações/templates é artefato do MAB e NÃO transfere
  para cenas conversacionais de relações abertas.
- A derivação de gold de cadeia é proxy judge-free (como mab.py sh), rotulada
  como tal.
- Falha reportada com o mesmo destaque que sucesso (compromisso do
  prereg-heldout.md §Resultado-métrica).
