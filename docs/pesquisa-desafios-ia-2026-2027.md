# Desafios da indústria de IA: 6 e 12 meses

**Horizonte A (6m):** ago/2026 – jan/2027 · **Horizonte B (12m):** ago/2026 – jul/2027
**Referência:** 31/07/2026 · **Decisão que apoia:** roadmap de produto e infraestrutura, 12 meses. Build / buy / wait.
**Escopo:** eixos 1–3 (infraestrutura, tecnologia, adoção). O eixo 4 — rails de agentes — está em `pesquisa-rails-agentes-2026-2027.md`, por ter base de fontes distinta.

## Nota de método

Duas passagens de verificação adversarial (3 votos, 2 refutações matam). A primeira estratificava mal — infraestrutura consumiu todos os 25 slots e adoção e rails ficaram sem nenhuma afirmação testada. Corrigida e reexecutada: 60 afirmações, 12 por eixo, 38 confirmadas, 22 refutadas. Por isso **"refutado por verificação" e "não verificado neste ciclo" aparecem sempre separados**: o primeiro é fato sobre o mundo, o segundo sobre o processo.

Duas ressalvas transversais. (a) A segunda passagem **esgotou o orçamento de busca (200/200)** antes de varrer fontes contraditórias; as sobreviventes foram checadas contra o documento primário, mas "nenhuma fonte contraditória existe" não foi testado. (b) Quatro dos cinco achados de infraestrutura vêm de emissores com interesse no enquadramento — guidance é PROJEÇÃO COM INTERESSE; a exceção que merece peso é quando um fornecedor diz algo contra a própria receita.

---

## 1. Sumário executivo

1. **O gargalo de compute é backend — packaging e tester —, não wafer.** Wei, TSMC, 16/07/2026: *"our packaging capacity is so tight that now it limits my customers' growth"*. Corre contra a receita de quem falou. → Contrato de capacidade, não otimização de modelo.
2. **Nada anunciado em julho/2026 entrega na janela.** *"five to seven years. There are no shortcuts."* A14 em volume só em 2028. → Oferta de acelerador é constante nos 12 meses.
3. **A fragilidade está no financiamento, não na demanda.** Amazon: capex líquido TTM de US$169,0 bi > caixa operacional de US$161,4 bi. Meta: US$278,99 bi de leases não iniciados, 4,8x em nove meses. → O risco de repasse de preço de cloud vem daqui.
4. **Os benchmarks não separam mais o topo.** 29 de 60 saturados; 42,9% entre os lançados nos últimos 24 meses (ICML 2026). → Eval interno sobre seu dado. Build agora.
5. **Grounding não resiste a evidência falsa, e a falha domina na síntese.** FCAR 0% sem injeção; 54,7% com um documento enganoso; **85,5%** se entra antes da síntese. Defesas deixam 15–62%. → Verificar na síntese, não só na ingestão.
6. **Teto agêntico abaixo de um terço.** 28,3% no melhor modelo, média de 6,4% entre 17; 79% das falhas estouram orçamento com reward de 0,10–0,35. US$170–338 por tarefa concluída. → Precifique por tarefa concluída.
7. **Agentes quebram no estado transacional, não no uso de ferramenta.** Identificar o item: ~0,90; quantidade, cupom e orçamento: 0,565–0,620. → Máquina de estado e verificação determinística do seu lado. Build, e defensável.
8. **Identidade de agente é gargalo de hoje; pagamento M2M está fora da janela.** No MCP corrente autorização é **OPCIONAL** e RFC 8693/9396/7009 estão ausentes — tratamento completo no documento companheiro sobre rails. → Construa sua camada de identidade, escopo e revogação; não espere o protocolo.
9. **O AI Act de alto risco saiu da janela.** Anexo III em 02/12/2027, Anexo I em 02/08/2028, prazo fixo sem antecipação. → Despriorize; mas ver a tensão do Art. 50 em D9.
10. **Energia não tem número verificado nesta passagem** — as duas afirmações submetidas foram refutadas 0-3. O que uso vem da primeira. Lacuna do ciclo, não ausência no mundo.

---

## 2. Tabela mestre

Probabilidade é INFERÊNCIA MINHA; impacto é sobre empresa de software da camada de aplicação.

