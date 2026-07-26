# Duplo diamante: precisão da cena em palheiros grandes

**Data:** 2026-07-26 · **Gatilho:** falha pré-registrada de H2 (MAB 262k) + cena
perdendo nos estáveis (0.818 vs 0.955 do BM25 top-1). **Disciplina de dados:**
tudo aqui é pós-hoc sobre MAB (as 4 escalas viram DEV; o 262k está queimado
como confirmatório). LME held-out permanece intocável até o benchmark
pré-registrado fechar.

## Diamante 1 — Descobrir → Definir

Três investigações paralelas (autópsia dos 4 erros estáveis do 262k; autópsia
dos 17 erros de conflito do 262k + 15 do 64k; revisão de literatura 2024-2026).

### O que NÃO é o problema

- **Resolução de validade (a tese central) está limpa:** `Slot.current` não
  errou uma única vez em nenhuma escala (classe "mesmo slot, valor errado" = 0
  em 262k e 64k). Quando as duas versões chegam ao mesmo slot, a cena acerta
  0.92 do conflito.
- **Escala não degrada o mecanismo:** acurácia de conflito é plana
  (0.776 → 0.782 de 64k para 262k). O Δ encolheu porque o *baseline* se
  recuperou (o MAB escala palha, não cadeias de versão).

### O problema, definido (por impacto medido)

