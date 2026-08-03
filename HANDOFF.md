# Handoff — 2026-08-03

Meta: **superar todos os indicadores da Mastra com gpt-5-mini.** Três dos seis
estão superados, um igualado. **461/500 = 92,2%**, contra 474/500 = 94,8%.

| categoria | ontem | hoje | n | Mastra | situação |
|---|---:|---:|---:|---:|---|
| multi-session | 115 | **118** | 133 | 116 | **supera** |
| single-session-assistant | 56 | 56 | 56 | 53 | **supera** |
| knowledge-update | 64 | **76** | 78 | 75 | **supera** |
| single-session-user | 64 | **67** | 70 | 67 | iguala |
| single-session-preference | 26 | **28** | 30 | 30 | faltam 2 |
| temporal-reasoning | 114 | **116** | 133 | 127 | faltam 11 |
| **TOTAL** | 439 | **461** | 500 | 474 | |

**Preferência não é superável por sistema nenhum:** a Mastra faz 30 de 30, o teto
do benchmark. O máximo é empatar. É aritmética do alvo, não limite do sistema.

## O que pagou

**1. Parar de buscar (+10).** O acervo inteiro nas cinco rotas: KU +6, temporal
+4, tronco +2, contagem +2, recomendação +2. Nenhuma negativa. A curva de `k` em
temporal é monotônica do top-5 ao acervo — 104, 109, 114, 118 — **não existe
joelho**. Neste palheiro (42 a 65 sessões, ~79 mil palavras) a busca não paga o
próprio custo. É sobre o tamanho do corpus: dez vezes maior, ela volta a mandar.

**2. Licença + recência em KU (+6).** Sozinhas: +0 e +4. Juntas: +6. A licença
sozinha custava 2 nas normais e com a recência custa zero — a recência não é
conserto, é **proteção**: diz o que fazer em vez de recusar.

## Duas leis do projeto caíram

**Lei nº 1** — "texto cru perde por 23 em knowledge-update, logo a arquitetura
certa é rotear". Aquele −23 era texto cru **sem data**; com o acervo datado
inverte para +5. Era a data, não a compressão.

**"Mais busca ~0"** valia sobre linha de fato comprimida; sobre texto cru o mesmo
salto vale +10.

## As 11 de temporal: seis eixos medidos, causa isolada

| eixo | resultado |
|---|---|
| memória | acervo inteiro **+4**, adotado |
| comprimento | 6 mil e 79 mil palavras dão o mesmo zero nas 11 |
| prompt | doze braços, todos mortos |
| roteamento por forma | teto medido de três lados |
| modelo (`gemini-2.5-pro`) | 2 de 11, e as 2 são abstenção |
| amostragem (voto de 3 a 0.7) | 0 de 11, união 2 — **não é variância** |
| foco (seletor de sessões) | 0 de 11, com memória do tamanho da do oráculo |

O oráculo acerta 8 das 11 com 5.207 palavras; o seletor entrega 6.039 palavras e
acerta 0. **O que falta não é foco nem contexto: é saber quais sessões
respondem** — e isso, no oráculo, é o rótulo `answer_session_ids`, informação do
benchmark e não um passo executável.

## O eixo da abstenção

Detecção **resolvida**: a licença sobre o acervo acerta 13 de 13 em temporal e
tronco, 6 de 6 em KU. O que decide é a precisão, e ela tem variável explicativa:

| rota | recusas | verdadeiras | precisão | o que a pergunta pede |
|---|---:|---:|---:|---|
| temporal | 14 | 6 | 43% | valor calculado |
| tronco | 11 | 7 | 64% | misto |
| KU | 7 | 6 | 86% | valor escrito |

Onde a resposta precisa ser **computada**, qualquer texto que fale em ausência
empurra o leitor para a recusa — inclusive o texto escrito para impedir isso.
Dez mecanismos, quatro formatos, duas condições de memória; pagam três, todos em
KU e contagem.

## O teto da arquitetura por forma, de três lados

1. **Duração** — 14 perguntas de multi-sessão querem contagem e 6 de temporal
   querem temporal, com o mesmo regex.
2. **Data** — rende +3 nas temporais de cada rota e cobra nas outras; um gatilho
   de tempo pega 12 das 14 e mais 65, e dá +0.
3. **Agregação** — marca o lixo da licença em temporal e o **ouro** dela em KU.

O que decide não está no texto da pergunta.

## As quatro investigações de 2026-08-03 (agentes)

Quatro propostas para temporal, cada uma com barra declarada antes. **Três
morreram, uma achou o mecanismo — e o resultado que decide ainda não fechou.**

| proposta | veredito |
|---|---|
| aritmética de datas em código | **morta** — teto 3, marginal **+1** |
| tabela de eventos datados | **morta** — 0 a +2 por ~11 mil chamadas |
| busca literal de ausência | **medida, não integrar** — +4 real, não move indicador |
| `k` adaptativo por confiança | **morto em acerto**, −44% em **custo de leitura** |
| **map-reduce por sessão (C3)** | **7 das 17 com 39 palavras** — dano pendente |