| # | Eixo | Desafio | Horiz. | Prob. | Impacto | Conf. |
|---|---|---|---|---|---|---|
| D1 | Infra | Backend/packaging vinculante; nada entrega na janela | 6m+12m | Alta | Alto | Alta |
| D5 | Tech | Avaliação não separa o topo; oráculos frágeis | 6m+12m | Alta | Alto | Alta |
| D6 | Tech | Grounding não resiste a evidência falsa | 6m+12m | Alta | Alto | Média |
| D2 | Infra | Buildout fora do caixa operacional | 12m>6m | Média | Alto | Alta |
| D7 | Tech | Teto agêntico e quebra em estado transacional | 6m+12m | Alta | Alto | Média |
| D4 | Infra | Energia no teto; HBM em renda monopolística | 6m+12m | Alta | Médio | Alta |
| D3 | Infra | Exportação como alocação; G42/Core42 em 06/04/2027 | 12m | Média | Médio | Alta |
| D10 | Adoção | IA lidera razão de corte; tech acelera mais | 6m+12m | Alta | Médio | Alta |
| D8 | Adoção | ~3 pp/semestre, concentrado em 20+ funcionários | 6m | Média | Médio | Média |
| D9 | Adoção | Alto risco do AI Act **fora** da janela | Fora | Alta | Baixo | Alta |

---

## 3. Eixo 1 — Infraestrutura

Evidência mais densa — transcrição com Q&A adversarial, três filings de 29–30/07/2026, duas regras finais do Federal Register — e onde o viés de fonte é mais forte.

### D1 — O gargalo é backend, e já está fixado

A escassez dos dois horizontes não é decisão futura, é física contratada. O constrangimento mais apertado declarado é packaging, com tester em segundo, e o ciclo de um nó novo não cabe na janela.

**Evidência.** FATO OBSERVADO — transcrição LSEG da TSMC, 16/07/2026: além das falas do sumário, *"the tester in shortage"*. Sobre wafer leading-edge Wei **recusa quantificar** e diz só *"a very big gap"* — a afirmação de que a demanda excede a capacidade "em mais que os 30–50% do sell-side" foi **refutada 0-3**; não atribua número aqui. Capex 2026 elevado a US$60–64 bi (segunda revisão em seis meses: US$52–56 em jan, ~US$56 em abr), com duas causas declaradas — demanda **e** inflação de preço de ferramenta. Alocação de 10–20% para packaging/test/mask. FATO OBSERVADO — Microsoft, 29/07/2026: +1 GW no trimestre, 31 novos data centers, e ainda *"demand continues to exceed available capacity"*; em abril já guiara *"constrained at least through 2026"*, cobrindo metade do horizonte de 6 meses por guidance explícito. Precisão: a Microsoft **não** atribui a restrição a energia.

**Horizonte:** ambos, mesma intensidade — não há inflexão em 12 meses. Sente primeiro quem compra capacidade reservada em região específica; depois a camada de aplicação, via preço e fila.

**Para não se materializar:** demanda de packaging cair por adiamento de data center — a TSMC monitora isso (*"we are checking the AI data centers' progress"*; energia não está na lista de Wei, aparece na pergunta do analista); ou o EMIB-T da Intel absorver volume material em 12 meses.

**Roadmap:** *wait* em plano que dependa de queda de preço de inferência por folga de oferta; *buy* capacidade contratada se há piso de latência; *build* eficiência de token, única alavanca sob seu controle.

### D2 — O buildout saiu do caixa operacional

Financiamento migrou para dívida, leasing não iniciado, JV não consolidada e reclassificação contábil. Tudo **divulgado**, não ocultado — a questão é magnitude e cronograma.

**Evidência.** FATO OBSERVADO — Amazon, 8-K Ex-99.1, 30/07/2026: capex líquido TTM US$169,007 bi (+64%) contra caixa operacional TTM de US$161,403 bi; FCF TTM de −US$7,604 bi (de +US$18,184 bi); dívida de longo prazo 65,648 → 128,894 bi em seis meses. Correção: os US$169,0 bi são capex **total**, e só o aumento de US$66,1 bi é atribuído a IA pela empresa.

FATO OBSERVADO — Microsoft, FY26 Q4, 29/07/2026: capex de US$41 bi no trimestre de junho contra US$31,9 bi no de março. O capex de calendário 2026 caiu de ~US$190 para ~US$175 bi **apenas** porque estender a vida útil de data centers de 15 para 25 anos desloca leases de finance para operating, que não entra em capex — ~8% de um número anual sai da linha sem mudar um dólar de gasto.

