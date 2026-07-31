# Extratores no Vertex AI — o medidor escondia a diferença entre os modelos

Data: 2026-07-31. **COMPLETO**: três arms, 53 perguntas cada, `cut=0` em todos.

**A manchete, sob o objetivo de precisão (custo não é restrição):** nas 44
perguntas não enviesadas, o `gemini-2.5-pro` faz **40/44** contra 34/44 dos dois
modelos flash. Sob o `substring_match_relaxed` os três davam 33/32/31 e pareciam
empatados — **o instrumento comprimia uma diferença de seis perguntas em uma.**

Este documento contém três retratações de afirmações que eu mesmo publiquei
durante a sessão (#5, #6, #7). Todas têm a mesma origem: conclusão tirada de
dentro do ruído do medidor.

## Por que

O experimento até aqui tinha um teto (`qwen3.5:27b`, 8/9) que só era alcançado
gastando 2,6× os tokens. A pergunta era se um extrator de fronteira quebra esse
compromisso ou se ele é intrínseco à tarefa.

Projeto `pitaia-dev-502509`, ADC via `gcloud`. Três modelos acessíveis;
`gemini-3-pro-preview` devolve 404 para este projeto.

## Resultado nas 9 alvo — completo, `cut=0`

Mesmo prompt (`extract_qwen`, o v1) em todos os arms: o modelo é a única
variável. Métrica primária cega ao leitor, igual à do REPORT.md.

| arm | gold/9 | palavras/cena | rejeição | eficiência |
|---|---|---|---|---|
| v4+a1 congelado (determinístico) | **0** | 1877 | — | 0,00 |
| gemma4:12b v1 | 5 | 660 | 53,4% | 0,84 |
| gemma4:12b v3 | 5 | 656 | 37,0% | 0,85 |
| **gemini-3-flash-preview** | **6** | **456** | 31,8% | **1,46** |
| qwen3.5:27b | 8 | 1708 | 8,1% | 0,52 |

**O `gemini-3-flash` é o primeiro arm a melhorar os dois eixos ao mesmo tempo**:
mais gold que o baseline *e* a cena mais enxuta da tabela. +72% de eficiência
sobre o melhor arm anterior. Todos os candidatos anteriores compravam acurácia
com tokens.

Isso desloca a recomendação #2 do REPORT.md: se houver destilação, o professor é
o 3-flash, não o qwen — o qwen chega a 8/9 gastando 3,7× as palavras, e destilar
dele ensinaria o hábito que a métrica penaliza.

Ids: o 3-flash resolve `2bf43736`, `3e321797`, `51b23612`, `8aef76bc`,
`d596882b`, `eaca4986`; perde `1d4da289`, `5809eb10`, `8752c811`. Não é "o gemma
com mais capacidade" — pega três que só o qwen pegava e perde duas que o gemma
pega. É outro perfil de extração.

## O resultado limpo: as 44 não enviesadas

**As 9 alvo estão DENTRO das 53, não ao lado.** Elas *são*, por definição, os ids
que o pipeline congelado perde (`baseline_12_alvo.ids_que_perdem`). Um arm que as
recupera sobe o total sem ter melhorado nada onde ninguém escolheu a dedo. A
única parte que estima alguma coisa são as **44 restantes**.

| arm | 9 alvo | 44 não enviesadas | total | palavras/cena | rejeição |
|---|---|---|---|---|---|
| gemini-3-flash-preview | 6/9 | 32/44 | 38/53 | **500** | 17,3% |
| gemini-2.5-flash | 6/9 | 31/44 | 37/53 | 2398 | 22,9% |
| **gemini-2.5-pro** | **8/9** | **33/44** | **41/53** | 1844 | 13,2% |

Pelo matcher os três parecem empatados nas 44 (33/32/31). **Não estão** — ver a
seção do juiz: sob um medidor melhor a diferença é 40 contra 34 e 34.

**Acurácia indistinguível, custo 4,8× menor.** Uma pergunta de diferença em 44 é
ruído; 500 contra 2398 palavras não é. O `2.5-flash` emitiu 9.462 fatos contra
2.611 — acerta o mesmo enchendo a cena.

O sinal que sustenta a métrica: a eficiência do 3-flash é **1,46 nas 9 viciadas e
1,46 nas 44 limpas**. Não se move quando o viés sai — mede o extrator, não o
conjunto. (A acurácia se move, como esperado: 67% contra 73%.)

## O medidor erra mais que a diferença entre os modelos

Classificando as 12 falhas do 3-flash nas 44 (nenhuma chamada de modelo — só o
cache e o texto-fonte):

| causa | n |
|---|---|
| corretas | 32 |
| **o `substring_match_relaxed` não enxerga** | **6** |
| falha real de extração | 4 |
| resposta não existe no texto | 2 |

As 6 têm o núcleo da resposta na cena e o matcher recusa: `GR-90`,
`Sugar Factory`, `Pilsner`, `1:10`, `Patagonia`, `blue scaly`. **Não é
retrieval** — a cobertura do gold é 36/44 com `k=5`, `k=20`, `k=50` e com a
conversa inteira. Aumentar contexto não recupera nada.

E ele erra para o outro lado também: parte o gold em `,` e `or` e aceita se UM
fragmento casar. `6ae235be` pede quatro processos de refino, a cena tem um, e o
matcher aprova. `cc539528` passa por ter casado a palavra `Python` solta.

### O juiz LLM (`juiz.py`) — medida ADICIONAL, reportada como PISO

Validado contra 22 casos de verdade adjudicada à mão: **20/22, e as duas
discordâncias são recusas indevidas**. Viés direcional ⇒ os números dele
subestimam. Reporte como limite inferior, nunca como acurácia.

| arm | matcher /44 | juiz /44 (piso) | pensamento/unid. |
|---|---|---|---|
| gemini-3-flash-preview | 32 | 34 | 0 |
| gemini-2.5-flash | 31 | 34 | 0 |
| **gemini-2.5-pro** | 33 | **40** | 7.563 |

**O medidor escondia uma diferença de seis perguntas.** Sob o
`substring_match_relaxed` os três dão 33/32/31 — indistinguíveis. Sob o juiz dão
40/34/34. O `2.5-pro` abre +6 sobre ambos os flash (89% contra 77%).

Nas cenas do `2.5-pro` o juiz aceita 7 que o matcher recusa e **derruba zero** —
nenhum falso positivo.

**Retratação #7.** Publiquei nesta sessão que "o modelo extrator não é a
alavanca", a partir dos dois flash empatados em 34/44. **Errado**: o `2.5-pro`
vale +6. Tirei uma conclusão arquitetural de dentro do ruído do instrumento —
o mesmo erro que este documento inteiro descreve, cometido enquanto eu o
descrevia.

Hipótese não testada: o `2.5-pro` é o único que **não deixa desligar o
raciocínio**. Os 7.563 tokens de pensamento por unidade que a seção de custo
trata como pedágio podem ser o que compra as 6 perguntas. Sob custo irrelevante
isso deixa de ser desvantagem, e o teste que falta é ligar raciocínio nos flash.

### A lacuna no grounding: `subject` e `relation` não são verificados

`extract_unit` valida `object ⊆ quote ⊆ fonte`, e `facts/grounding.py:validate`
faz o mesmo. **Nenhum dos dois checa `subject` ou `relation`** — e o `subject` é
quem diz de quem o fato fala. Um nome inventado ganha um predicado bem aterrado
e vira fato com aparência de autoridade na cena renderizada.

Medido: 1.448 sujeitos não-verbatim nos três arms. Quase tudo é **paráfrase
legítima** (`"user's sister"`, `'omelette cooking'`, `'the user and his
friend'`). Nomes próprios fabricados: **exatamente 1** — `SIAC_GEE` em
`6222b6eb`, com `quote` e `object` perfeitamente aterrados.

Custa uma pergunta (o 40/44 do `2.5-pro` vira 39/44), então **não muda o
ranking**. Mas a lacuna é do contrato, não do modelo, e um teste de substring
não a mede — só um critério de entidade a expõe.

O `substring_match_relaxed` **não foi alterado** — os guardrails proíbem, e todo
número publicado continua reproduzível. O juiz acrescenta uma coluna.

## O HÍBRIDO COM COTA — a melhor configuração medida

Fatos e texto bruto no mesmo orçamento, **com metade reservada para cada pool**.
Corpus completo, 44 não enviesadas, pelo juiz LLM:

| config | 300 palavras | 600 palavras |
|---|---|---|
| fatos puros | 26 | 28 |
| bruto (linha) | 26 | 31 |
| híbrido, pool único | 28 (matcher) | 28 (matcher) |
| **híbrido, cota 50/50** | **35** | **33** |

**A 300 palavras: 35/44 contra 26 de qualquer um isolado — nove perguntas**, bem
acima do erro de 6 do instrumento.

Dois achados que se encaixam:

**Fatos e linhas são COMPLEMENTARES, não substitutos.** O experimento inteiro os
tratou como candidatos rivais — qual extrator, qual desenho, extrair ou não.
Juntos valem mais que qualquer um sozinho.

**Pool único não funciona: o BM25 mata os fatos de fome.** Podendo escolher, ele
gasta **1 a 10%** do orçamento em fatos — linha de conversa é longa e casa muitos
termos da consulta, fato é terso (`sujeito relação: objeto`) e casa poucos. A
cota não é ajuste fino, é o que torna a combinação possível: sem reserva, a
representação densa nunca é escolhida. Medido como preferência revelada, não
inferido.

**E o matcher dava 28 para a mesma configuração** — subestimava o híbrido em
sete perguntas. Parar no `substring_match_relaxed` teria descartado a melhor
configuração da sessão como empate.

Ressalvas: n=44, o juiz é piso, um modelo extrator só. O efeito (+9) é grande
o bastante para sobreviver ao ruído do instrumento (6), mas a cota 50/50 não foi
otimizada — é o primeiro valor que testei.

## Corpus completo: 2.715 unidades, e a vantagem da extração ENCOLHE

Extração de TODAS as ~51 unidades por pergunta (não só o top-5): 2.715 unidades,
35.287 fatos, 1 bloqueio de conteúdo. O texto bruto passa a ter ~79 mil palavras
por pergunta — tamanho em que não comprimir deixa de ser opção.

| orçamento | 150 | 300 | 600 | 1200 | 2500 | 5000 | completo |
|---|---|---|---|---|---|---|---|
| bruto (linha) | 22 | 23 | 24 | 25 | 29 | 30 | 36 (78907p) |
| bruto (unidade) — RAG real | 3 | 6 | 14 | 28 | **36** | 36 | 36 |
| extração / 3-flash | 23 | 24 | **28** | **29** | 30 | 32 | 32 (4758p) |

Pelo juiz LLM nos pontos de cruzamento:

| | 300 | 600 | 1200 |
|---|---|---|---|
| bruto (linha) | 26 | **31** | **33** |
| bruto (unidade) | 4 | 16 | 33 |
| extração / 3-flash | 26 | 28 | 31 |

**Retratação #10.** Previ que a vantagem da extração CRESCERIA no corpus
completo, quando o retriever deixasse de entregar o contexto certo de bandeja.
**Encolheu.** No top-5 a extração ganhava do bruto-linha por 8 perguntas a 150
palavras (29 contra 21); no completo ganha por uma (23 contra 22), e pelo juiz
perde de 600 para cima. O motivo é simétrico e eu não tinha considerado: o pool
de FATOS também fica ruidoso (4758 palavras em vez de 500). A extração não ganha
imunidade à escala.

**O que sobrevive, e é a conclusão da sessão:**

- Contra um RAG realista (granularidade de unidade), a extração ganha de longe
  no aperto: **26 contra 4** a 300 palavras pelo juiz.
- Contra um recuperador linha a linha idealizado, **empata**. E esse baseline não
  é adversário qualquer: BM25 sobre cada linha da conversa já é extração com
  outro nome.
- Logo: **o que a memória precisa é granularidade abaixo do documento.** Obter
  isso extraindo fatos ou indexando linhas importa menos que ter.

A extração não compra precisão sobre indexação fina — ela empata. O que ela
adiciona por cima do empate é estrutura, proveniência e a mudança de um fato ao
longo dos turnos sendo inspecionável, e o dado diz que isso custa **zero** em
precisão. Não diz que compra.

## A CURVA DE ORÇAMENTO — a medição que faltava, e que inverte a conclusão

Todas as comparações anteriores mediram cada configuração **no tamanho que ela
por acaso produziu**. Isso só mostra que quem preserva mais texto acerta mais —
obvio, e o regime em que a extração não pode ajudar por construção. A pergunta
certa é quem acerta mais **no MESMO orçamento**.

`curva_orcamento.py`, 44 perguntas não enviesadas, cada lado usando a sua melhor
seleção (BM25 sobre as linhas da cena contra a pergunta; o bruto já chega
ordenado pelo retriever). Zero chamadas de modelo.

| orçamento (palavras) | 150 | 300 | 600 | 1200 | 2500 | 5000 | 10000 |
|---|---|---|---|---|---|---|---|
| texto bruto | 21 | 24 | 26 | 28 | 33 | 32 | **36** |
| **prompt novo / 3-flash** | **29** | **32** | **32** | 32 | 32 | 32 | 32 |
| prompt novo / 2.5-pro | 22 | 26 | 28 | 31 | 33 | 33 | 33 |
| prompt novo / 2.5-flash | 25 | 26 | 27 | 29 | 31 | 31 | 31 |
| v4+a1 congelado | 24 | 25 | 29 | 32 | 34 | 36 | **37** |

**A 150 palavras: extração 29/44, bruto 21/44** — oito perguntas, 38% melhor.
**300 palavras de fatos ≈ 2500 palavras de bruto** (32 contra 33): 8× de
compressão com a mesma precisão. O cruzamento fica entre 1200 e 2500.

**Retratação #9.** Concluí nesta sessão que "sob precisão com token irrelevante,
não extraia — o bruto faz 44/44". A conclusão vinha de medir cada configuração
no seu tamanho natural. Sob orçamento fixo a ordem se inverte, e é o orçamento
fixo que descreve memória dentro de um contexto de LLM.

Dois efeitos que o dado mostra e que eu não teria previsto:

- **O 3-flash satura em 32.** A cena inteira dele tem 500 palavras: de 600 para
  cima ele não usa o espaço que sobra. É um extrator sintonizado para o aperto —
  vence lá e depois empata desperdiçando orçamento.
- **O 2.5-pro, o mais preciso na cena completa, perde para o 3-flash em TODO
  orçamento até 1200.** Mais precisão por cena não é mais precisão por token.

## A curva de compressão — cada um no seu tamanho natural

Com o **modelo constante** (`gemini-3-flash` nos dois lados), medindo também o
texto bruto sem extração nenhuma:

| configuração | palavras/cena | matcher /44 | **juiz /44** | compressão |
|---|---|---|---|---|
| texto bruto, sem extrair | 8882 | 36 | **44** | 1× |
| v4+a1 congelado | 5953 | 37 | **43** | 1,5× |
| prompt novo, 2.5-pro | 1844 | 33 | 40 | 4,8× |
| prompt novo, 3-flash | 500 | 32 | 34 | 17,8× |

**Não é um ranking de extratores, é uma curva.** A precisão acompanha quanto
texto sobra, monotonicamente, e a eficiência é exatamente invertida.

O `v4+a1` "ganha" porque **quase não extrai**: preserva 67% das palavras do
bruto. Os 43/44 dele são o texto original com poda leve.

**Retratação #8.** Apresentei o resultado do v4 (37/44 contra 32/44 do prompt
novo, mesmo modelo) como "o desenho congelado com particionamento de string
vence a extração por LLM". Enganoso: os dois estão em pontos diferentes da curva
de compressão, e a diferença é quanto cada um joga fora — não a técnica.

