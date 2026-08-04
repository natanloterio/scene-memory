# RELATÓRIO — Arquiteturas alternativas: o placar no fim da exploração

2026-08-03. Substitui o consolidado de 2026-08-02 (34d0dc7), com os números daquele
relatório recontados por pergunta nesta sessão e a régua unificada em V3 dos dois lados.

Atualização 2026-08-04: as DUAS recomendações únicas do dia foram executadas.
teto_multi_133 (previsão bfb3ed3, resultado 3933f4a): teto 115 = hoje-e2e, hipótese
morta pela barra, com um confundimento declarado (licença de abstenção ausente
no lado do teto). teto_multi_licenca (previsão 6d75031, resultado 35159bc)
fechou o confundimento com uma variável: teto 117/133, ainda abaixo da barra de
120 — **a morte é definitiva e multi-session sai da lista de alvos sem
asterisco**.

**RETRATAÇÃO (2026-08-04, mesma sessão): este relatório usava a LINHA DE BASE
ERRADA — e uma primeira versão da seção 5 de hoje (f4f30b5) recomendou integrar
um ganho JÁ INTEGRADO.** O "hoje" de todas as comparações acima é a e2e 361/422
(2688ca8, 08-02 18:36), mas `estado_atual.py` (e1a5053/89c4ae1, 08-03 08:31 —
ANTES deste relatório ser escrito às 16:59) define o estado canônico com guarda:
**461/500**, acervo inteiro em TODAS as rotas (temporal = `k_temporal[k0]`, as
demais = `acervo_rotas`), multi-session **118/133**, temporal **116/133**, e o
aviso explícito de que usar a config anterior como base já custou um delta 86
pontos inflado. A frase "acervo ainda NÃO integrado ao sistema" (seções 3/4)
descrevia a e2e, não o canônico. As medições de teto de hoje não mudam (a
comparação com a e2e estava pré-registrada). **Emenda na mesma sessão: a
bifurcação é de RÉGUA além de baseline.** O canônico inteiro é corrigido pelo
corretor OFICIAL do LongMemEval (`corrigir_oficial` — as três fontes conferidas
no código; é a régua dos alvos da Mastra, e `teto_oficial.py` existe exatamente
porque comparar alvo oficial com teto V2/V3 é régua diferente nos dois lados),
enquanto este relatório está em V3. "Canônico 118 contra teto 117" atravessa as
duas réguas e vale só como indicativo; a comparação limpa exigiria re-julgar os
tetos de hoje sob o oficial (~266 chamadas de juiz com cache — pendência
explícita, não número). A seção 5 foi reescrita: antes de qualquer braço novo,
fechar a passada única do sistema canônico na régua DELE.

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

| Categoria | Hoje (e2e ANTERIOR, 2688ca8 — ver retratação no topo) | Teto de oráculo (V3) | Folga | Braço do teto |
|---|---:|---:|---:|---|
| temporal-reasoning (133) | 113/133 = 85% | 123/133 = 92% | 10 perguntas | teto_quatro/cru_pensando (eed23c0, regrad. a27676d) |
| multi-session (133) | 115/133 = 86% | 117/133 = 88% (corte: [115, 118]) | 2 perguntas (piso de 1-2) | teto_multi_licenca (35159bc; base sem licença 115, 3933f4a) |
| multi-session · contagem (113) | 98/113 = 87% | 97/113 = 86% | 0 — encostou (+1, piso) | teto_contagem/texto_cru_pensando (regrad. a27676d) |
| single-session-user (70) | 63/70 = 90% | 66/70 = 94% | 3 perguntas | teto_quatro/cru_pensando |
| single-session-assistant (56) | 56/56 = 100% | 55/56 = 98% (pensando); 56/56 (cru) | 0 — resolvida (dif. de 1 = piso) | teto_quatro |
| single-session-preference (30) | 14/30 = 47% | 15/30 = 50% | 1 pergunta (piso) — **fora dos totais** | teto_quatro |

Notas obrigatórias:

- **A coluna "Hoje" desta tabela é a config ANTERIOR.** O canônico
  (`resultados_estado_atual.json`, acervo em todas as rotas) por categoria:
  multi-session **118**/133, temporal **116**/133, user **67**/70, assistant
  **56**/56, preference **28**/30, KU **76**/78 — total 461/500. As folgas contra
  os tetos leem-se de lá: temporal 123−116 = **7**; user 66−67 = **−1** (acima do
  teto, piso); preference 28 contra teto 15 — o teto de preference foi medido com
  o leitor do PROJETO e o canônico usa SYSTEM_RECOMENDACAO_V2: aquele teto está
  OBSOLETO para o leitor atual, não é evidência de nada. A migração completa da
  tabela é parte da recomendação da seção 5.
- **multi-session 133: teto medido DUAS vezes em 2026-08-04, e a segunda fecha o
  confundimento da primeira.** Braço base (bfb3ed3→3933f4a, protocolo teto_quatro sem
  licença): 115 = hoje, com cancelação exata por baixo (+7 nas 121 respondíveis, −7 nas
  12 `_abs` — evidência ouro destrói a abstenção sem licença). Braço licença
  (6d75031→35159bc, UMA variável: a licença de abstenção no system da rota contagem,
  o leitor completo de hoje): **117/133**, com o trade simétrico — `_abs` 3→10,
  respondíveis 112→107. Guarda disparada e explicada: 3 de 99 chamadas cortaram em
  MAX_TOKENS; a faixa de leitura [115, 118] fica inteira abaixo da barra de 120, então
  o veredito não depende do corte. Folga final: 2 perguntas, dentro do piso declarado
  de 1-2 — **não é alvo de tratamento**.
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
    leitor completo de hoje é o braço 29.