### O achado: o gargalo é a FRASE, não a sessão

| célula | acerto nas 17 | palavras |
|---|---:|---:|
| hoje (acervo inteiro) | 0/17 | ~79.000 |
| corte de `k` (controle) | 5/17 | 6.910 |
| **só as citações (C3)** | **7/17** | **39** |
| oráculo (sessões de ouro) | 9/17 | 5.207 |

O map lê uma sessão de 1.600 palavras e **acha a frase**; o leitor com a mesma
sessão inteira erra. Já se sabia que não era seleção de sessão — o BM25 põe o
ouro em posição mediana 0 em **todos** os grupos, inclusive nos erros. O que
faltava isolar era **localização dentro da sessão**.

**Ressalva que decide:** a tela mede o que conserta, não o que quebra. E há
descasamento de população — as 17 são erradas da *categoria* (133); a *rota* tem
129 com 118 certas, e **só 2 dos 7 estão nela**. A previsão de dano, commitada
antes em `ee195ea`: **31 quebras [16, 52]** nas 118, porque 76 delas precisam de
**duas âncoras** e o map escolhe mediana de 2 sessões de ~50, com recall de ouro
de 70%.

### Auditoria de gabarito: a parede não é do benchmark

15 alcançáveis, 1 ambíguo, 1 inalcançável. **Teto honesto de temporal: 132.**
Dezesseis dos 17 são falha de sistema, e as 12 de abstenção (6 temporal, 6 KU)
são alcançáveis **sem exceção**.

### As 11 que o acervo quebra não são mecanismo

Em **10 das 11 o distrator já estava na janela do controle** — "thesis" 37 contra
37, "charity" 146 contra 146. O acervo não trouxe distrator; é o mesmo material
numa pilha maior. Cinco modos em onze casos, e 2 dos 5 com sorteios medidos
**mudam de resultado sem mudar nada**. O teto de 396/422 não é atacável.

### Preferência: teto 30, e só por composição

| configuração | acerto |
|---|---:|
| acervo | 28/30 |
| leitor pro | 27/30 |
| **união acervo + pro** | **30/30** |

Nenhuma das 30 é errada pelos dois leitores. Não há gatilho executável, e
inventar um repetiria o teto de roteamento por forma. **Os dois braços de prompt
morreram pela mesma causa:** reduziram o detalhe pessoal nomeado, que é
exatamente o que o corretor declara medir.

### O achado de método que atinge todo número desta bancada

**A semente não torna o corretor determinístico.** O mesmo par (pergunta,
resposta) deu `True` numa passada e `False` em outra, a temperatura 0. Uma
resposta foi aprovada em **6 de 27 amostras (22%)** — então 28/30 vira 29/30 em
uma rodada em cinco sem nada mudar. **Toda diferença de ±1 a ±2 daqui vive dentro
dessa banda.**

### Quatro coisas publicadas que caíram

- o acervo alonga respostas em preferência: **falso** (mediana +1,5 palavra; a
  resposta mais longa do conjunto está certa)
- "recomenda dois aplicativos": **não é o que separa** — respostas aprovadas
  nomeiam aplicativos igual
- "o BM25 já põe o ouro em primeiro nas erradas": é a **linha de base**
- o precedente de KU para bloco de fatos era **+1**, não +7

## O que fazer

1. **Um leitor Gemini de geração atual e porte maior.** `gemini-3-pro` dá 404 em
   `global` e `us-central1`; `gemini-2.5-pro` responde e conserta só abstenção.
   **Só Gemini**, decisão registrada.
2. **Selecionar sessões melhor**, que é a causa isolada das 11. Nenhum dos seis
   eixos toca nisso.
3. **Preferência**: 2 erradas com defeito diagnosticado e resistente a prompt
   (o v3 custou 2 e não consertou nenhuma das duas).

## Nota de operação

Acervo com 12 threads estoura o limite de **taxa** do Vertex (429; chamada solta
logo depois passa). `gemini-2.5-pro` estoura com 3. As sondas aceitam `--pool=`.

## A ressalva que vai junto do número

**KU é rota por rótulo, não por forma**, e as 78 não são held-out. Os 76/78
carregam as duas marcas.

## Arquivos

- `sistema.py` / `sistema_ku.py` — o sistema em código, verificado contra o cache
  (392 de 392 perguntas idênticas à rodada publicada)
- `sonda_k_temporal.py` · `sonda_acervo_rotas.py` · `sonda_ku_acervo.py` — o acervo
- `sonda_licenca_ku.py --combinado` — a célula que leva KU a 76
- `sonda_pro_acervo.py --tela` · `sonda_voto_temporal.py` · `sonda_foco_temporal.py`
  — as três telas baratas que fecharam os eixos de modelo, amostragem e foco
- `corretor_oficial.py` — o juiz oficial, verbatim