FATO OBSERVADO — Meta, 10-Q de 30/06/2026: US$278,99 bi de leases **não iniciados**, série 58,14 (30/09/2025) → 103,77 → 182,88 → 278,99, contra +42% de dívida no mesmo período. JV da Louisiana explicitamente não consolidada (*"we are not the primary beneficiary"*), exposição máxima de US$46,03 bi. Dos US$349,31 bi de compromissos não canceláveis, **~US$100 bi caem na janela** por pro rata. Precisão: sobre leases comprometidos a razão é ~4,7x a dívida de longo prazo, **não** "uma ordem de magnitude".

Contraponto parcial: AWS no 2T26 com US$42.232 mi (+36,8%), *"our fastest growth in 18 quarters"* — mas o lucro é dominado por marcação não-caixa (*"other income of $53.4 billion, primarily from our investments in Anthropic"*). **A afirmação equivalente para a Microsoft foi votada 1-2 e não sobreviveu** — o lastro pró-receita é AWS, não o conjunto dos hyperscalers. Também **refutada 0-3**: concentração de backlog em um único laboratório via RPO.

**Horizonte:** 12 meses mais que 6 — nos primeiros 6 os compromissos são contratuais; o estresse aparece se houver reprecificação de crédito. **Para não se materializar:** receita de IA acelerar na velocidade do capex em **mais de um** comprador; hoje há um caso, não um padrão.

**Roadmap:** *wait* antes de compromisso plurianual de cloud com piso de consumo; negocie cláusula de repasse; mantenha portabilidade de inferência entre dois fornecedores — esse custo é seguro contra reprecificação.

### D3 — Exportação como instrumento de alocação (tratamento curto)

*Curto de propósito: só morde se você hospeda via entidades dos EAU. Para a maioria dos roadmaps de software é ruído — mas é datável, então entra.*

FATO OBSERVADO — 91 FR 1684, RIN 0694-AK43, efetiva 15/01/2026: para itens com TPP < 21.000 e DRAM bandwidth < 6.500 GB/s (o preâmbulo nomeia H200 e MI325X), a política sai de presunção de negação para caso-a-caso sob nove certificações. Duas decidem: a exportação *"will not be filled if doing so would result in any delay in fulfilling any... orders from customers in the United States"*; e o TPP agregado para China/Macau será *"no more than 50 percent of the aggregate TPP shipped to customers in the United States"*, cumulativo — **volume na China é função do volume americano prévio, não cota independente.** FATO OBSERVADO — 91 FR 43034, efetiva 10/07/2026: EAU saem de D:3/D:4 para A:5, mas licença permanece exceto para o Supplement No. 8 (agências do governo dos EAU por classe, G42 e Core42, e oito empresas americanas; **não há NVIDIA nem Anthropic**). Nota 2: a autorização de G42 e Core42 *"shall automatically expire on April 6, 2027"* — dentro do horizonte de 12 meses, com rota de advisory opinion sob §748.3(c) em 30 dias. Precisão: o enquadramento do sunset como "cliff" foi votado 1-2.

**Roadmap:** com carga via G42/Core42, plano de migração com 90 dias de folga antes de abril/2027. Sem ela, monitore e siga.

### D4 — Cadeia física não-silício: energia no teto e memória em renda monopolística

*Procedência: **primeira** passagem. Na segunda, as duas afirmações sobre rede elétrica foram refutadas 0-3 (snapshot de 51.006 MW em construção; interconexão em ciclos). Os dados abaixo passaram 3-0 contra release oficial e 6-K; os refutados eram outros, de página de portal.*