Duas ressalvas que impedem de ler isto como "extração é inútil":

- **O teto está saturado.** O juiz dá 44/44 no bruto e é um piso; ele não
  distingue nada acima disso. Com n=44 este benchmark acabou nessa ponta.
- **O bruto só cabe porque o retrieval já acertou.** São 5 unidades de ~51. A
  extração existe para quando não se pode alimentar tudo, e esse caso não está
  sendo testado: o experimento entrega o top-5 e pergunta se extrair ajuda.
  Naturalmente não ajuda — o trabalho difícil já foi feito pelo retriever.

## Raciocínio ligado: +1 na estimativa, +2 no conjunto viciado

| arm | 9 alvo (viciadas) | 44 não enviesadas |
|---|---|---|
| gemini-2.5-flash | 6/9 → **7/9** | 31/44 → **32/44** |
| gemini-3-flash | 6/9 → **8/9** | não fechou |

Nas 9, raciocínio leva o 3-flash a 8/9 — o mesmo do `2.5-pro`, o que sugeriria
que o raciocínio explica a vantagem dele. **Mas as 9 são escolhidas por terem
falhado.** A única estimativa é o 2.5-flash nas 44: **+1 em 44**. A medição
fraca é a que vale.

O arm 3-flash nas 44 travou e foi morto: com `_HTTP_TIMEOUT_S=900` e timeout
retentável 8 vezes, o pior caso por unidade virou **2 horas pendurado** — troquei
"a run morre rápido" por "a run trava", a mesma forma do erro do backoff sem
teto, três horas depois.

