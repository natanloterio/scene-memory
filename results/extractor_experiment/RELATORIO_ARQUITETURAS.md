# RELATÓRIO — Arquiteturas alternativas: o placar no fim da exploração

2026-08-03. Substitui o consolidado de 2026-08-02 (34d0dc7), com os números daquele
relatório recontados por pergunta nesta sessão e a régua unificada em V3 dos dois lados.

Atualização 2026-08-04: a recomendação única da seção 5 foi EXECUTADA (previsão
bfb3ed3, resultado 3933f4a). O teto das 133 multi-session entrou na tabela, a
hipótese de folga morreu pela barra, e a seção 5 traz a sucessora — a variante
que fecha o único confundimento declarado da medição.

**O total das 422 SUBIU.** Sob régua V2 fixa dos dois lados, o roteador levou as 422 de
235 para 311 (+76 perguntas, barra de +12; 595d4bd). Com a fase do leitor montada por
rota, a PRIMEIRA medição ponta a ponta deu **361/422 = 86% sob régua V3** (previsão
ANTES cd1e87b: 300 [285, 315]; resultado 2688ca8 — a barra de <285 não disparou, e o
medido saiu da faixa POR CIMA em 46). Sem preferência, que está fora dos totais:
**347/392 = 89%**. Nenhum nível deste relatório compara com os históricos V1
(58/70/71/86/89/17): a régua mudou nesta exploração, e a seção 2 diz quanto.

Procedência: os braços de régua, busca, despacho e leitura vieram do handoff desta
sessão e foram verificados; os braços da fase do leitor e do pós-e2e (08-02 17:30 →
08-03 02:18) **não estavam no handoff** — foram lidos do git e conferidos nos arquivos.
Todos os totais da e2e foram recontados por pergunta contra `longmemeval_oracle.json`
nesta sessão e batem byte a byte.

---

## 1. O placar novo, com o teto ao lado

Régua: **corretor V3 dos dois lados de cada linha** (sistema = e2e por pergunta, já em
V3; tetos = campo `depois` de `resultados_corretor_v3.json`, por_braco). Sem teto medido
ao lado, o número não entra na tabela.

| Categoria | Hoje (e2e, 2688ca8) | Teto de oráculo (V3) | Folga | Braço do teto |
|---|---:|---:|---:|---|
| temporal-reasoning (133) | 113/133 = 85% | 123/133 = 92% | 10 perguntas | teto_quatro/cru_pensando (eed23c0, regrad. a27676d) |
| multi-session (133) | 115/133 = 86% | 115/133 = 86% | 0 — encostou (+0) | teto_multi_133/sonda_teto_multi (3933f4a) |
| multi-session · contagem (113) | 98/113 = 87% | 97/113 = 86% | 0 — encostou (+1, piso) | teto_contagem/texto_cru_pensando (regrad. a27676d) |
| single-session-user (70) | 63/70 = 90% | 66/70 = 94% | 3 perguntas | teto_quatro/cru_pensando |
| single-session-assistant (56) | 56/56 = 100% | 55/56 = 98% (pensando); 56/56 (cru) | 0 — resolvida (dif. de 1 = piso) | teto_quatro |
| single-session-preference (30) | 14/30 = 47% | 15/30 = 50% | 1 pergunta (piso) — **fora dos totais** | teto_quatro |

Notas obrigatórias:

- **multi-session 133: teto medido em 2026-08-04** (previsão bfb3ed3 ANTES, resultado
  3933f4a; guardas todas verdes). O teto veio IGUAL ao hoje, e a estrutura por baixo é
  uma cancelação exata (análise secundária, não pré-registrada): nas 121 não-`_abs` o
  teto é 112 contra 105 de hoje (+7 reais); nas 12 `_abs`, 3 contra 10 (−7) — evidência
  ouro destrói a abstenção, o leitor vê material relacionado e força um número. **Um
  confundimento declarado**: a sonda usou o enumerar v2 SEM a licença de abstenção
  (receita literal do teto_quatro, pré-registrada), mas o sistema de hoje na rota
  contagem usa enumerar v2 COM licença (`sistema.py:259`) — o lado do teto teve leitor
  mais fraco exatamente nas 12 `_abs`. Limite aritmético do efeito: +9 (teto até 124).
  A seção 5 é a variante que fecha isso.
