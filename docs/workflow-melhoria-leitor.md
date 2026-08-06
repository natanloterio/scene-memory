# Workflow melhoria-leitor — desenho (NÃO lançado)

Estado: **DESENHO para revisão**. Script em `.claude/workflows/melhoria-leitor.js`
— local, fora do controle de versão (ver `.gitignore`), então não vem no clone.
Nada roda até decisão explícita ("rode o workflow melhoria-leitor").

## Objetivo

Fechar o gap do pipeline **estrutural** (scene-query) contra o **leitor**
(scene-reader) nas 422 perguntas conversacionais, por ciclos de
diagnóstico → hipótese → implementação → re-eval pareado.

- Ponto de partida (rows de 26/07): estrutural obj_acc **13.7%** vs leitor
  **28.4%** — gap de ~15 pontos, n=422 pareado.
- **Meta em dois níveis** (decisão de 26/07 — meta ambiciosa):
  - *Marco 1:* obj_acc estrutural ≥ acc do leitor congelada (28.4%).
    Registrado quando cruzado, mas NÃO encerra o loop.
  - *Meta final:* obj_acc estrutural ≥ **teto auditado − 5 pontos**. O teto é
    medido no ciclo 1: falhas do modo `artefato` (gold ruim, limite do
    matcher) passam por um **auditor adversarial** que tenta refutar cada
    classificação — só falhas confirmadas id a id (com evidência citável de
    que nenhum mecanismo geral as resolveria) contam para o teto. Em dúvida,
    o auditor rejeita: teto superestimado é pior que meta apertada. A margem
    de 5 pontos é o efeito mínimo detectável do prereg-heldout (~4–5 pontos
    com n=422) — abaixo dela, "atingir a meta" seria indistinguível de ruído.
- **100% NÃO é meta:** o teto auditado é o análogo empírico do teto 0.96
  declarado no prereg-mh; a distância dele até 100% é propriedade do
  benchmark (labels, matcher lexical, retrieval top-5), não do sistema.

## Estatuto dos dados (a parte desconfortável, dita claramente)

O `lme_heldout_s` (422) **já foi gasto** pelos runs do prereg-heldout de
26/07 — os resultados estão em disco. A partir de agora ele é **dev set**:
tudo o que o loop produzir nele é **EXPLORATÓRIO** por definição.

Não existe conjunto de perguntas intocado no LongMemEval-S. Opções de
confirmação, a decidir ANTES de qualquer claim (não antes do loop):

1. **LME-M** (`eval/fetch_lme.py m`): mesmas 500 perguntas, palheiros ~500
   sessões. Confirma generalização de *retrieval/extração sob distratores*,
   NÃO de perguntas novas (perguntas contaminadas). Claim possível: "as
   melhorias sobrevivem a palheiros 5× maiores", nada mais.
2. **Benchmark novo** (ex.: outro dataset conversacional): única via para
   claim de generalização de perguntas. Custo: loader novo.
3. **mh_32k continua INTOCÁVEL** — é o held-out do prereg-mh, outro
   experimento. O loop não pode encostar nele.

## Desenho do loop (SEM teto de ciclos)

Decisão de 26/07: nenhum limite de número de ciclos. As paradas são meta
atingida, paciência (3 ciclos secos) ou orçamento — mais o backstop de 1000
agentes do próprio runtime. Cada ciclo:

1. **Diagnóstico** — 3 agentes paralelos classificam as falhas estruturais
   atuais por lente: `write-side` (fato ausente/partido na cena), `resolucao`
   (fato presente, seleção/resolução errou), `artefato` (gold/matcher —
   irrecuperável, vira teto). Com evidência citável por id; reutilizam
   `eval/classifica_falhas_leitor.py` como padrão de auditoria. No ciclo 1,
   o **auditor adversarial do teto** revisa o modo `artefato` e fixa a meta
   final (veredito salvo em `results/melhoria/teto_auditado.json`).
2. **Hipóteses** — 1 agente sintetiza até 3 correções *generalizáveis*,
   ranqueadas por falhas-explicadas ÷ risco, cada uma com **previsão
   registrada** dos ids que passariam a acertar (conferida depois — previsão
   falhada é evidência de overfit).