## O baseline congelado NÃO é comparável — e isso retrata duas afirmações minhas

Os `36/53` do `prediction.json` foram escritos à mão em 2026-07-30 **sem
registrar retriever, top-k ou truncagem**, e nenhum script do repositório os
recalcula. Compará-los com um arm medido aqui confunde diferença de extrator com
diferença de arnês — exatamente o confound que a AUDIT §6 documenta (o default do
`--retriever` mudou de `grep` para `bm25` nesta branch).

**Retratação #5.** Publiquei que o 3-flash regride −4 nas 44 contra o congelado
(36/44 → 32/44). **Não está estabelecido**: o lado do congelado não é
reproduzível.

**Retratação #6.** Apresentei "o pipeline congelado faz 0/9" como prova de que
extração por LLM vence particionamento de string. É **circular**: as 9 são
*definidas* como os ids que ele perde. Ele tira 0 por construção, não por
medição. A tese pode continuar certa; este experimento não a demonstra.

Para fechar isso é preciso re-medir o extrator v4+a1 neste arnês — mesmo
retriever, mesmo top-k, mesma truncagem. Ele roda em Ollama, fora do escopo
desta sessão. **Pendência explícita, não número.**

O `run.py` deixou de imprimir "(baseline 36/53)" ao lado do resultado: foi essa
linha que produziu a manchete errada. Agora imprime a quebra 9-vs-44 e diz que o
baseline não é reproduzível.