- A linha da contagem é um RECORTE das 133, não soma com ela. O sistema (98) ficou 1
  acima do teto de oráculo (97) — diferença no piso de ruído (1 em 122); a leitura é
  "encostou", nunca "superou".
- **preference fora dos totais**: três redações do mesmo juiz dão 12% / 34% / 31% com o
  sistema parado (resultados_tres_reguas, a27676d); matcher 8–11%. O instrumento não
  mede a categoria. A folga de 1 pergunta sob V3 não é conclusão.
- Configuração medida (declarada ANTES em previsao_e2e.json): rota contagem = texto cru
  top-20 DENSO qwen3/trecho + enumerar v2 + raciocínio + licença de abstenção; rota
  temporal = texto cru DATADO top-20 BM25 + raciocínio, sem licença; tronco = texto cru
  top-5 BM25 + raciocínio. Gatilho por regex na pergunta, sem rótulo do benchmark —
  custa 2 perguntas contra saber a categoria (311 vs 313 sob V2, 595d4bd).

---

## 2. Quanto a régua moveu — a informação mais importante deste relatório

A Fase 0 reescreveu a comparabilidade do repositório inteiro. Três versões: V1
(histórica, chaveava na forma do GABARITO), V2 (a352b24, chaveia na PERGUNTA — saiu
FROUXA), V3 (a27676d, mantém a chave e fecha a espingarda). **V3 é a régua vinculante.**

- **Re-correção V2 de 49 braços / 6.803 gradings / 1.561 pares** (d81ef52): total 59,5%
  → 61,4% (+1,9 pts), com 131 viradas F→V contra 5 V→F — assimetria que provou régua
  mais frouxa, não re-chaveada. Por categoria: multi +1,5, temporal +0,2, user +3,0,
  assistant +2,2, **preference +13,7 (sinal INVERTIDO da previsão)**.
- **As três réguas nos mesmos 1.128 pares** (a27676d): total V1 41,1% / V2 43,5% / V3
  43,4% (matcher 26,2%). Preference: 12,3% / 33,8% / 30,8% — com o sistema parado.
- **Números publicados reescritos**: o 70% da contagem (V1, 79/113) é 73% sob V2
  (82/113, achado lateral de 2f7c65d). Os tetos mudaram com a régua: temporal 124→123,
  user 65→66, assistant 55→55, preference 17→**15**, oráculo da contagem 91 (V1) →
  95 (cru) / 97 (pensando) sob V3. A tabela do consolidado anterior (34d0dc7) misturava
  teto V2 com sistema V3; este relatório usa V3 dos dois lados.
- **Maiores braços movidos V1→V3** (resultados_corretor_v3, por_braco):
  enumerar_outras/base1024 +7,7; teto_quatro/preference/cru −6,7; enumerar_outras_v2
  +5,1; teto_contagem/texto_cru +3,5; benchmark_completo +3,1. **22 dos 56 braços
  moveram menos que o piso de 1 pergunta** — a maioria das conclusões históricas fica.
- **Gabaritos**: a auditoria (0a92764, era V2) achou 90/422 inscoráveis; a RETRATAÇÃO
  (36e4b24) corrigiu: sob o corretor V3, que é o instrumento vinculante, as multi-frase
  são escoráveis (aceita 49/66; só o matcher lexical falha, 1/66). O que segue sem
  critério satisfazível: as **30 rubricas de preference** (régua não é resposta). A
  abstenção fechou por sistema: V3 aceita recusa contra gabarito de abstenção em 41/47
  e a licença por rota fez o leitor acertá-las.
- **O desacordo corretor×matcher é GLOBAL** (9–23% em todas as categorias, pior em
  assistant com 23,2% e zero gabarito impossível — 0a92764). Proibido comparar braços
  por matcher em single-session-assistant; lista de exclusão não conserta comparador.

