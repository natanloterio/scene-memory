# Experimento do extrator — o prompt vale 0→5, e a métrica por token favorece o 12B

Data: 2026-07-30. **EXPLORATÓRIO**: n=9, escolhidas por terem falhado antes.
Diagnóstico, não estimativa.

## Pergunta

Um extrator mais capaz preserva respostas que o `gemma4:12b` com o extrator
congelado (v4+a1) destrói na extração?

Previsão registrada **antes** de rodar (`prediction.json`): qwen3.5:27b recupera
≥4 das 9; falsificação em 0–1. Resultado na métrica primária (cena renderizada,
com qualifiers): **8**. Na tripla nua, sem qualifiers: 7.

> Os dois números precisam do rótulo. Este parágrafo trazia um `7` solto ao lado
> de uma tabela que diz 8, e não dizia qual métrica era qual.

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
| **eficiência: (gold/9) ÷ mil palavras** | 0,00 | **0.84** | 0.43 | **0.85** | 0.52 |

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
2. **"A v3 resolve `2bf43736`, que nem o qwen3.5:27b resolve."** Limpo: v1, v3 e
   qwen resolvem todos. A manchete comparava contra uma v1 que tinha truncagem
   naquela pergunta.
   **Esta retratação também saiu errada na primeira escrita** e foi corrigida
   depois: eu disse que "o conjunto que só a v3 resolve é vazio". É
   `{5809eb10}`, e o que só a v1 resolve é `{8752c811}`. Errei duas vezes a
   mesma comparação — a primeira por truncagem, a segunda por conferir o
   agregado e não os ids.
3. **"A perda da v3 em `8752c811` pode ser caso de matcher."** Limpo: v1=Y,
   v3=n. É **perda real da v3**. Eu já havia retratado isto como "não
   estabelecido"; agora está estabelecido no sentido contrário.

O que as três têm em comum: cada uma comparava duas runs e eu verifiquei a
truncagem em uma só.

## Três leituras

> **Reescrito em 2026-07-30.** A prosa desta seção ficou com os números
> pré-retratação depois que eu corrigi só a tabela acima — a segunda execução da
> fase de guardas do workflow listou nove afirmações que contradiziam a tabela
> logo acima delas. Todos os números abaixo vêm dos quatro arquivos limpos.

### 1. O ganho é do prompt, e é 0 → 5

O `gemma4:12b` — o mesmo modelo do pipeline congelado — recupera **5 das 9 que
ele próprio destruía**, sem troca de modelo. Bastou pedir um `object` portador de
valor em vez do tópico, e qualifiers para os modificadores.

Com o prompt antigo, o `qwen3.5:27b` citava o trecho certo e jogava a resposta
fora: de `"Place cucumber slices on your eyes for 10-15 minutes"` extraía
`object="dark circles"`. Um modelo 2,2× maior reproduziu o defeito que o
`value_repair` existia para consertar. **Não era capacidade, era o alvo de
extração.**

**As variantes seguintes não entregaram nada.** A v2 (span mínimo) piorou para
3/9; a v3 (a oração) empatou em 5/9 com praticamente as mesmas palavras
(656 vs 660). A hipótese da "fronteira da oração" **não se sustenta**.

Nuance que a agregação esconde: o empate v1↔v3 tem uma **troca 1-por-1** por
baixo — só a v3 resolve `5809eb10`, só a v1 resolve `8752c811`, e as outras 4
coincidem. Não são a mesma extração, apenas o mesmo total.

### 2. Capacidade ajuda, mas custa tokens

O `qwen3.5:27b` chega a 8/9 contra 5/9 — ganho de 3. Os ids que só ele
resolve: `51b23612`, `5809eb10`, `8aef76bc`, `eaca4986`. O gemma resolve `8752c811`, que ele não resolve.

Mas gasta **2.6× as palavras** (1708 vs 660). Na métrica de eficiência
o 12B domina: 0.84 contra 0.52 (gold por mil palavras de cena).
**Ele acerta comprando tokens.**

### 3. A taxa de rejeição discrimina — mas NÃO serve como alvo

A v2 tem a **melhor** rejeição da tabela (17.6%) e o **pior** resultado
(3/9). A relação inversa ficou mais forte na medição limpa, não mais fraca.
Rejeição mede **alucinação**, não **utilidade**.

**Uso correto: guarda, não alvo.** Rejeição alta condena um extrator; rejeição
baixa não o promove. Ela ordenou gemma e qwen corretamente (53.4% vs
8.1%) porque ali o modelo melhor era melhor nos dois eixos ao mesmo
tempo — coincidência, não propriedade da métrica.

O poder discriminativo continua real, e é utilizável exatamente onde o benchmark
não é: `AUDIT_2026-07-30.md` §5 mostra que ele sub-reporta ~34% dos erros.

## O que este experimento NÃO estabelece

- **n=9, escolhidas por terem falhado.** Diagnóstico. Qualquer taxa aqui é
  enviesada por construção e não estima desempenho em população.
- **Nenhum arm sozinho resolve as 9.** O qwen chega mais perto e erra só
  `8752c811`. Não sabemos se 9/9 é alcançável por um extrator só.

  > **Retratação #4.** Esta linha dizia "as 2 que ninguém resolve
  > (`2bf43736`, `8752c811`)". É falsa nos dois ids: `2bf43736` é resolvida por
  > v1, v3 e qwen; `8752c811` por v1 e v2. **Zero perguntas ficam sem nenhum arm.**
  > Era número da medição contaminada sobrevivendo numa seção que eu não reescrevi
  > quando reescrevi as outras. Mesma família das outras três: comparei arms sem
  > olhar id por id. `comparar.py` agora imprime esse conjunto a cada execução,
  > para a afirmação não depender de eu conferir na hora certa.

- **`8752c811` é resolvida pelos dois arms de span mais FROUXO** (v1 e v2) e
  perdida pelos dois mais apertados (v3 e qwen). Compatível com o matcher premiar
  uma frase contígua longa, mas com n=1 é **hipótese, não achado**.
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
   um teacher de 8,1% de rejeição contra os 53,4% do aluno atual — a distância é
   real, mas vem depois, e o qwen perde na métrica de eficiência (0,52 contra
   0,84).
3. **Usar taxa de rejeição como guarda, não como alvo.** Barata, sem rótulos,
   poder discriminativo demonstrado — e refutada como alvo pelo prompt v2, que
   a melhorou 3,0× (53,4% → 17,6%) enquanto piorava o resultado de 5/9 para 3/9.
   Ver a correção na seção 3.

## Reproduzir

```bash
P=/home/loterio/anaconda3/bin/python3
$P results/extractor_experiment/run.py --limit=9 --model=ollama:gemma4:12b --prompt=extract_qwen
$P results/extractor_experiment/run.py --limit=9 --model=ollama:gemma4:12b --prompt=extract_v3
```

Só a forma `--chave=valor` é aceita; qualquer outra coisa aborta. Antes, a forma
com espaço caía nos defaults em silêncio e **sobrescrevia o baseline**.

Cache em `cache-<prompt>.<hash do SYSTEM>-<modelo>/`, resultados em
`results-<prompt>-<modelo>.json`. O hash é do TEXTO do prompt: editar um
`extract_*.py` no lugar invalida o cache em vez de reusá-lo em silêncio.