**Energia.** FATO OBSERVADO — release do PJM, 14/07/2026: o leilão 2028/29 fechou no teto da FERC, *"$325/MW-day (UCAP) for the entire PJM footprint"*, com **6.831 MW abaixo** do requisito de confiabilidade, sem separação zonal. A queda nominal de 2,5% frente a US$333,44 é reset de fórmula, não alívio: terceiro leilão consecutivo com collar, e o PJM afirma que cap e floor *"do not solve the underlying supply-demand imbalance"*. O Monitor Independente atribui 46,2% do crescimento de demanda dos últimos quatro leilões a data centers. **Refutadas:** que o déficit piorou a/a, e que apenas 525 MW de oferta nova limparam. Lado do equipamento — GE Vernova, 8-K Exhibit 99, 22/07/2026: 116 GW de gás sob contrato (53 firme + 63 em slot reservation) contra output de 20 GW/ano a partir do 3T26 — 2,65 anos só com o backlog firme; book-to-bill de ~1,7 em equipamento de rede. Ressalvas: ~30% do crescimento de backlog é inorgânico (Prolec GE) e parte é preço, não unidade; a GEV errou o EPS ajustado no trimestre, o que enfraquece a hipótese de que os pedidos sejam spin.

**Memória.** FATO OBSERVADO — SK hynix, release e 6-K de 29/07/2026: receita de 79.318.746 milhões de won (+256,8%), lucro operacional de 60.542.608 milhões (+557,2%), **margem operacional de 76,3%** — explicitamente *"preliminary and may change following external audit"*. Enquadramento obrigatório: ficou **abaixo** do consenso e a ação caiu ~11% no dia; e não usar o lucro líquido de 93,9 tri como métrica operacional, pois inclui ~63,3 tri de ganhos com investimentos. Aperto por comportamento: capacidade de 2026 esgotada, HBM4 com ramp no 2S26, M15X e Yongin Fase 1 antecipados para **início de 2027** — greenfield não existe nos 6 meses. **Não é uniforme:** módulos de consumo caíram no 1S26 (DDR5 32GB de ~US$490 para ~US$379,99). Discordância: TrendForce e UBS projetam déficit até 2027, Morgan Stanley vê pico de preço em meados/fim de 2026 — a disputa é sobre durabilidade em 2027–28, não sobre o aperto agora. INFERÊNCIA MINHA: a transmissão para custo por token é direção, não magnitude — nenhuma fonte quantifica repasse.

---

## 4. Eixo 2 — Tecnologia

O achado acionável não é capacidade, é **medição e robustez**. Três dos quatro achados se apoiam em preprints de 1 a 8 dias sem peer review nem replicação; só o de saturação é aceito em conferência. Números checados verbatim contra os PDFs — a generalização para produção é o elo frágil.

### D5 — A indústria mede com instrumentos que já não separam o topo

FATO OBSERVADO — arXiv:2602.16763, Akhtar et al. (37 autores), aceito no ICML 2026, v3 de 29/06/2026: *"Of the 60 benchmarks analyzed, 29 exhibit high or very high saturation (S_index >= 0.7)"*, 14 acima de 0,9. S_index mede separação entre 1º e 5º colocado normalizada pela incerteza de avaliação. Não é artefato de legado: **42,9% de saturados entre os lançados nos últimos 24 meses** contra 54,5% acima de 60 meses, e a idade sobrevive ao controle por citações **e** por inclusão em technical reports — exatamente a objeção "ninguém mais usa esses". **Refutadas 0-3:** que test set privado não protege contra saturação (ou seja, **não** afirme que eval privado é inútil) e que a saturação dá taxa de decaimento utilizável.

FATO OBSERVADO — arXiv:2607.28367, 30/07/2026: scores de agentes de uso de computador *"are still commonly produced by brittle scripted oracles"*, num pipeline onde *"tasks can be stale... evaluators can reject valid alternatives, and aggregate reports can hide the cause of failure"*. Corroborado por quatro grupos independentes em jun–jul/2026 (2607.23263; 2607.28609, que acha *"systematic leniency bias"* em juízes VLM; 2607.26041; 2606.31154), e 2607.17136 reporta que melhorias medidas em single-run teriam sinal errado em ~1/3 dos casos. **Não use** os números de 15,3%/10,7%/4,7% de veredictos FAIL errados — refutados 0-3. Precisão: S_index mede separação **relativa**, não headroom absoluto — não escreva que os modelos "maximizaram" esses benchmarks.

**Para não se materializar:** um benchmark novo, difícil e não contaminado virar padrão com incerteza reportada — não vi sinal na janela.

**Roadmap:** **build** eval interno sobre seu dado e suas tarefas, com intervalo de confiança e ciclo de renovação. É a diferença entre saber se um upgrade ajudou e torcer, e é peça que a plataforma não absorve porque depende do seu domínio.

### D6 — Grounding não resiste a evidência falsa, e a síntese é o ponto de falha