29. **Hipótese "a folga de multi-session estava mascarada pela licença ausente"**
    (teto_multi_licenca, previsão 6d75031, resultado 35159bc). Barra: teto com licença
    > 120/133. Medido: **117/133** — na faixa da previsão (121 [116,124]), abaixo do
    ponto e da barra. A licença faz exatamente o trade que o confundimento previa, e ele
    não paga: recupera 7 `_abs` e perde 5 respondíveis. Saldo +2 sobre o base = piso.
    Guarda MAX_TOKENS disparada, explicada e delimitada (3/99; faixa [115,118], toda
    abaixo da barra). **Multi-session sai da lista de alvos em definitivo.**

O que PAGOU, com o mesmo destaque: **roteador** +76 nas 422 (595d4bd); **raciocínio em
temporal** +23 na rota (95→118 sob o braço do split, 875afdd); **denso na contagem** +7
replicado com previsão própria (82→89, 7a2e20b) e 89→93 com raciocínio (0706695);
**licença de abstenção na contagem** +3 (declarada em cd1e87b); **e2e** 361/422
(2688ca8); **acervo inteiro na rota temporal** +4 na rota isolada (114→118 em 129,
62adc63 — ainda NÃO integrado ao sistema); **V3** e os **tetos** como instrumentos.

---

## 4. A folga que sobrou, e o endereço dela

Sob V3, mesma régua dos dois lados:

- **multi-session (133): folga 2, no piso — FECHADA em definitivo** (3933f4a +
  35159bc). Sob o leitor completo de hoje, teto 117 contra hoje 115; os 16
  fora-de-alcance do braço vinculante são 2 M2 (`_abs` que nem a licença salva) e 14 S
  — número errado contra gabarito numérico com evidência perfeita, coerente com
  fc30810: o erro é de entrada da lista, não de soma. É limite de LEITURA/tarefa, e o
  raciocínio já está pago. Não é alvo de tratamento.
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

A versão anterior desta seção (f4f30b5, `acervo_temporal_e2e`) está RETRATADA: pedia
integrar o acervo na rota temporal, e o estado canônico (`estado_atual.py`, 461/500)
já o conta integrado — a premissa "nunca integrado" veio da linha de base errada, e a
previsão nunca foi executada. O que falta de verdade não é braço: é RÉGUA. Este
relatório inteiro compara contra a e2e de um sistema que já não é o atual, e o
repositório mantém duas verdades (e2e 361/422 como "sistema medido numa passada";
envelope canônico 461/500 como união de células por rota, com guarda e rotas
conferidas). A recomendação é fechar essa bifurcação de uma vez:

```json
{
  "nome": "e2e_canonica",
  "de_onde_vem": "estado_atual.py (89c4ae1) define o canonico 461/500 como UNIAO de celulas de quatro sondas — rotas conferidas contra o roteador real, zero divergencias — mas nenhuma rodada UNICA do sistema com as configs canonicas (acervo inteiro em todas as rotas, CHARS_MAX 700k) existe. A distincao sistema-vs-envelope e a que 2688ca8 declarou importante: 'todo estado publicado antes era envelope'. Alem disso este relatorio compara tetos contra a e2e anterior; a tabela da secao 1 precisa migrar o 'hoje' para o canonico.",
  "hipotese": "sistema.py com K=acervo e CHARS_MAX 700k reproduz o envelope canonico quase inteiro do cache (as memorias das celulas tem o mesmo fingerprint): 461/500 confirmado como numero de SISTEMA, e qualquer divergencia entre a passada unica e o envelope e achado — despacho ou cache lido errado.",
  "risco_declarado": "se as memorias montadas por sistema.py nao baterem byte a byte com as das sondas (ordem do BM25, renderizacao, teto de corte), o cache nao e lido, o custo sobe de ~zero para ~500 chamadas e qualquer diferenca vira confundimento de sorteio. Verificar com --dry ANTES: a contagem de cache-hits e a guarda. Se a passada unica der abaixo de 461, reportar as viradas por rota antes de concluir qualquer coisa.",
  "previsao": {
    "ponto": "461/500 = 92%",
    "faixa": [458, 461]
  },
  "falsificacao": "a leitura 'o canonico e um numero de sistema' MORRE se a passada unica ficar abaixo de 458/500 (3+ perguntas de divergencia = acima do piso) — ai o envelope superestima o sistema e a tabela tem de usar o numero da passada, nao o do envelope. Guardas: dry-run com contagem de cache-hits antes de rodar; vazias e sem-nota exigido 0; finish_reason vigiado; a guarda de estado_atual.py continua valendo para o envelope.",
  "regras_de_leitura_declaradas_antes": "corretor OFICIAL do LongMemEval (corrigir_oficial) — a regua do canonico e das celulas dele; NAO a V3 deste relatorio (correcao declarada antes de rodar: a versao 9261ed2 desta secao dizia V3 por engano, descoberto ao conferir qual juiz cada fonte do canonico usou). As 500 (422 + 78 KU), nenhuma exclusao; comparacao por pergunta contra resultados_estado_atual.json, viradas por rota; nenhuma conclusao de diferenca de 1-2 perguntas. Junto, a tabela da secao 1 migra o 'hoje' para o canonico (docs, custo zero).",
  "custo": "se o cache casar: ~zero chamadas novas, minutos de parede. Se nao casar: ate ~500 leitor + ~500 corretor, e ai PARAR e reportar em vez de pagar — o objetivo e reconciliar regua, nao pagar uma e2e nova as cegas. Muda sistema.py (results/extractor_experiment/), zero toque em scene_memory/ e benchmark_testing/."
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