**Regra de leitura de agora em diante**: nível só compara com nível na MESMA régua;
todo delta desta exploração foi medido sob régua fixa dos dois lados.

---

## 3. O que morreu nesta rodada

Os onze braços falsificados anteriores permanecem na lista; estes a ESTENDEM. Braço
falsificado é resultado publicável.

Da sessão de verificação (handoff):

12. **Denso qwen3/trecho top-10 no lugar do bm25 top-20** (eb8b819). Barra: ≥ +6 sob V2
    e sinal positivo em V1 e matcher. Medido: +1 / +2 / −1; pareado 11 ganhas, 10
    perdidas. A cobertura extra converteu 46% onde o BM25 perde.
13. **Seletor LLM tolerante top-10** (5f02a8a). Barra B1: ≥ +4 sobre bm25 top-20 nos
    dois corretores; medido +0 / +0 — empate exato com metade das palavras. B2
    (mecanismo): +2 / +4 contra ≥ +4 nos dois.
14. **Busca por instância**. Morta na guarda de cobertura: top-10 = 73,5%; o acerto nem
    foi medido.
15. **Auto-consistência (voto de 3 a T=0,7) na contagem** (2f7c65d). Barras: voto ≥
    média+3 (deu +2,3) e voto ≥ 84 (deu 81, contra 82 do guloso). O voto paga
    exatamente a temperatura que precisou para existir. Teto do método: união = 86.
16. **Hipótese "o furo de preference é a espingarda do corretor"** (B3, d81ef52).
    Barra: saldo negativo; medido +13,7 com sinal invertido.
17. **Hipótese "a reescrita do corretor é conserto local"** (B4, d81ef52). Barra:
    user/assistant ≤ 3 pts; user +3,0 e 131 F→V / 5 V→F — era régua nova, daí a V3.
18. **Hipótese "lista de exclusão resolve o desacordo de régua"** (B1, 0a92764).
    Barra: single-session < 15%; medido 17,1% e 23,2%.
19. **Hipótese "o 17% de preference é só artefato de régua"** (B2, 0a92764). Barra:
    corretor aprovaria ≥ 40%; aprova 17% — o leitor responde no gênero errado.
20. **Hipótese "o buraco de preference é do medidor"** (eed23c0). Barra: teto ≤ 50%
    (V2); medido 57% — evidência certa levou 5→17.
21. **Hipótese "o erro do roteador é falso positivo"** (3ffa0c1). Barra: capturas por
    engano custarem ≥ 3; medido −2, no piso. O erro real é FALSO NEGATIVO: o despacho
    perdia para o melhor global nos seis pares.
22. **Hipótese "o modelo erra a SOMA na contagem"** (fc30810). Barra: conta_falha ≥ 25%
    dos decomponíveis; medido 0/19, e 33/33 contas explícitas do modelo corretas. O
    erro é de ENTRADA (lista curta ou evidência duplicada).

Da fase do leitor e do pós-e2e (lidos do git, não do handoff):

23. **Raciocínio na contagem sobre BM25** (03adff1): +2, exatamente a barra, e ela
    falha (81→83, com 5/113 sem linha ANSWER, reportadas).
24. **Split contínua/discreta do raciocínio** (875afdd): a partição não se confirma.
25. **Denso em temporal** (278c1e3): −1 (118→117, n=133) — dentro do piso; a leitura
    firme é "não paga onde a evidência é concentrada", e isso delimita o denso.
26. **Datar a rota de contagem** (3ad13a5): −4 (115→111, n=135) — terceira medição do
    mesmo sinal em orçamentos que variam 58x; datar atrapalha quem conta e não é
    competição por espaço.
27. **Seletor de FOCO em temporal** (bd7dea9): 0 acertos em 11 contra barra de 4.

Da sessão de 2026-08-04:

28. **Hipótese "existe folga real em multi-session além da contagem"** (teto_multi_133,
    previsão bfb3ed3, resultado 3933f4a). Barra: teto > 120/133. Medido: **115/133 —
    igual ao hoje, +0**. A previsão da seção 5 (125, faixa [120,129]) errou por cima em
    10 e saiu da própria faixa; a aritmética declarada ANTES no bfb3ed3 (máximo ~117 com
    a contagem cacheada em 97) foi o que segurou. Ressalva no mesmo commit: o resultado
    vale sob o protocolo pré-registrado (sem licença de abstenção); a variante com o
    leitor completo de hoje é a recomendação da seção 5.

O que PAGOU, com o mesmo destaque: **roteador** +76 nas 422 (595d4bd); **raciocínio em
temporal** +23 na rota (95→118 sob o braço do split, 875afdd); **denso na contagem** +7
replicado com previsão própria (82→89, 7a2e20b) e 89→93 com raciocínio (0706695);
**licença de abstenção na contagem** +3 (declarada em cd1e87b); **e2e** 361/422
(2688ca8); **acervo inteiro na rota temporal** +4 na rota isolada (114→118 em 129,
62adc63 — ainda NÃO integrado ao sistema); **V3** e os **tetos** como instrumentos.

---

## 4. A folga que sobrou, e o endereço dela

Sob V3, mesma régua dos dois lados:

- **multi-session (133): folga zero AGREGADA, medida** (3933f4a). Teto 115 = hoje 115.
  Por baixo, +7 nas 121 respondíveis (endereço: LEITURA — contar certo com evidência
  perfeita; os 9 fora-de-alcance S são todos número errado, coerente com fc30810: o
  erro é de entrada da lista, não de soma) e −7 nas 12 `_abs` (endereço: MEDIDOR/
  LICENÇA — o protocolo do teto proíbe abstenção; 9 dos 18 fora-de-alcance são M2).
  O único confundimento declarado (licença ausente no lado do teto) é o que a seção 5
  fecha; até lá, multi-session NÃO é alvo de tratamento.
- **temporal-reasoning: 10 perguntas até 123.** Endereço repartido em três: BUSCA — o
  acervo inteiro na rota isolada paga +4 (62adc63), medido e não integrado; DESPACHO —
  perguntas roubadas da rota de casa pelo gatilho de forma (o preço de existir como
  sistema, 34d0dc7); MEDIDOR — parte dos fora-de-alcance do teto era defeito do
  instrumento (7 de 9 na classificação da era V2, eed23c0). O raciocínio, que era a
  maior fatia da folga, já está pago e dentro do sistema.
- **multi-session · contagem: folga zero.** 98 contra teto 97 (dif. de 1, piso). Para
  subir aqui é preciso subir o TETO, e acima dele o que existe é contrato de pontuação
  (gabarito/medidor), não arquitetura.
- **single-session-user: 3 perguntas até 66.** Na classificação do teto (era V2), 3 dos
  5 fora-de-alcance eram medidor e 2 sistema (ex.: 118b2229, o assistente contradiz o
  usuário e o leitor seguiu o assistente). Endereço: leitura/medidor; retorno baixo.
- **single-session-assistant: zero.** 100%, hoje no teto ou acima dele por 1 (piso).
- **single-session-preference: sem folga MENSURÁVEL.** 14 vs 15 (piso) — e sem
  instrumento: o endereço é o MEDIDOR, por contrato de pontuação (rubrica para
  gabarito-régua), o que invalida comparabilidade histórica e só entra como decisão
  explícita, nunca como efeito colateral de um braço.

---

## 5. Recomendação única

A recomendação anterior (teto_multi_133) foi EXECUTADA em 2026-08-04 e a hipótese
morreu pela barra — item 28 da seção 3. Sobra dela exatamente UM fio solto, e a
recomendação nova é fechá-lo em vez de abrir frente nova: o teto das 133 foi medido
com o leitor SEM a licença de abstenção que o sistema de hoje tem na rota contagem
(`sistema.py:259`), e as 12 `_abs` — onde o teto perde 7 — são o lugar exato onde essa
diferença age. Enquanto esse confundimento estiver aberto, "multi-session está no
teto" é uma conclusão com asterisco; fechado, ou a categoria sai da lista de alvos em
definitivo, ou reabre com folga medida. O próximo alvo em qualquer dos dois desfechos
já está mapeado: temporal (folga 10, seção 4).