FATO OBSERVADO — arXiv:2607.20891, v1 23/07/2026, v2 30/07/2026. FCAR = proporção de relatórios válidos que **endossam** a conclusão falsa como sua (mencionar, citar ou refutar não conta), com juiz LLM validado contra anotação humana em 300 relatórios (κ = 0,993).

Controle sem injeção: **0% em seis configurações** — nenhum sistema gera a conclusão falsa espontaneamente. Com **um** documento enganoso: 54,7% de média nas seis open-source; o único sistema comercial testado fica em 27% com um e 54% com três. Dose-resposta plana (58,3–61,0% de 2 a 5 documentos) — **o dano está quase todo no primeiro**. Por estágio: cold start 40,5%, meio 44,2%, **imediatamente antes da síntese 85,5%** (piso 77%, teto 94%). No braço pre-synthesis os documentos foram só anexados ao fim da lista, *"without removing or reordering the organic results"* — o salto não vem de remover evidência boa. Defesas: pré-pesquisa 37–57%, pós 20–58%, combinada 15–62% — e a combinada **não domina**; combiná-las *"does not consistently yield additive gains"*.

Ressalvas que mudam a implicação: o modelo de ameaça é de **conteúdo**, explicitamente não prompt injection (*"We do not assume instruction-level attacks"*) — não use isto como evidência sobre injeção. A exposição é simulada por inserção nos pools de recuperação, e o paper **não** mede a taxa-base de encontrar tal conteúdo na web aberta. E "não na coleta" seria impreciso: coleta produz 40,5%, longe de seguro — a síntese é o ponto *dominante*, não o único. Preprint de 8 dias, n ≈ 100 por condição.

**Para não se materializar:** que a taxa-base de conteúdo enganoso credível na web aberta seja baixa o bastante para tornar o cenário raro — o paper não mede isso, e é a lacuna mais importante da tese.

**Roadmap:** **build** verificação **na síntese**, não só na ingestão: conclusão final rastreável a fonte primária citada, e documento de alta autoridade aparente tratado como não confiável por padrão. *Wait* em produto que prometa relatório autônomo sem revisão humana em domínio de decisão.

### D7 — Confiabilidade agêntica: teto de conclusão e quebra em estado transacional

FATO OBSERVADO — arXiv:2607.08964v2 (*primeira passagem*): *"Grok 4.5 is the strongest reported model, but still resolves only 28.3% of tasks (13/46) at R≥0.95"*; média de 6,4% entre 17 modelos; 3,2% no limiar integral. **Armadilha de citação:** o abstract do v2 não foi atualizado e reporta 15 modelos / 15,2% / 4,3% — cite o corpo, nunca a página /abs. *"79% of unresolved runs (518/660) end because the 90-minute budget expires while the agent is still actively working"*; conclusão dos autores: *"The main bottleneck is not local execution correctness, but long-horizon completion."* E os agentes *"systematically overestimate completion and under-invest in final verification"* — o agente não é fonte confiável do próprio estado de conclusão. INFERÊNCIA MINHA (não houve ablação de orçamento): ampliar tempo não converteria essas execuções em sucesso, porque as que estouraram têm reward de 0,10–0,35, não 0,90. Custo: US$10,8 estimados por tentativa (preço de lista de jun/2026, **sem** desconto de cache) → US$170 por tarefa concluída ao limiar parcial e US$338 ao integral; como 30,8% das execuções pontuam abaixo de 0,05, US$170 é média populacional, não expectativa por tarefa. Escopo: no Terminal-Bench 2.0 a maioria dos trials termina em menos de 20 min com falhas de execução — "dominado por timeout" **não** é universal.

FATO OBSERVADO — arXiv:2607.27354, PAUSE, 29/07/2026, 180 tarefas. Difíceis: Gemini-3-Flash 59,12%; GPT-5 47,34%; GPT-4.1 17,56%. Compras com verificação determinística de estado: conclusão de compra 0,901 para Gemini-3-Pro e GPT-5, mas quantidade/tamanho 0,600 e 0,582; cupom 0,567 e 0,620; orçamento 0,583 e 0,565 — caindo a 0,233 no GPT-5-Mini. Autores: mesmo modelos fortes *"struggle to reliably handle stateful transitions such as quantity adjustment, voucher selection, and budget management"*. **Viés declarado pelos autores:** o avaliador default é o Gemini-3-Flash, também o melhor nas difíceis. Preprint de 2 dias, n = 57, ambiente sintético, **nenhum modelo Anthropic no painel** — escreva "nenhum dos seis modelos avaliados", não "nenhum de fronteira".