3. **Implementação** — 1 agente, UMA hipótese por ciclo, TDD, um commit na
   branch `feat/melhoria-leitor`. Testes quebrados ⇒ ciclo seco, sem commit.
4. **Avaliação em dois estágios** —
   - *Subset* (~falhas atuais + 60 controles determinísticos): barato.
     Recuperou < 4 falhas ou quebrou > 1 controle ⇒ rejeita sem run completo.
   - *Completo* (422): rows salvas, **bootstrap pareado 10k, aceite só com
     CI90 low > 0** no Δ contra o último estado aceito (reutiliza
     `paired_bootstrap` de `eval/analise_prereg_heldout.py`).
   - Rejeitada ⇒ `git reset --hard` (código sai, rows e registro ficam).

Todo ciclo — aceito ou rejeitado — escreve uma linha em
`results/melhoria/ciclos.jsonl` (hipótese, previsão, resultado). O garden of
forking paths fica visível, não escondido.

### Parada

- Meta final atingida (estrutural ≥ teto auditado − 5 pontos), ou
- 3 ciclos consecutivos sem aceite (paciência), ou
- orçamento de tokens abaixo da folga mínima.

Sem orçamento de turno definido, as únicas paradas reais são meta e
paciência — por isso a paciência é inegociável: é ela que impede o loop de
degenerar em tentativas decoradas quando as melhorias gerais secarem.

## Guardrails anti-overfit (herdados das lições do projeto)

- Proibido: regra/regex/alias calibrado em pergunta específica; expandir alias
  map com frases do dev; tabelas de keywords (ablação do walk já provou
  overfit); mudar matcher ou gold.
- Proibido tocar: `feat/multihop` (freeze), `mab_fact_mh_32k`,
  `docs/prereg-*.md`.
- Preferência forte por mudanças **pós-extração** (struct_norm, merge,
  seleção, resolução): determinísticas e preservam o cache. Mudar
  prompt/versão de extração invalida o cache das 422×top-5×2 passadas —
  re-extração de horas — e exige justificativa explícita.
- Leitor fica **congelado** como baseline: o goal compara contra as rows do
  leitor de 26/07, não contra um leitor re-rodado (write-side melhorado
  também melhoraria o leitor — comparação justa fica para a confirmação).

## Custo e duração (estimativas, não medidas)

- ~6 agentes/ciclo, sem teto de ciclos ⇒ o total depende de quando a
  paciência ou a meta dispararem. Um cenário plausível de 8–12 ciclos fica
  em ~50–75 agentes (bem acima da diretriz de 15 — decisão explícita do
  usuário em 26/07).
- Wall-clock dominado pelos evals Ollama (gemma4:12b), não pelos agentes:
  subset ~dezenas de minutos, run completo das 422 provavelmente 1–2 h por
  ciclo que chega ao estágio 2. Um lote de 8–12 ciclos pode levar mais de um
  dia de máquina.
- Pré-requisito: Ollama de pé com gemma4:12b disponível.

## Lote 2 (emendas de 27/07, após o lote 1 parar por paciência)

O lote 1 (run `wf_193b51e3-558`) rejeitou 3 hipóteses selection-side, todas
com a mesma assinatura: deslocamento do ponto de operação da abstenção do
seletor, não melhoria de seleção (conferência mecanística: 0/18 e 0/13 ids
previstos recuperados). Três correções entram no lote 2:

1. **Previsões persistidas** — a hipótese completa (com `falhas_previstas`)
   é salva em `results/melhoria/l2cN_hipotese.json` antes da implementação;
   no lote 1 só o título chegou ao avaliador e a conferência exata foi
   impossível.
2. **Gate calibrado por variância** — a Preparação re-roda o subset com
   código idêntico e mede os ids que flipam sozinhos
   (`results/melhoria/variancia_seletor.json`); recuperadas/quebradas contam
   só sobre ids estáveis. Motivo: `60036106` e `gpt4_70e84552_abs` quebraram
   em ciclos diferentes do lote 1 com mudanças não relacionadas.