## Custo, medido (não estimado)

`usage` é gravado por unidade desde 2026-07-31. Antes disso rodei um provedor
pago sem registrar consumo e fiquei com estimativa de memória no lugar de número.

| modelo | unidades | entrada | saída | pensamento | saída/unidade |
|---|---|---|---|---|---|
| gemini-3-flash-preview | 62 | 173.561 | 73.140 | 0 | 1.180 |
| gemini-2.5-flash | 18 | 52.636 | 89.685 | 0 | **4.983** |
| gemini-2.5-pro | 4 | 12.161 | 15.500 | **31.829** | 3.875 (+7.957 pensados) |

O `2.5-flash` gera 4,2× mais saída por unidade que o `3-flash` — coerente com as
295 triplas que emitiu numa única pergunta contra 46–68 do 3-flash.
O `2.5-pro` gasta **o dobro pensando do que respondendo**, e nenhum desses
tokens vira fato.

## Réguas diferentes — leia antes de comparar

- `gemini-2.5-pro` **recusa** `thinkingBudget=0` (mínimo 128). Ele NÃO está na
  mesma régua: os tokens de pensamento saem do mesmo orçamento de saída e o
  custo os inclui. Roda só com `--think`, e só nas 9.
- Os arms Vertex rodaram com `num_predict=32768` contra 16384 dos locais. Não
  invalida nada — nenhum truncou nos dois valores, e o 3-flash deu 6/9 idêntico
  em ambos — mas `comparar.py` sinaliza a diferença de propósito.