```json
{
  "nome": "teto_multi_licenca",
  "de_onde_vem": "teto_multi_133 (3933f4a) deu 115/133 = hoje, com confundimento declarado no proprio commit: o lado do teto usou SYSTEM_ENUMERAR_V2 puro (receita pre-registrada do teto_quatro) e o sistema de hoje usa SYSTEM_ENUMERAR_V2 + LICENCA na rota contagem (sistema.py:259). O corte por _abs mostra o efeito: teto 3/12 contra 10/12 de hoje nas _abs, e +7 do teto nas 121 respondiveis. Limite aritmetico do confundimento: +9, teto ate 124 — acima da barra de 120 que matou a hipotese.",
  "hipotese": "com o leitor COMPLETO de hoje (enumerar v2 + licenca) e evidencia ouro, as _abs voltam e o teto das 133 fica acima de 120 — a folga real de multi-session estava mascarada pelo protocolo sem licenca, nao ausente.",
  "risco_declarado": "a licenca pode nao pagar com evidencia ouro: com so as sessoes de ouro na frente, 'nao ha mencao explicita' fica mais dificil de afirmar do que com a busca imperfeita de hoje — e a licenca ja custou -15 em 156 quando mal aplicada. Se o teto com licenca ficar <= 120, a morte da hipotese original vira DEFINITIVA, multi-session sai da lista de alvos sem asterisco, e o alvo passa a ser temporal (folga 10). Resultado igualmente publicavel.",
  "previsao": {
    "ponto": "121/133 = 91%",
    "faixa": [116, 124]
  },
  "falsificacao": "a hipotese MORRE se o teto com licenca for <= 120/133 — o mesmo limiar pre-registrado do teto_multi_133, sem ajuste. MEDICAO QUEBRADA (nunca 'teto') se vier abaixo de 115/133. Guardas identicas ao teto_multi_133: vazias e sem-nota exigido 0, longas <= 15%, sem_linha_answer reportado, finish_reason vigiado. Reportar as viradas nos DOIS lados (o que a licenca ganha nas _abs e o que custa nas respondiveis), nunca so o saldo.",
  "regras_de_leitura_declaradas_antes": "corretor V3 dos dois lados; substring_match_relaxed lado a lado, nunca primario; as mesmas 133, nenhuma exclusao; unica variavel contra teto_multi_133 e a LICENCA no system da rota contagem (uma variavel por braco, licao 3); fora-de-alcance M1-M4; nenhuma conclusao de diferenca de 1-2 perguntas.",
  "custo": "o system muda, entao o cache do leitor e frio: ~133 chamadas de leitor + ~133 de corretor; minutos, nao horas; zero mudanca em scene_memory/ e zero toque em benchmark_testing/."
}
```

---

## Apêndice — o que esta sessão verificou por reconta própria

- e2e (2688ca8): total 361/422 e por categoria (115/133, 113/133, 63/70, 56/56, 14/30)
  recontados por pergunta contra `data/lme_raw/longmemeval_oracle.json` — exatos.
- Subconjunto contagem na e2e: 98/113, computado com o conjunto de perguntas dos braços
  de acerto_embeddings.
- Tetos V3: extraídos de `resultados_corretor_v3.json` (por_braco, campo `depois`).
- Cadeias previsão-antes→resultado conferidas no git para: e2e (18:31→18:36),
  roteador (14:13→14:19), teto_quatro (12:55→13:09), acerto_embeddings (13:43→13:49),
  acerto_seletor (13:53→14:02), autoconsistência (14:25→14:30), sublistagem v2.
- Braços citados da fase do leitor conferidos nos arquivos: resultados_contagem_racio
  (81→83), resultados_denso_contagem (82→89), resultados_denso_racio (89→93),
  resultados_denso_temporal (118→117), resultados_contagem_datada (115→111),
  resultados_k_temporal (114→118 em 129), resultados_split_confirma (95→118),
  resultados_foco_temporal (0/11), resultados_inscoraveis (retratação).
