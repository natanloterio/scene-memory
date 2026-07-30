# Experimento do extrator — o prompt explica a maior parte, e a oração é a fronteira do span

Data: 2026-07-30. **EXPLORATÓRIO**: n=9, escolhidas por terem falhado antes.
Diagnóstico, não estimativa.

## Pergunta

Um extrator mais capaz preserva respostas que o `gemma4:12b` com o extrator
congelado (v4+a1) destrói na extração?

Previsão registrada **antes** de rodar (`prediction.json`): qwen3.5:27b recupera
≥4 das 9; falsificação em 0–1. Resultado: **7**.

## Desenho

Métrica primária deliberadamente **cega ao leitor**: *o gold sobrevive aos fatos
extraídos?* — `substring_match_relaxed` sobre a cena renderizada. Passar pelo
leitor mudaria extrator, representação e renderizador de uma vez, que é o
confound que este projeto já pagou caro para aprender (ver
`../real_benchmarks/AUDIT_2026-07-30.md`).

Conjunto-alvo: as 9 perguntas que o fix `a1` previu recuperar e não recuperou, e
onde o gold **não sobrevive** à extração v4+a1 — write-side puro. Uma décima
(`b759caee`) foi excluída na auditoria prévia: o gold não está no contexto top-5,
nenhum extrator resolveria, e contá-la atribuiria ao extrator uma falha de
retrieval.

O modelo **não** devolve offsets de caractere — devolve o trecho verbatim e nós
localizamos com `str.find`. Modelos erram offsets por poucos caracteres o tempo
todo e cada erro viraria uma rejeição espúria que parece alucinação na métrica.

## Resultado

| | v4+a1 (congelado) | gemma4:12b | qwen3.5:27b |
|---|---|---|---|
| | *prompt antigo* | *prompt novo* | *prompt novo* |
| **gold sobrevive /9** | **0** | **5** | **7** |
| só a tripla, sem qualifiers | — | 4 | 6 |
| **taxa de rejeição** | — | **51,6%** | **9,2%** |
| fatos/pergunta | ~67 | 60 | 157 |
| palavras/cena | 1877 | 718 | 1744 |
| compressão vs contexto cru (9858) | 5,3× | 13,7× | 5,7× |
| qualifiers extraídos | 0 | 133 | 365 |
| unidades truncadas /45 | — | **2** | 0 |

## Três leituras

### 1. O prompt explica 5 dos 7 ganhos

O `gemma4:12b` — o mesmo modelo do pipeline congelado — recupera **5 das 9 que
ele próprio destruía**, sem troca de modelo. Bastou pedir um `object` portador de
valor em vez do tópico, e qualifiers para os modificadores.

Com o prompt original, o qwen3.5:27b citava o span certo e jogava a resposta
fora: de `"Place cucumber slices on your eyes for 10-15 minutes"` extraía
`object="dark circles"`. Um modelo 2,2× maior reproduziu exatamente o defeito
que o `value_repair` existia para consertar. **Não era capacidade, era o alvo de
extração.**

**Consequência prática: portar o prompt para o extrator v4 é o próximo passo, e
não exige treinar nada.**

### 2. Capacidade não é ruído, mas é o segundo fator

Ganho líquido de 2, e não há sobreposição perfeita: o qwen resolve 3 que o gemma
não resolve (`51b23612`, `8aef76bc`, `eaca4986`); o gemma resolve 1 que o qwen
não (`8752c811`).

### 3. A taxa de rejeição discrimina — mas NÃO serve como alvo

> **Corrigido em 2026-07-30, depois de um experimento que refutou a recomendação
> original desta seção.** A versão anterior dizia "adotar taxa de rejeição como
> métrica padrão de extrator". Isso está errado como estava escrito, e o teste
> que a refutou está em `## Prompt v2` abaixo: uma mudança de prompt reduziu a
> rejeição de 51,6% para **20,4%** e a sobrevivência do gold caiu de 5/9 para
> **4/9**. Rejeição mede **alucinação**, não **utilidade**. Ela ordenou os dois
> modelos corretamente aqui porque o modelo melhor era melhor nos dois eixos ao
> mesmo tempo — coincidência, não propriedade da métrica.
>
> Uso correto: **guarda, não alvo.** Rejeição alta condena um extrator; rejeição
> baixa não o promove. Otimizar contra ela diretamente produz o que a v2
> produziu.