## Três defeitos de medição encontrados no caminho

**1. `_parse` marcava resposta COMPLETA como truncada.** O `3-flash` fechou um
array com `]]`; `find("[")` + `rindex("]")` engoliu o colchete extra e o
`json.loads` morreu com "Extra data", caindo no salvamento com
`truncated=True`. O `finishReason` dizia `STOP`. Custou descartar um arm inteiro
como contaminado e re-medi-lo no dobro do orçamento, sem nada errado com ele.
Corrigido com `raw_decode`, que lê o array e ignora o lixo posterior.
**Falso positivo de truncagem custa mais que verdadeiro**: o verdadeiro manda
re-medir algo que precisa, o falso manda jogar fora algo que estava certo.

**2. A taxa de rejeição estava medindo markdown, não alucinação.** De 38% a 74%
de TODAS as rejeições, em TODOS os arms, são citações que diferem da fonte
apenas por `**`. O modelo copia `Gochujang (Korean chili paste): ...` de uma
fonte que tem `**Gochujang** (Korean chili paste): ...`; o `str.find` falha e o
fato grounded é destruído e contado como invenção.

| arm | rejeição publicada | só-markdown | rejeição real |
|---|---|---|---|
| gemma4 v1 | 53,4% | 380 | **18,2%** |
| gemma4 v3 | 37,0% | 245 | **9,8%** |
| gemma4 v2 | 17,6% | 80 | **9,0%** |
| qwen3.5 | 8,1% | 47 | **5,0%** |

