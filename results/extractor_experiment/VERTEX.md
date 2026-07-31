# Extratores no Vertex AI — o primeiro ganho de Pareto do experimento

Data: 2026-07-31. **EM ANDAMENTO**: as runs de 53 perguntas não fecharam.
Tudo abaixo que fala das **9 alvo** está completo e medido; o que fala das
**53 SSA** está marcado como parcial.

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

## Parcial nas 53 SSA — NÃO CITAR AINDA

`gemini-3-flash` e `gemini-2.5-flash` rodando; `gemini-2.5-pro` só nas 9.

**As 9 alvo estão DENTRO das 53, não ao lado.** Foram escolhidas por terem
falhado, então um "X/53" contra o baseline `36/53` do pipeline congelado
compararia um conjunto parcialmente escolhido a dedo com um que não foi. A parte
não enviesada são as **44 restantes**, e é ela que vale como confirmação.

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

**3. O orçamento de saída não ficava gravado.** Duas runs em orçamentos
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