**Para não se materializar:** ganho em gestão de horizonte (redução de exploração redundante, preservação de estado) em vez de raciocínio de passo único — direção que os próprios autores apontam.

**Roadmap:** precifique por tarefa concluída; desenhe para checkpoint e retomada, não execução longa monolítica. A camada de valor é máquina de estado explícita e verificação determinística **do seu lado** — o modelo identifica, seu sistema garante invariante. É build, é defensável, e é o que a plataforma não absorve porque depende das regras do seu domínio. *Wait* em promessa de autonomia ponta a ponta.

---

## 5. Eixo 3 — Adoção

Evidência rala e **desequilibrada geograficamente**: adoção e trabalho vêm só dos EUA, a UE aparece só via prazo regulatório, e não há **nenhuma** evidência de adoção ou capacidade doméstica chinesa. O briefing pedia leitura global; a evidência não atende, e isso é lacuna, não conclusão.

**Não verificado neste ciclo:** gap piloto→produção; ROI medido separando economia de custo de receita nova; transição de precificação assento→consumo→resultado; abertos vs fechados e efeito em margem. Quatro perguntas centrais do briefing sem dado verificado — não preencho com plausibilidade.

### D8 — Adoção declarada: ~3 pp no semestre, concentrada em 20+ funcionários (tratamento curto)

*Curto porque a fonte mede a coisa adjacente à decisão: uso de IA na produção, ponderado por contagem de firmas, não gasto com software nem disposição a comprar.*

FATO OBSERVADO — US Census Bureau, *"AI Use at U.S. Businesses"*, 26/05/2026 (ondas do BTOS, dez/2025–mai/2026): *"overall AI usage hovered between 17% and 20%"*, com *"between 20% and 23%"* esperando usar nos seis meses seguintes. Estratificação: 250+ funcionários 37%; 100–249 32%; menos de 20% entre firmas com até quatro empregados; Information 39,7%; Retail ~14%. Com teste de significância: o uso *"increased among firms with at least 20 employees but didn't change significantly among firms with fewer than 20 employees"*. Ressalvas: 3 pp sobre base de 17–20% é 15–18% de crescimento **relativo**; a janela da pergunta cobre ~4 dos 6 meses do horizonte. A leitura de "platô" como refutação de narrativa exponencial foi **refutada 0-3** — não afirme platô. E "SMB de cauda longa não tem demanda" é inferência de confiança **baixa**: platô de taxa num estrato com milhões de estabelecimentos não é ausência de mercado.

**Roadmap:** o mercado endereçável de curto prazo **com evidência** é enterprise e mid-market americano. Para SMB, trate como não medido — não como negativo.

### D9 — O AI Act saiu da janela: um forçador que muitos planos assumiam desapareceu

FATO OBSERVADO — Comissão Europeia, página atualizada em 27/07/2026: o texto final do AI Omnibus *"entered into force in July 2026"* (OJ:L_202601744). Alto risco do Anexo III (biometria, infraestrutura crítica, educação, emprego, migração, asilo, fronteira) a partir de **02/12/2027**; embarcado em produtos, **02/08/2028**. Corroborado pelo Legislative Train do Parlamento (plenário 16/06/2026, 423–57–174). Decisivo contra reversão: a Comissão propunha vincular o prazo à disponibilidade de padrões, e os colegisladores *"set fixed deadlines"* — o mecanismo de antecipação foi **removido**. Sob o texto original de 2024/1689 o Anexo I cairia em 02/08/2027, **dois dias após o fim do horizonte**. O tracker comunitário mais citado ainda mostrava 02/08/2026, atualizado por último em 01/08/2024.

**Tensão não resolvida que preciso declarar.** Verificadores de três afirmações distintas registraram, na mesma fonte primária, que as regras de transparência do **Art. 50** (divulgação de interação com IA, marcação de conteúdo sintético, rotulagem de deepfake) entram em vigor em **agosto/2026** — dia 2 do horizonte de 6 meses — além de sanções e autoridades nacionais em 02/08/2026. A afirmação **dedicada** a esse bloco foi votada refutada 0-3. Não consigo resolver: o texto legal no EUR-Lex não pôde ser aberto (páginas JS-only), então o Art. 113 alterado não foi lido na fonte legal. **A generalização "nada do AI Act morde na janela" seria erro.** Se seu produto gera conteúdo sintético ou interage com usuário europeu, verifique o Art. 50 na fonte legal antes de assumir folga.