O poder discriminativo continua real e continua valendo:

**51,6% contra 9,2%.** O `gemma4:12b` inventa um `object` que não está na própria
citação em **metade** dos fatos que emite.

A métrica separou os dois extratores por um fator de 5,6× **sem usar um único
rótulo**, e os ordenou igual ao resultado final. É o sinal que a spec previu que
o grounding daria (§7: *"rejection rate becomes the first honest,
model-independent quality metric this project has had"*), agora demonstrado —
e é utilizável exatamente onde o benchmark não é, já que
`AUDIT_2026-07-30.md` §5 mostra que ele sub-reporta ~34% dos erros.

Nota sobre a compressão: o gemma comprime mais (718 vs 1744 palavras) porque
extrai menos e erra mais, não por eficiência. Comparar tamanho de cena entre
extratores de qualidade diferente não diz nada sozinho.

## Prompt v2 e v3 — a fronteira do span, medida

Depois do controle, três variantes de prompt no **mesmo** `gemma4:12b`, mudando
só a constante `SYSTEM`:

| | gold/9 | palavras | rejeição | quals | **gold/1k palavras** |
|---|---|---|---|---|---|
| v4+a1 congelado | 0 | 1877 | — | 0 | 0,00 |
| prompt v1 (span longo) | 5 | 718 | 51,6% | 133 | 6,96 |
| prompt v2 (span mínimo) | 4 | 673 | 20,4% | 68 | 5,94 |
| **prompt v3 (a oração)** | **5** | **583** | 32,3% | **161** | **8,57** |
| qwen3.5:27b, prompt v1 | 7 | 1744 | 9,2% | 365 | 4,01 |

> **Truncagem nesta tabela, omitida na primeira versão.** Unidades cortadas por
> orçamento: v1 **2**, v2 **1**, v3 **1**, qwen **0**. A coluna existia na tabela
> anterior e eu não a repeti aqui, o que escondeu que três das quatro linhas
> tinham medição parcial. `num_predict` passou de 8192 para 16384 e entrou na
> chave do cache — antes ele era o único parâmetro capaz de mudar a saída que
> ficava de fora da invalidação, então subir o orçamento releria em silêncio
> exatamente os arquivos cortados. **Os números acima serão re-medidos; até lá,
> tratar as três linhas do gemma4 como provisórias.**

**v2 refutou a métrica de rejeição como alvo** (seção 3): rejeição 2,5× melhor,
resultado pior. O mecanismo está nos qualifiers — 133 → 68. Exigir o menor
trecho que contenha o `object` exclui do span justamente os modificadores, e um
qualifier só é aceito se aparecer no span. A regra que limpou a rejeição matou a
informação onde a resposta costuma morar.

**v3 confirmou que a fronteira do span é a oração.** Mesma acurácia com 19%
menos palavras e MAIS qualifiers que a v1. É a mesma fronteira que
`scene/value_repair.py` já tinha encontrado empiricamente — *"a oração que
contém o objeto"* — com a diferença de onde se aplica: o v4 extraía mal e
reconstruía a oração depois, inflando o `object` e destruindo a compressão; a v3
pede a oração na extração e mantém valor e modificadores separados. **Se isso
escalar, o `value_repair` deixa de precisar de conserto e passa a não precisar
existir.**

Dois detalhes que valem mais que o agregado:

- **A v3 resolve `2bf43736`, que o qwen3.5:27b não resolve.** Um 12B com o span
  certo achou o que um 27B com o span errado perdeu.
- **A v3 perde `8752c811`.** Eu escrevi aqui que era "caso de matcher e não de
  extração". **Retratado em 2026-07-30**, na fase de guardas do workflow
  `eficiencia-extrator`: o diagnóstico de matcher foi feito na run do **qwen**,
  que não truncou, e importado para a v3 sem verificar a extração dela. A v3
  produziu **2 fatos** de uma unidade de 15.867 chars nessa pergunta — saída
  cortada por orçamento. A atribuição pode até estar certa, mas não está
  estabelecida enquanto a medição estava contaminada. **A leitura "empate que
  favorece a v3" não se sustenta e sai daqui até a re-medição.**

**O dado que mais interessa à tese:** o `gold/1k palavras` do qwen é o **pior**
da tabela. Ele acerta mais comprando tokens. Numa métrica de eficiência — que é
o objetivo declarado do projeto — o 12B com bom prompt domina o 27B.

## O que este experimento NÃO estabelece

- **n=9, escolhidas por terem falhado.** Diagnóstico. Qualquer taxa aqui é
  enviesada por construção e não estima desempenho em população.
- **As 2 que ninguém resolve** (`2bf43736`, `8752c811` no qwen) têm gold longo.
  Pode ser perda de extração ou exigência do matcher por uma frase contígua —
  são problemas diferentes e não os separamos.
- **Nada foi medido end-to-end.** A métrica é write-side; se o leitor usa melhor
  ou pior uma cena com qualifiers, isto não diz.
- **A cena do qwen é 2,4× a do gemma.** Sob orçamento de tokens apertado o
  `recall()` escolheria o que mostrar, e essa seleção não foi avaliada.

## Bugs encontrados no caminho

**No repositório, real e ativo:** `scene_memory/reader/clients.py:34` só desliga
`think` para modelos cujo nome começa com `"gemma"`. Qualquer outro modelo de
raciocínio devolve **conteúdo vazio silenciosamente** — incluindo o `gpt-oss`,
que o comentário duas linhas acima cita como exemplo de modelo de raciocínio.
Custou ~40 min até o diagnóstico. Vale corrigir para uma checagem de
capacidade em vez de prefixo de nome.

**No experimento, três truncagens silenciosas, todas minhas**, cada uma fazendo
a medição refletir o meu limite em vez do objeto de estudo:

1. `UNIT_CHARS=4000` cortava **89%** das unidades (mediana 11.584 chars).
   Detectado porque a resposta de `2bf43736` está no char 7544.
2. `num_predict=2048` cortava o JSON de unidades longas; o `_parse` devolvia
   `[]` calado — **4 de 5 unidades davam zero fatos**, o que lia como falha do
   extrator e era falha de orçamento.
3. Cache compartilhado entre modelos faria o controle reler as extrações do
   tratamento e "reproduzi-las" exatamente. Isolado por modelo antes de rodar.

Com (1) e (2) ativos o resultado era 0/2. Depois de corrigidos, 7/9. **Os dois
primeiros números que reportei eram artefato meu, não do extrator.**

O `_parse` agora resgata objetos completos de um array cortado e devolve
`truncated` explicitamente: quem não vê essa flag não distingue "unidade sem
fatos" de "orçamento curto demais".

## Recomendação

1. **Portar o prompt novo para o extrator v4.** Recupera 5/9 com o modelo que já
   roda. Custo quase zero, nenhum treino.
2. **Adiar a destilação** até (1) estar medido em escala. Destilar do qwen daria
   um teacher de 9,2% de rejeição contra os 51,6% do aluno atual — a distância é
   real, mas vem depois.
3. **Usar taxa de rejeição como guarda, não como alvo.** Barata, sem rótulos,
   poder discriminativo demonstrado — e refutada como alvo pelo prompt v2, que
   a melhorou 2,5× enquanto piorava o resultado. Ver a correção na seção 3.

## Reproduzir

```bash
P=/home/loterio/anaconda3/bin/python3
$P results/extractor_experiment/run.py --limit=9 --model=ollama:qwen3.5:27b
$P results/extractor_experiment/run.py --limit=9 --model=ollama:gemma4:12b
```

Cache por modelo em `cache-<modelo>/`, resultados em `results-<modelo>.json`.
Re-rodar é barato; o cache sobrevive a interrupção.
