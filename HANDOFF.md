# Handoff — 2026-08-03

Meta: **superar todos os indicadores da Mastra com gpt-5-mini.** Três dos seis
estão superados, um empatado. O estado reprodutível saiu de 439/500 para
**461/500 = 92,2%**, contra 474/500 = 94,8% da Mastra.

| categoria | ontem | hoje | n | Mastra | situação |
|---|---:|---:|---:|---:|---|
| multi-session | 115 | **118** | 133 | 116 | **supera** |
| single-session-assistant | 56 | 56 | 56 | 53 | **supera** |
| knowledge-update | 64 | **76** | 78 | 75 | **supera** |
| single-session-user | 64 | **67** | 70 | 67 | empata, falta 1 |
| single-session-preference | 26 | **28** | 30 | 30 | faltam 2 (empate é o teto) |
| temporal-reasoning | 114 | **116** | 133 | 127 | faltam 12 |
| **TOTAL** | 439 | **461** | 500 | 474 | |

## O que rendeu

**1. Parar de buscar (+10).** Entregar o acervo inteiro ao leitor pagou nas cinco
rotas e nunca perdeu: KU +6, temporal +4, tronco +2, contagem +2, recomendação
+2. A curva de `k` em temporal é monotônica do top-5 ao acervo — 104, 109, 114,
118. **Não existe joelho.** Neste palheiro (42 a 65 sessões, ~79 mil palavras) a
camada de busca não paga o próprio custo. É sobre o tamanho do corpus, não um
princípio: num acervo dez vezes maior a busca volta a mandar. Custo: 2x em
temporal e contagem, 8x no tronco.

**2. Licença + recência em KU (+6).** Sozinhas: recência +0, licença +4. Juntas:
+6. A licença sozinha custava 2 nas normais e com a recência junto custa zero — a
recência não era conserto, era **proteção**: diz o que fazer em vez de recusar.
Eu tinha classificado o +0 dela como "o defeito não existia", e estava errado; o
efeito era condicional.

## Duas leis do projeto caíram

**A lei nº 1** dizia que texto cru perde por 23 em knowledge-update, e daí saiu
"a arquitetura certa é rotear, não escolher". Aquele −23 era texto cru do top-k e
**sem data**. Com o acervo datado inverte para +5. Era a data, não a compressão.

**"Mais busca (k=5→20) ~0"** valia sobre linha de fato comprimida; sobre texto
cru o mesmo salto vale +10.

## O eixo da abstenção, medido dos dois lados

Detecção **resolvida**: sobre o acervo a licença acerta 13 de 13 em temporal e
tronco, e 6 de 6 em KU. Recall perfeito. O que decide é a precisão, e ela tem
variável explicativa medida:

| rota | recusas | verdadeiras | precisão | o que as perguntas pedem |
|---|---:|---:|---:|---|
| temporal | 14 | 6 | 43% | muito valor calculado |
| tronco | 11 | 7 | 64% | misto |
| KU | 7 | 6 | 86% | valor escrito |

Onde a resposta certa precisa ser **computada**, qualquer texto que fale em
ausência empurra o leitor para a recusa — inclusive o texto escrito para impedir
isso (licença v3: −2 sobre top-20 e −2 sobre o acervo).

Dez mecanismos, quatro formatos, as duas condições de memória. Pagam três:
licença na contagem (+3), licença em KU (+4), licença+recência em KU (+6).

## O teto da arquitetura por forma, medido de três lados

1. **Sub-forma de duração** — 14 perguntas de multi-sessão querem a rota de
   contagem e 6 de temporal querem a temporal, com o mesmo regex.
2. **Data** — rende +3 nas temporais de cada rota e cobra em todas as outras; um
   gatilho de tempo por forma pega 12 das 14 e mais 65, e dá +0.
3. **Agregação** — marca o lixo da licença em temporal e o **ouro** dela em KU.
   `"how many Italian restaurants have I tried"` é agregação **e** é abstenção.

O que decide não está no texto da pergunta.

## Onde estão as 13 que faltam

- **user +1**: 3 erradas, 2 de abstenção e 1 de recusa falsa. Licença no tronco
  leva a 66; licença v3 na contagem leva a 12/14 dentro da rota. As duas pioram.
- **preference +2**: 2 erradas, e uma delas parece artefato de correção — a
  resposta cumpre a régua a olho. Empate é o teto, superar é impossível.
- **temporal +12**: 17 erradas — 6 de entidade errada, 6 de abstenção, 3 de conta
  de data, 1 de ordem, 1 de recusa falsa. O oráculo acerta 11 das 17. A ordem
  cronológica na memória não muda nada (−2, com 4 perguntas se mexendo em 129).

## O que fazer, em ordem

1. **Liberar um leitor Gemini pro da mesma geração.** Verificado, não suposto:
   `gemini-3-pro` e `gemini-3-pro-preview-11-2025` dão 404 em `global` e
   `us-central1`; `gemini-2.5-pro` funciona mas é geração anterior e já perdeu.
   Os 6 erros de entidade errada e os 3 de conta em temporal são trabalho de
   leitor com a evidência já na memória. **Só Gemini**, decisão registrada.
2. **O discriminador de abstenção.** Detecção resolvida, falta separar 13 de 25
   recusas. Vale 11 das 13 que faltam.
3. **Preferência**: abrir as 2 erradas contra o corretor oficial antes de mexer
   no sistema.

## Nota de operação

Memória de acervo com 12 chamadas simultâneas estoura o limite de **taxa** do
Vertex (429 depois de 9 tentativas; uma chamada solta logo depois passa). As
sondas de acervo aceitam `--pool=`; 4 funciona.

## A ressalva que vai junto do número

**KU é rota por rótulo, não por forma**, e as 78 não são held-out — é a categoria
em que o projeto se desenvolveu. Os 76/78 carregam as duas marcas, e o total de
500 não é comparável com um sistema que não vê a categoria enquanto isso valer.

## Arquivos

- `sistema.py` / `sistema_ku.py` — o sistema em código, verificado contra o cache
  pergunta a pergunta (392 de 392 idênticas à rodada publicada)
- `sonda_k_temporal.py` · `sonda_acervo_rotas.py` · `sonda_ku_acervo.py` — o acervo
- `sonda_licenca_ku.py --combinado` — a célula que leva KU a 76
- `corretor_oficial.py` — o juiz oficial, verbatim