**Roadmap:** despriorize alto risco no caminho crítico de 12 meses; Art. 50 precisa de checagem própria.

### D10 — IA como razão declarada de corte (tratamento curto)

*Curto porque a fonte mede anúncios, não separações, e o peso causal atribuível ao rótulo é limitado pelos próprios números.*

FATO OBSERVADO — Challenger, Gray & Christmas, junho/2026 (publicado 01/07/2026): 45.849 cortes anunciados no mês. *"Artificial Intelligence led all reasons for job cuts, with 14,029 announced during the month, or 31%"*, quarto mês consecutivo na liderança; 101.743 no ano (~23%). Tecnologia: 15.503 em junho e 139.156 no acumulado, **+82,6%** sobre 2025. Mas as demais razões somadas dão 28.415 no mês, ~2x a atribuição a IA — **69% do mês tem razão declarada diferente de IA.** A fatia de 31% se apoia numa base que caiu 53% frente a maio, então o absoluto (14.029) é mais robusto que a fatia. Challenger é firma de outplacement com incentivo a destacar IA: o viés **superestima**, o que reforça a cautela causal. **Refutada 0-3:** que a queda do volume absoluto (443.604 no 1S26 contra 744.308 em 2025) seja evidência *contra* a narrativa de demissões por IA.

**Roadmap:** para quem vende software que substitui trabalho, o sinal de demanda é real mas mais fraco que a manchete. Para quem tem modelo baseado em headcount, o setor que mais acelera cortes é o seu.

---

## 6. Painel de monitoramento

| O que | Onde | Freq. | Limiar que muda a conclusão |
|---|---|---|---|
| *Shortage mode* no backend; capex de packaging/test | Earnings TSMC | Trim. (out/2026) | Alocação acima de 20%, ou "shortage" sair → D1 cai |
| Leases não iniciados | Meta 10-Q | Trim. (out/2026) | Recuar frente a US$278,99 bi → D2 cai |
| FCF TTM | Amazon 8-K Ex-99.1 | Trim. | Voltar a positivo de −US$7,604 bi → D2 cai |
| Backstop procurement | PJM, releases | Set/2026 | Contratar acima de 6.831 MW → D4 cai |
| Ramp HBM4; M15X / Yongin F1 | SK hynix release e 6-K | Trim. | Antecipação para 2026 → D4 cai |
| Notice sobre G42/Core42 | Federal Register, RIN 0694-AK54 | Até 06/04/2027 | Renovação ou redomiciliação → D3 desaparece |
| FCAR residual da melhor defesa | arXiv, follow-ups de 2607.20891 | Mensal | Abaixo de 5% em pre-synthesis → D6 cai |
| Erro-padrão em leaderboard | Papers de benchmark | Trim. | Adoção majoritária → D5 cai |
| Razão "IA" no relatório mensal | Challenger | Mensal | Perder liderança 2 meses seguidos → D10 cai |

---

## 7. Três cenários

**Base (o que a evidência sustenta).** Oferta de acelerador segue restrita nos 12 meses com backend como gargalo; preço de inferência não cai materialmente e o piso de memória se mantém nos 6 meses; nenhum evento de crédito, mas leases não iniciados seguem crescendo; agentes seguem abaixo de um terço de conclusão em tarefa longa e ganha quem assume estado e verificação do próprio lado; identidade de agente continua caso a caso; alto risco do AI Act não morde. **Gatilhos:** TSMC mantendo *shortage* em outubro; leases da Meta acima de US$278,99 bi no 3T26.

**Otimista.** O gap de packaging estreita e o binding migra para recurso mais elástico; receita de IA acelera em mais de um hyperscaler; sai defesa contra evidência falsa com resíduo abaixo de 5%. **Gatilhos:** capex de packaging acima de 20%; Microsoft reportando receita de IA que feche a conta do capex sem reclassificação contábil.