1. **Inconsistência do extrator fatura o índice (dominante — 71% dos erros de
   conflito no 262k).** Superfícies BYTE-IDÊNTICAS lidas em lotes diferentes
   recebem relações diferentes ("has author" vs "author of"; "is affiliated
   with" vs "affiliated with religion") — 29% dos moldes repetidos ganham >1
   chave canônica, taxa estável com a escala. Subtipo pior: o sujeito engole o
   predicado ("the head coach of X", relação vazia — 6-11% das triplas).
   Agrupamento canônico: só 0.64 dos pares de conflito no 262k. Par separado =
   moeda ao ar (0.54).
2. **Regime cego na seleção de slot (o mecanismo que escala mal).** O portão de
   sujeito nomeado aprova slots SEM nenhum sinal de relação; com overlap 0 dos
   dois lados, o desempate é recência — "o fato mais recente cujo sujeito casou
   por acaso" ('nokia|ceo' respondendo "official language of Nokia"). Candidatos
   parasitas de overlap-zero por pergunta: 0.3 → 1.0 de 64k para 262k. Causou
   3 das 4 perdas estáveis e 2 erros de conflito.
3. **Bugs determinísticos baratos:** numeral romano "I" ("John Paul I") apagado
   da consulta por `_QUERY_STOP` (primeira pessoa); sem stemming
   (citizen/citizenship, work/works/worked); 0.49% de triplas desalinhadas no
   lote do 262k.
4. **Ruído do benchmark:** ~18% dos erros de conflito do 262k têm gold do MAB
   apontando para a versão ANTIGA — inalcançáveis por qualquer memória correta.

### O que a literatura acrescenta (fontes no relatório do agente)

- **Substituir texto cru por estrutura perde; SOMAR estrutura ao cru ganha**
  (LongMemEval ICLR'25: chave = texto+fatos é o único design que vence
  consistentemente; chave = só-fatos/resumo perde feio).
- No próprio MemoryAgentBench, Mem0 = 18 e Zep = 7 no FactConsolidation contra
  BM25 ≈ 48-56. Nosso scene-query (0.78-0.80) está muito acima de ambos.
- Roteamento híbrido (Self-Route) iguala acurácia a -39-65% de custo; grafos
  ganham 1-4 pontos só em multi-hop/temporal e custam 10²-10⁵× na construção.

**Definição final:** em palheiros, a cena não perde por resolver validade
errado — perde porque (i) o índice se fragmenta por inconsistência do extrator
e (ii) a consulta aceita candidatos sem evidência de relação e desempata por
recência. Ambos pioram com a densidade do pool; nenhum é intrínseco à
arquitetura.

## Diamante 2 — Desenvolver (candidatas) → Entregar (plano)

Contrafactuais JÁ MEDIDOS pelos agentes (pós-hoc, dev, rotulados como tal):

| candidata | ataca | efeito medido no 262k |
|---|---|---|
| **S1. Ligar merge de irmãos no eval MAB** (`resolve_query_merged`, já implementado, só não ligado em `eval_scene_query`) | fatura de slot | conflito 0.782→**0.859**; geral 0.790→**0.840** (64k: 0.850→0.890) |
| **S2. Desempate por especificidade do sujeito ANTES do ts** | regime cego | stable 0.818→**0.909**; sem regressão em nenhuma escala; 64k conflito +3 |
| **S3. Canonicalização determinística pós-extração**: despir "the R of E" → sujeito E, relação R; normalizar "has/is X" → X; stemming leve no casamento de relação; consertar "I" romano no `_QUERY_STOP` | inconsistência + bugs | não medido ainda; alvo: agrupamento 0.64→0.85+ (ataca os 4-5 casos que o merge não alcança por sujeito diferente) |
| **S4. Fallback aditivo no regime cego**: se o melhor slot tem overlap de relação 0, NÃO responder da cena — cair para o BM25 top-1 (a cena anota, não substitui; alinhado com a literatura) | regime cego | não medido; alvo: stable ≈0.95 mantendo conflito ≥0.85 |
| S5. (futuro) Benchmark próprio com cadeias de atualização crescentes (5/10/20 versões por slot) | lacuna do MAB | teste real de "vantagem cresce com a idade da memória" |

Contrafactual descartado: exigir overlap de relação sempre (abstenção explode a
0.30, geral cai a 0.54) — o portão de sujeito é carga estrutural enquanto o
extrator esvaziar relações.

**Plano de execução (dev only, CPU, sem tocar no held-out nem na GPU do gemma):**

1. S1+S2+S3 juntos, medidos nas 4 escalas do MAB com a decomposição
   agrupamento × acc-condicionada (não só o número final).
2. S4 por cima, medindo o trade stable/conflict.
3. Sucesso = geral 262k ≥ 0.88 (hoje: BM25 0.770, cena 0.790) com stable ≥
   0.90 e conflito ≥ 0.85. Qualquer número desta página é dev/pós-hoc e será
   rotulado assim no README.
4. Validação honesta posterior: os mesmos mecanismos re-avaliados no LME
   dev (78 KU) — e só entram em claim forte num próximo ciclo pré-registrado.

## Entregar — resultados (branch `palheiros`, DEV/PÓS-HOC, mesmas triplas cacheadas)

Implementado: S2+S3 no código (stemming leve no casamento, portão sem o "I"
romano, especificidade antes do ts, `denominalize` na ingestão, has/have/had no
_STOP da relação); S1 e S4 como flags (`--merged`, `--blind-fallback`).
39 testes verdes (31 antigos + 8 novos em tests/test_haystack.py).

| escala | top1 | cena antes | cena S2+S3 | +S1 merge | (+S4 blind) |
|---|---|---|---|---|---|
| 6k   | 0.860 | 0.830 | 0.910 | **0.980** | 0.950 |
| 32k  | 0.830 | 0.880 | 0.900 | **0.950** | 0.950 |
| 64k  | 0.770 | 0.850 | 0.930 | **0.950** | 0.940 |
| 262k | 0.770 | 0.790 | 0.870 | **0.940** | 0.910 |

262k com S1+S2+S3: conflito **0.923** (era 0.782; ~3/78 são inalcançáveis por
gold antigo), stable **1.000** (era 0.818). Agrupamento canônico 0.641→0.731
(262k) e 0.701→0.836 (64k); o merge S1 cobre o residual em tempo de consulta.
Alvo (≥0.88 geral, ≥0.90 stable, ≥0.85 conflito) superado em todas as escalas.

**S4 descartado por evidência:** com S2+S3 consertando o regime cego na origem
(denominalize devolve sinal de relação ao slot), o fallback cego só descarta
respostas CORRETAS da cena em perguntas de conflito (−0.03 no 262k e 6k). A
flag existe, default off. Abstenção = 0 em todas as linhas: o portão de sujeito
continua segurando a cobertura.

Ressalvas: números dev, ajustados pós-hoc com autópsia deste mesmo conjunto —
válidos como engenharia guiada por mecanismo, não como claim confirmatório.
Próximos passos: (a) revalidar no LME dev (78 KU) com o pipeline conversacional;
(b) claim forte só em novo ciclo pré-registrado (idealmente com o benchmark de
cadeias de atualização crescentes, S5).

### Nota S5 (pesquisa complementar sobre benchmarks de cadeias de versão)

- **PI-LLM (arXiv 2506.08184)** é o instrumento mais próximo do H2 correto:
  acurácia em função de ATUALIZAÇÕES POR FATO (2→400 versões, sonda "valor
  atual", dials de distratores rastreados/não-rastreados; ablação de ordem
  sequencial vs embaralhada). **DKI (arXiv 2603.12271)** é o único outro com
  essa curva. Ambos medem decaimento rumo a zero no valor atual com intrusão
  dos sobrescritos — exatamente o regime onde a cena deveria brilhar.
- Realismo (HoH, Tabela 11): 95,6% das mudanças reais de fatos da Wikipedia em
  5 meses são UMA única atualização — cadeias longas são regime de estresse,
  não caso típico; enquadrar o claim como robustez a interferência.
- RULER e afins estão saturados e o "multi-value NIAH" não mede rastreamento
  de versão (SYNC, EMNLP 2025) — não usar como contraponto.

### Nota roteamento (pesquisa complementar; alimenta o ciclo LME, não este)

- **O portão é barato e vale pouco; a REGRA DE FUSÃO é o que vale** (ablação
  DTR: remover o gatilho de incerteza custa ~0; remover a fusão custa 6.7 EM).
  Consistente com nosso S4 descartado e com a derrota do routed ladder (§2l):
  o ganho está em COMO combinar cena+busca, não em escolher quem responde.
- **Evidência por tipo de pergunta é consistente na literatura:** estrutura
  vence temporal/preferência/fatos pré-materializados; perde lookup de turno
  único e open-domain (Mem0-g, Zep, HippoRAG por dataset). Coincide com as
  previsões por categoria do nosso pré-registro — citar na análise held-out.
- **União sem árbitro degrada precisão** (HybridRAG 0.79 abaixo dos dois
  canais); a ordem certa é unir candidatos e ARBITRAR depois.
- **Medir corretude de ROTA, não só de resposta** (Letta leaderboard:
  sub-busca e sobre-busca são falhas simétricas); publicar a coluna oracle
  (MemGAS: 10-21 pontos de headroom entre router e seleção perfeita).
- Braço de abstenção sem calibração degenera para recusa quase total (SLO
  router 94-100% recusa) — reforça a via conformal para o strict-select.
