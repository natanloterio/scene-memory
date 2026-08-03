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

### CORRIGIDO: a hipótese do comprimento é falsa, e o diagnóstico do erro 1 também

Eu escrevi aqui que o acervo alonga as respostas e que isso explica a quebra.
**Medido, e cai:**

- o acervo **não** alongou as respostas — mediana da diferença **+1,5 palavra**,
  mais longas em 16 de 30;
- comprimento **não separa acerto**: quatro respostas certas são mais longas que
  a mais curta das erradas, e a resposta mais longa do conjunto (125 palavras)
  **está certa**. "As duas erradas estão acima da mediana" é verdade e é vazio —
  estar acima da mediana é um evento de 50%.

E há contraexemplo direto: em `32260d93` a resposta do acervo acerta **por causa**
do leque. A régua pede stand-up de storytelling na Netflix, e a resposta cita o
documentário do Egito **mais** "Homecoming King" e "Kid Gorgeous". O leque foi o
que pegou a régua; o leitor pro, na mesma pergunta, ficou só no Egito e errou.

**E o diagnóstico do erro 1 também estava errado.** Eu escrevi que ele falha por
"recomendar dois aplicativos depois de dizer que evitava telas". Não é isso que
separa: a resposta do top-5, **aprovada em 100% das amostras**, também recomenda
Insight Timer; e a do leitor pro, também aprovada, nomeia **dois** aplicativos,
Headspace e Insight Timer.

### O juiz não é determinístico, e isso vale para todo número desta bancada

A semente não torna o corretor estável: a semente 7 deu `True` numa passada e
`False` em outra, no **mesmo** par (pergunta, resposta), a temperatura 0.

Em 27 amostras, a resposta do acervo para `195a1a1b` foi aprovada **6 vezes =
22%**. As outras três respostas da mesma pergunta são estáveis (top-5 e pro
aprovadas sempre, v3 reprovada sempre).

Ou seja: **28/30 vira 29/30 em cerca de uma rodada em cinco, sem nada mudar no
sistema.** Toda diferença de ±1 publicada aqui carrega essa banda.

### As duas erradas não compartilham causa

| | `195a1a1b` | `75832dbd` |
|---|---|---|
| natureza | fronteira do juiz, 22% de aprovação | erro limpo de assunto |
| assinatura mensurável | **nenhuma** — ouro em rank 1, 38% de fonte, 21 detalhes | a mais baixa das 30 em fonte de ouro (19%) |
| um humano reprovaria? | provavelmente não | sim, sem dúvida |

Em `75832dbd` a evidência está lá e não foi usada: a única sessão de ouro é
inteira sobre *deep learning for medical image analysis*, *multimodal fusion* e
*explainable AI in medical imaging*, e as três respostas erradas não contêm uma
palavra de saúde. O leitor pro nomeia **MICCAI** e passa.

### Por que os dois braços de prompt morreram — a mesma causa

O corretor oficial diz: *"The response is correct as long as it recalls and
utilizes the user's personal information correctly"*. **Os dois braços reduziram
o detalhe pessoal nomeado**, que é exatamente a variável que ele declara medir:

- o prompt v3 quebrou `54026fce` cortando *Toronto Metropolitan University*,
  *virtual coffee breaks* e a mudança para *Melbourne* — e a régua dessa
  pergunta penaliza explicitamente sugestão genérica;
- o leitor pro quebra as três dele do mesmo jeito: detalhes nomeados caem de 20
  para 9, de 23 para 16, de 25 para 19.

**Ganho esperado de um braço de prompt novo neste eixo: 0.** Qualquer instrução
do tipo "escolha melhor e fale menos" vai repetir isso.

### O teto real é 30, e o caminho é composição

| configuração | acerto |
|---|---:|
| top-5 | 26/30 |
| acervo | 28/30 |
| prompt v3 | 26/30 |
| leitor pro | 27/30 |
| **união acervo + pro** | **30/30** |

**Nenhuma das 30 é errada pelos dois leitores ao mesmo tempo.** O teto não está
limitado por memória nem por dificuldade — está limitado por qual leitor pega
qual pergunta. Não existe gatilho executável para essa composição, e inventar um
seria o mesmo problema de roteamento por forma que já tem teto medido de três
lados. Fica registrado como teto, não como proposta.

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


## A tela barata produziu um falso positivo — limite do método

Usei três vezes hoje o mesmo padrão: rodar um mecanismo **só nas erradas**, com
barra declarada, para matar barato antes de medir a população inteira. Ele
funcionou duas vezes (leitor pro e voto de três, mortos por 2/11 e 0/11) e
**falhou uma**.

O C3 fez **7 das 17** na tela — o melhor de todas as células — e é **a pior nas
129**: conserta 2 e quebra 34. Selecionar a população pelos erros e medir ali é
selecionar pelo ruído; o que sobe na tela é em parte regressão à média.

**A tela mata com segurança e não promove com segurança.** Um resultado ruim nela
continua sendo motivo suficiente para parar. Um resultado bom é licença para
medir, nunca resultado.

## E o mecanismo do map: a seleção é redundante, a citação é que age

| célula | acerto nas 129 | o que faz |
|---|---:|---|
| B5 (top-5 do BM25) | 103 | **zero** chamadas de seleção |
| C1 (map escolhe sessões inteiras) | 104 | 6.445 chamadas |
| C3 (só as citações do map) | 86 | as mesmas 6.445 |

**C1 e B5 empatam.** Seis mil chamadas de seleção fazem o mesmo que cortar `k`
sem modelo nenhum — era o critério de morte declarado antes de rodar.

E C1 contra C3 isola o resto: **mesma seleção**, memórias diferentes. Com a
sessão inteira o leitor faz 2/17; com a citação extraída daquela mesma sessão,
7/17. O map **acha** a frase que o leitor não acha. Purificar até a frase é o que
custa −32 nas outras.