3. **Hipóteses redirecionadas para write-side** — selection-side proibido
   neste lote (prompt do seletor, menu, pós-processamento do pick); foco em
   fazer o slot certo existir bem-formado (normalização determinística dos
   fatos cacheados, slot_key/canon, merge, dedup), consistente com o
   diagnóstico do duplo diamante e com a eliminação do lote 1.

O teto auditado (0.943) e a meta final (0.893) ficam FIXADOS do lote 1 —
re-auditar o teto a cada lote convidaria a afrouxá-lo.

> **RETRATADO em 2026-07-30.** As 34 perguntas da classe B foram retratadas: o
> teto cai para **0.863** e a meta final para **0.813** (ou 0.834/0.784 se as 12
> rubricas não-classificadas entrarem). O loop perseguiu 0.893 contra um teto
> real de 0.863 — **meta inatingível por construção** durante 16 ciclos. A regra
> de não re-auditar não se aplica aqui: esta retratação APERTA o teto. Ver
> `results/melhoria/teto_retratacao_2026-07-30.md`.

## Questões em aberto (decidir no lançamento)

1. Orçamento de tokens do turno (`+Nk`) — RECOMENDADO agora que não há teto
   de ciclos: sem ele, só meta e paciência param o loop.
2. Confirmação: LME-M, benchmark novo, ou aceitar rótulo exploratório.

(A renegociação da meta deixou de ser questão aberta: a meta final é
computada dentro do loop — teto auditado − 5 pontos, com piso no marco 1.)

## Lote 3 (27/07) — portão recalibrado e paciência ampliada

**O que aconteceu.** O l3c1 (salvage de spans gateado, o candidato dirigido)
foi rejeitado. O l3c2 — *reparo de complemento*: devolver ao VALOR do slot o
sintagma preposicional que a frase de origem carregava e a extração descartou —
foi reprovado no portão do estágio 1 por quebrar 4 controles estáveis, e depois
**aceito no estágio 2** por decisão explícita de promoção:

```
n=422  obj_acc_abs 0.23934 → 0.25592   delta +0.01659  CI90 [+0.00237, +0.03081]
recuperadas 11 (9 estáveis) / quebradas 4   previsão 8/8
robustez: CI90 low idêntico em 6 sementes; teste de sinais 11×4, p=0.0592 < α=0.10
```

É o primeiro aceite com conferência de previsão perfeita do loop inteiro, e
confirma a fronteira lida das duas rejeições anteriores: **corrigir o valor
dentro de um slot que o seletor já escolhe** funciona; **adicionar slot novo**
esperando que o seletor migre (l2c6, l3c1) não.

**Duas mudanças de protocolo, a partir do lote 4:**

1. **Portão do estágio 1** — a contagem absoluta de controles quebrados (`<=1`)
   saiu do critério de reprovação e virou diagnóstico. Reprova agora quem
   recupera menos de 4 falhas estáveis **ou** cujo CI90 pareado do subset cruza
   zero. Motivo: o `--workers 6` (commit `a369ff2`) fez o "subset" passar a ter
   418 das 422 rows e o run completo cair de ~1 h para ~40 s — a premissa de
   "amostra pequena e barata, filtre por proxy" caducou, e a própria estatística
   de aceite já está disponível no estágio 1. O l3c2 é o caso que expôs isso:
   razão 9:4 com CI90 já positivo, reprovado por proxy. Parte das quebras nem
   era regressão — 3 das 4 eram perda de crédito indevido da cláusula
   `pred ⊆ gold` do `obj_match` (`'$75'` creditado contra gold `'$0.75'`),
   pedágio medido como limitado a ~4 dos ~101 acertos. **O critério de aceite do
   estágio 2 não mudou:** bootstrap pareado 10k, CI90, aceite só com low > 0.
2. **Paciência 3 → 5 ciclos.** Com o portão mais permissivo o loop gasta ciclos
   em candidatos que antes morriam cedo, e o custo de máquina por ciclo caiu uma
   ordem de grandeza.

A rejeição do l3c2 no estágio 1 **fica registrada como está** em
`ciclos.jsonl` — o portão não foi afrouxado retroativamente. A promoção entrou
como linha própria (`l3c2_promocao`), com motivo e números.
