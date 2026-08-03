# Por que os dois indicadores ficaram atrás da Mastra

Investigação sobre os dois indicadores que o sistema não superou, com os erros
abertos um a um. Dados em `results/extractor_experiment/resultados_diagnostico_deficit.json`.

Critério: corretor oficial do LongMemEval. Sistema em 460/500 = 92,0%.

## temporal-reasoning — 116/133, o alvo é 127

As 17 erradas, classificadas pelo que a resposta fez:

| tipo | n | o que é |
|---|---:|---|
| **abstenção** | 6 | a resposta certa é "você nunca me contou isso" — e acertamos **zero** |
| **item errado** | 6 | escolheu a companhia aérea errada, a bicicleta errada, a ordem errada |
| **recusa falsa** | 3 | disse "not mentioned" com a resposta na memória |
| **conta de tempo** | 2 | errou a aritmética de datas |

### O que domina: a maquinaria de recusa, nas duas direções

**Abstenção, 0 de 6.** Exemplo: *"Quando reservei o Airbnb em Sacramento?"* — o
usuário nunca reservou nenhum. O sistema responde uma data.

**Recusa falsa, 3.** Exemplo: *"Quantos dias levei para terminar 'The
Nightingale'?"* (gabarito 21) → **"not mentioned"**, com a evidência na memória.

Somadas, **9 dos 17 erros**. É a causa isolada mais forte, e ela puxa para os
dois lados: o sistema não recusa quando deve e recusa quando não deve.

### Por que não foi consertado

A **detecção está resolvida**: com o acervo inteiro, a licença de abstenção
acerta 13 de 13 nas rotas temporal e tronco, e 6 de 6 em KU. O que falha é a
precisão.

| rota | recusas | verdadeiras | precisão | o que a pergunta pede |
|---|---:|---:|---:|---|
| temporal | 14 | 6 | 43% | valor **calculado** |
| tronco | 11 | 7 | 64% | misto |
| knowledge-update | 7 | 6 | 86% | valor **escrito** |

Em temporal a maioria das perguntas pede um número que **não está escrito em
lugar nenhum** — dias entre duas datas, semanas de duração. O leitor lê "os fatos
não contêm o que a pergunta pede" como "o número não está escrito" e recusa.
Ligar a licença lá compra 6 e custa 9.

Onde a pergunta pede um valor escrito, a mesma licença tem 86% de precisão e
rendeu **+6** (knowledge-update).

Dez mecanismos foram medidos neste eixo; três pagam, e os três estão em rotas de
valor escrito.

### O par que fecha a ideia do gatilho

As 14 recusas que a licença faz em temporal — 6 certas e 8 falsas — contêm este
par:

| | pergunta |
|---|---|
| **abstenção** | *Which project did I start first, the Ferrari model or the **Porsche 991 Turbo S** model?* |
| **normal** | *Which show did I start watching first, **The Crown** or **Game of Thrones**?* |

Mesma forma, palavra por palavra: *qual X eu comecei primeiro, A ou B?*. Na
primeira o Porsche nunca foi mencionado e recusar é a resposta certa; na segunda
as duas séries estão lá e recusar é erro.

**Nenhum regex separa as duas**, porque a diferença não está na pergunta — está
no acervo. É a quarta demonstração independente do mesmo fato nesta bancada
(as outras: sub-forma de duração, data, agregação), e é a mais limpa.

### Os 8 restantes

Seis de item errado e dois de aritmética. Sobre eles, seis eixos foram medidos —
memória, comprimento de contexto, prompt, roteamento, modelo e amostragem — e
nenhum os move. O oráculo acerta a maioria, e a diferença entre o oráculo e o
sistema é **saber quais sessões respondem**, que no oráculo é o rótulo
`answer_session_ids`: informação do benchmark, não um passo executável.

### O teto aritmético

Mesmo com abstenção perfeita e zero recusa falsa, temporal chegaria a ~125.
O alvo é 127, e superar exige 128.