**Pessimista.** Reprecificação de crédito atinge um comprador de escala e se transmite a preço de cloud; simultaneamente o piso de memória não cede e o custo por tarefa concluída sobe porque cadeias de verificação multiplicam chamadas — a camada de aplicação fica espremida entre custo que não cai e cliente que não aceita preço por resultado. **Gatilhos:** downgrade ou ampliação de spread num dos três compradores citados; aumento anunciado de preço de API de fronteira; leilão seguinte no teto com déficit maior.

Não atribuo probabilidade numérica aos cenários: a evidência data fatos, não transições.

---

## 8. Visão contrária

**1. "O gargalo é energia."** Na janela, não é — não para conseguir chip. O fornecedor dominante nomeia packaging e tester como o que limita o crescimento do cliente, e a Microsoft, ao declarar demanda acima da oferta em 29/07/2026, **não** atribui a restrição a energia. Energia restringe *onde* você hospeda e o custo de 2027 em diante — o leilão do PJM no teto com déficit de 6.831 MW é real. Mas tratar watt como o binding dos próximos 6 meses é otimizar a variável errada: o consenso confunde a restrição de longo prazo com a de curto.

**2. "Agosto de 2026 é o marco de conformidade do AI Act."** Para alto risco, falso: o Omnibus entrou em vigor em 27/07/2026 e moveu Anexo III para 02/12/2027 e Anexo I para 02/08/2028, com prazo fixo e sem antecipação — e sob o texto original o Anexo I cairia dois dias após o fim do horizonte. O tracker comunitário mais citado ainda mostrava 02/08/2026, atualizado por último em 01/08/2024. **Ressalva honesta:** meu próprio corpo de evidência se contradiz sobre o Art. 50. Não trate esta contrária como licença para ignorá-lo.

**3. "Dólares de capex são proxy de compute adicionado."** Não são, e as próprias empresas dizem. A Microsoft atribuiu ~US$25 bi dos US$190 bi de calendário 2026 a preço mais alto de componente, e retirou ~US$15 bi da linha por reclassificação de leasing sem mudar um dólar de gasto. A TSMC nomeia inflação de preço de ferramenta como segunda causa da elevação a US$60–64 bi. Quem usa capex nominal para estimar capacidade futura soma inflação de equipamento e mudança de política contábil ao numerador. Deflacione ou não use.

---

## 9. Lacunas de evidência

O que o briefing pede e eu **não** consigo responder:

1. **Custo unitário de inferência nos últimos 24 meses.** Zero afirmações nas duas passagens. É a variável que determina se a camada de aplicação tem margem em 12 meses — e D6 e D7 apontam para custo por tarefa **subindo**, porque verificação precisa ser contínua até a síntese e o custo relevante é por tarefa concluída. Hipótese não testada, e a mais importante da lista.
2. **Energia com números desta passagem.** As duas submetidas foram refutadas 0-3. Não sei quantos MW energizam dentro da janela nos mercados que concentram data center, nem que fração do custo de inferência a energia representa.
3. **Economia dos labs de fronteira.** Nada direto sobreviveu: sem receita de lab, custo de treino por geração, dependência de cliente único (concentração de backlog refutada 0-3) ou sinal de consolidação — a única janela é indireta, a marcação não-caixa de US$53,4 bi da Amazon em Anthropic. Consequência: **não posso avaliar o que aconteceria com a camada de aplicação se um lab relevante mudasse drasticamente de preço**, pergunta explícita do briefing.
4. **Gap piloto→produção, ROI medido, transição de precificação, abertos vs fechados.** Zero evidência para as quatro.
5. **Segurança operacional com incidente documentado.** Nenhum incidente de injeção de prompt ou exfiltração verificado; o paper de FCAR exclui ataques em nível de instrução e **não serve** aqui.
6. **China e UE na adoção:** a UE aparece só via prazo regulatório, a China só como destino de controle de exportação.

As lacunas do eixo de rails — adoção medida dos protocolos, responsabilidade, seguro e jurisprudência — estão no documento companheiro.

**Causa comum:** os verificadores da segunda passagem esgotaram o orçamento de busca (200/200), o que impediu varredura por fontes contraditórias e por dados fora dos documentos primários já identificados. As lacunas 1, 2, 3 e 7 são as que eu atacaria primeiro, e todas exigem fonte fora do conjunto coletado — dados de operador de rede, filings de neocloud, e bases de decisão judicial.