A distância gemma↔qwen é 3,6×, não os 6,6× que o REPORT.md usa para justificar
a destilação.

**Mas recuperar esses fatos NÃO ajuda.** `replay_markdown.py` re-aterra os
rejeitados ignorando marcadores, sem chamar modelo nenhum, e mede: a
sobrevivência do gold muda **zero** nos cinco arms (5/9→5/9, 8/9→8/9, 3/9→3/9,
5/9→5/9, 6/9→6/9) enquanto a cena incha 45% a 81% e a eficiência despenca
(0,84→0,46 no v1). Os 380 fatos destruídos não carregavam gold.
**É defeito de relato, não oportunidade** — e é a lição 1 do experimento
chegando por outra porta: melhorar a rejeição não melhora a utilidade.

**3. Paralelismo: retentativa é desperdício visível, não perda de vazão.**
O `run.py` era um laço serial escrito para o Ollama local, onde uma GPU
serializa de qualquer jeito. Numa API remota isso deixava 8 requisições de
latência na mesa por unidade. Fase 1 agora preenche o cache em paralelo (um
cliente POR THREAD: `last_finish_reason` e `last_usage` são estado de instância,
e um cliente compartilhado faria cada unidade gravar o `finishReason` e o custo
de outra).

Medido no `gemini-2.5-pro`, e o número desmente a leitura intuitiva:

| threads | vazão | retentativas 429 |
|---|---|---|
| 6 | 3 un/min | 40 / 25 unid. |
| 24 sem jitter | 13 un/min | 163 / 50 unid. |
| 24 com jitter + teto | 11–14 un/min | 85 / 50 unid. |

**Eu li o contador de 429 e baixei a concorrência sem olhar a vazão na mesma
linha do log.** Ela não tinha caído — tinha subido 4×. Reagi ao número que
confirmava a suspeita e ignorei o que a contradizia, com o instrumento que criei
justamente para não fazer isso.

Os dois consertos reais foram outros: **jitter** no backoff (sem ele, N threads
que levam 429 juntas dormem o mesmo tempo e voltam juntas, reproduzindo o pico) e
**teto de 45s por espera** (dobrar 8× a partir de 2s acumulava 510s por unidade —
troquei "a run morre" por "a run dorme 8 minutos", o mesmo defeito com outra
cara). Os flash sustentam 24 threads com ~1 retentativa em 199 unidades; a quota
é por modelo.

**4. O orçamento de saída não ficava gravado.** Duas runs em orçamentos
diferentes escreviam o mesmo `results-*.json` e ficavam indistinguíveis depois.
Agora `num_predict` e `unit_chars` vão em cada linha, e `comparar.py` avisa
quando arms limpos rodaram em orçamentos diferentes.

## Retratação #4 (no REPORT.md)

"As 2 que ninguém resolve (`2bf43736`, `8752c811`)" é **falsa nos dois ids**:
a primeira é resolvida por v1, v3, qwen e 3-flash; a segunda por v1 e v2.
**Nenhuma das 9 fica sem arm.** Era número da medição contaminada sobrevivendo
numa seção que não foi reescrita junto com as outras. `comparar.py` passa a
imprimir esse conjunto a cada execução para a afirmação não depender de eu
conferir na hora certa.

## O que isto NÃO estabelece

- **n=9, escolhidas por terem falhado.** Diagnóstico, nunca estimativa.
- **Nada foi medido end-to-end.** A métrica é write-side; se o leitor usa melhor
  ou pior uma cena mais enxuta, isto não diz.
- **`gemini-2.5-flash` e `gemini-2.5-pro` não fecharam.** Os números de custo
  deles são de 18 e 4 unidades.
- **Um extrator remoto não é o pipeline.** A métrica conta palavras de CENA
  (custo de leitura, pago a cada consulta) e não custo de extração (pago uma vez
  por conversa) — por isso o ganho é real na métrica, mas a decisão de produto
  precisa do custo dos dois lados.

## Reproduzir

```bash
P=/home/loterio/anaconda3/bin/python3
$P results/extractor_experiment/run.py --limit=9 --prompt=extract_qwen \
   --model=vertex:gemini-3-flash-preview --num-predict=32768
$P results/extractor_experiment/comparar.py        # matriz por id + truncagem
$P results/extractor_experiment/replay_markdown.py # grounding cego a marcadores
```

Requer `gcloud auth application-default login` (a política de sessão do
`pitaia.me` expira o ADC e a renovação é interativa).