## single-session-preference — 28/30, o alvo é 30

**Superar é impossível.** A Mastra faz 30 de 30, que é o teto do benchmark.
O máximo disponível para qualquer sistema é empatar.

As duas erradas:

**1. Contradiz a preferência declarada.** *"Que atividades posso fazer à noite?"*
A régua pede coisas relaxantes antes das 21h30 e diz que o usuário **não quer
celular nem TV**. A resposta abre com "evitando telas e redes sociais" e na
frase seguinte recomenda dois aplicativos.

**2. Assunto errado.** *"Pode recomendar publicações ou conferências recentes?"*
A régua pede IA em saúde, deep learning para imagem médica. A resposta lista
NeurIPS, CVPR, ICML, a patente do usuário, o projeto Rover, conferências de
miniaturas pintadas e workshops de fotografia — muito detalhe pessoal, nenhum do
assunto certo.

### Um dos dois é efeito colateral do maior ganho da sessão

O erro 1 **estava certo** na configuração de top-5 e quebrou quando a memória
passou a ser o acervo inteiro. E as duas respostas erradas são mais longas que a
mediana das certas: 105 e 113 palavras contra 90.

Mais material na mesa → resposta mais longa → mais chance de incluir aquilo que
o usuário disse que evita, ou um detalhe do assunto errado.

O acervo rendeu +2 líquidos em preferência (26 → 28, três viraram e uma quebrou).
A que quebrou é metade do que falta.

### O que já foi tentado aqui

| braço | resultado |
|---|---:|
| prompt de recomendação v3 (escolher detalhes + conferir o que evitar) | −2, e não consertou nenhuma das duas |
| leitor `gemini-2.5-pro` sobre o acervo | −1 (duas viraram, três quebraram) |

## Auditoria de gabarito: a parede não é do benchmark

Levantei a hipótese de que parte da distância para a concorrência fosse qualidade
de gabarito — se o gabarito não fecha com o acervo, nenhum sistema acerta, e a
Mastra bateria na mesma parede. Foi auditado, com citação obrigatória, e **não se
sustenta**.

| balde | n |
|---|---:|
| alcançável | 15 |
| ambíguo | 1 |
| inalcançável | 1 |

**Teto honesto de temporal: 132, não 133.** O alvo é 127 e superar exige 128 —
folga de 4 sobre o teto auditado. Dezesseis dos 17 erros são falha de sistema.

O único inalcançável é `370a8ff4`: gabarito 15 semanas, e a gripe é mencionada
uma vez só (19/01) e o 10º jog uma vez só (10/04) — 81 dias, 11,57 semanas, que
é exatamente o que o sistema respondeu. **A conta do sistema está certa e o
gabarito não fecha.**

O ambíguo é `gpt4_7abb270c`, a ordem dos seis museus: a mesma palestra, com o
mesmo palestrante, aparece como já ocorrida em 15/01 e como recém-ocorrida em
22/01. O gabarito escolhe uma das duas ordens que o texto não separa.

**E as 12 perguntas de abstenção — 6 em temporal, 6 em knowledge-update — são
alcançáveis sem exceção.** Em cada uma, a entidade negada tem zero ocorrências no
acervo, ou ocorre apenas em contexto que não é o da pergunta: "Google" aparece 15
vezes e todas são Google Docs e Drive citados pelo assistente, enquanto o emprego
do usuário é na NovaTech; "Dr. Johnson" nunca aparece, só "Randy Johnson" numa
tabela de camisas de beisebol; "table tennis" só aparece em fala do assistente,
e o usuário sempre diz tênis.

Isso **reforça** a conclusão de que o eixo da recusa é a causa dominante, em vez
de aliviá-la: não há para onde empurrar a culpa.

## A leitura que une as duas

Interpretação, não medição: os dois déficits são a mesma dificuldade — **saber o
que deixar de fora**. Em temporal o sistema para quando não devia e não para
quando devia. Em preferência ele não para de falar, e a frase a mais carrega o
detalhe errado.
