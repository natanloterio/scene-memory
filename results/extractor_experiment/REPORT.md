# Experimento do extrator — o prompt vale 0→5, e a métrica por token favorece o 12B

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

## Resultado — RE-MEDIDO em 2026-07-30 com `num_predict=16384`

> Os números da primeira versão desta seção tinham truncagem (`cut_total=4`) e
> **três conclusões que tirei deles estavam erradas** — ver `## Retratações`.
> A tabela abaixo tem `cut=0` nas quatro linhas.

| | v4+a1 congelado | gemma4 v1 | gemma4 v2 | gemma4 v3 | qwen3.5:27b |
|---|---|---|---|---|---|
| | *prompt antigo* | *span longo* | *span mínimo* | *a oração* | *span longo* |
| **gold sobrevive /9** | **0** | **5** | 3 | **5** | **8** |
| palavras/cena | 1877 | 660 | 780 | 656 | 1708 |
| taxa de rejeição | — | 53.4% | 17.6% | 37.0% | 8.1% |
| qualifiers | 0 | 131 | 82 | 144 | 372 |
| unidades truncadas /45 | — | 0 | 0 | 0 | 0 |
| **gold / 1k palavras** | 0,00 | **7.58** | 3.85 | **7.62** | 4.68 |

**O ganho real do experimento é 0 → 5, e é todo do prompt v1.** As variantes
seguintes não melhoraram: a v2 piorou (3/9) e a v3 empatou. A hipótese da
"fronteira da oração" **não se sustenta** como estava formulada — v1 e v3 são
indistinguíveis (660 vs 656 palavras,
7.58 vs 7.62 gold/1k).

Duas coisas sobrevivem, e são as que importam:

**A taxa de rejeição é guarda, não alvo — agora com margem maior.** A v2 tem a
melhor rejeição da tabela (17.6%) e o pior resultado (3/9). A relação inversa
ficou mais forte na medição limpa, não mais fraca.

**Numa métrica por token o 12B domina o 27B.** O qwen recupera 8/9 contra 5/9,
mas gasta 2.6× as palavras: 4.68 contra 7.58 gold/1k. Ele acerta
comprando tokens. Para o objetivo declarado — eficiência — o modelo do pipeline
congelado com um prompt melhor é a escolha certa.

## Retratações

Três afirmações que publiquei a partir da medição contaminada e que a
re-medição derrubou:

1. **"A v3 é 19% mais eficiente que a v1"** (583 vs 718 palavras). Limpo:
   656 vs 660. **Indistinguíveis.** A vantagem inteira era artefato de
   truncagem.
2. **"A v3 resolve `2bf43736`, que nem o qwen3.5:27b resolve."** Limpo: a v1
   também resolve, e o conjunto que só a v3 resolve é **vazio**. A manchete
   comparava contra uma v1 que tinha truncagem naquela pergunta.
3. **"A perda da v3 em `8752c811` pode ser caso de matcher."** Limpo: v1=Y,
   v3=n. É **perda real da v3**. Eu já havia retratado isto como "não
   estabelecido"; agora está estabelecido no sentido contrário.

O que as três têm em comum: cada uma comparava duas runs e eu verifiquei a
truncagem em uma só.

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
