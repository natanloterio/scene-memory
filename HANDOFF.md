# Handoff — 2026-08-03

Meta: **superar todos os indicadores da Mastra com gpt-5-mini.** Dois dos seis
estão superados, um empatado. O estado reprodutível saiu de 439/500 para
**455/500 = 91,0%**, contra 474/500 = 94,8% da Mastra.

| categoria | ontem | hoje | n | Mastra | situação |
|---|---:|---:|---:|---:|---|
| multi-session | 115 | **118** | 133 | 116 | **supera** |
| single-session-assistant | 56 | 56 | 56 | 53 | **supera** |
| single-session-user | 64 | **67** | 70 | 67 | empata, falta 1 |
| single-session-preference | 26 | **28** | 30 | 30 | faltam 2 (empate é o máximo) |
| knowledge-update | 64 | **70** | 78 | 75 | faltam 6 |
| temporal-reasoning | 114 | **116** | 133 | 127 | faltam 12 |
| **TOTAL** | 439 | **455** | 500 | 474 | |

## O que rendeu: parar de buscar

**Entregar o acervo inteiro ao leitor pagou nas cinco rotas, e nunca perdeu.**

| rota | antes | acervo | delta |
|---|---:|---:|---:|
| knowledge-update | 64 | 70 | **+6** |
| temporal | 114 | 118 | **+4** |
| tronco | 120 | 122 | +2 |
| contagem | 115 | 117 | +2 |
| recomendação | 26 | 28 | +2 |

A curva de `k` em temporal é monotônica do top-5 ao acervo — 104, 109, 114, 118.
**Não existe joelho.** Neste tamanho de palheiro (42 a 65 sessões, ~79 mil
palavras) a camada de busca não paga o próprio custo: selecionar sessões é o que
estava custando acerto. A ressalva é de tamanho de corpus, não de princípio —
num acervo dez vezes maior a busca volta a mandar.

Custo: todas as rotas passam a ler ~79 mil palavras. Dobra em temporal e
contagem, multiplica por oito no tronco.

## Duas leis do projeto caíram

**A lei nº 1 dizia que texto cru perde por 23 em knowledge-update**, e daí saiu
"a arquitetura certa é rotear, não escolher". Aquele −23 era texto cru do top-k e
**sem data**. Com o acervo datado, texto cru sozinho faz 69 contra os 64 da
memória de fatos — inverteu para +5. A data era a evidência que faltava, não a
compressão. Os fatos ainda somam +1, e só.

**"Mais busca (k=5→20) ~0"** valia sobre linha de fato comprimida. Sobre texto
cru o mesmo salto vale +10. Buscar mais não rende quando o que volta é fato
comprimido; rende quando volta texto.

## O eixo da abstenção: resolvido e inaproveitável

Sétima tentativa, e a primeira que funcionou no alvo. Sobre o acervo, a licença
acerta **13 de 13** perguntas de abstenção nas duas rotas — recall perfeito. A
hipótese estava certa: enquanto a memória era top-k, "os fatos não contêm o que
a pergunta pede" pedia ao modelo uma afirmação que ele não podia verificar.

E morre assim mesmo, porque o problema nunca foi recall:

| rota | recusas | verdadeiras | precisão | recall |
|---|---:|---:|---:|---:|
| temporal | 14 | 6 | 43% | 6/6 |
| tronco | 11 | 7 | 64% | 7/7 |

Doze recusas falsas contra treze certas. A segunda passada tinha o mesmo perfil
— 96% de recall, 20% de falso positivo. **Dois mecanismos independentes, o mesmo
formato de falha.** Falta um discriminador que separe as 13 certas das 25
recusas, e os dois já construídos aqui erram junto.

Sete mecanismos, três formatos, as duas condições de memória:

| mecanismo | resultado |
|---|---:|
| licença v1 global · v1 temporal · v2 todas as rotas | −15 · −6 · −13 |
| conferência de identidade | −3 |
| segunda passada (chamada separada) | −62 |
| conferente v2 (proíbe valor derivado) | morre na tela barata |
| licença v3 sobre top-20 | −2 |
| **licença sobre o acervo** | **−3 e 0, com abstenção perfeita** |
| licença com gatilho na rota de contagem | **+3**, a única que pagou |

## Onde estão as 21 que faltam

Fora de KU, **onze das quinze** são de abstenção — o eixo acima. Em temporal, as
17 erradas são 6 de entidade errada, 6 de abstenção, 3 de conta de data, 1 de
ordem e 1 de recusa falsa. A ordem cronológica na memória não muda nada (−2, com
4 perguntas se mexendo em 129): o leitor já ordena sozinho, e o que sobra é conta
e escolha de entidade — trabalho de leitor.

## O que fazer, em ordem

1. **Liberar um leitor pro da mesma geração.** Verificado, não suposto:
   `gemini-3-pro` e `gemini-3-pro-preview-11-2025` dão 404 em `global` e em
   `us-central1`; `gemini-2.5-pro` funciona mas é geração anterior e já perdeu
   quando medido. A Mastra ganha 10,5 pontos trocando gpt-4o por gpt-5-mini sem
   tocar na arquitetura. **Só Gemini** — decisão do usuário, registrada.
2. **O discriminador de abstenção.** A detecção está resolvida (13/13); falta
   separar 13 de 25. Vale +11 das 15 fora de KU e destrava user e temporal.
3. **KU faltam 6** e é a categoria mais barata que sobra: 78 perguntas, e o
   acervo acabou de render +6 lá.
4. **Datar o acervo no tronco e na contagem.** A data foi o que destravou KU, e
   essas duas rotas ainda leem sem data. "Datar a contagem −4" foi medido sobre
   top-20, não sobre acervo.

## A ressalva que vai junto do número

**KU é rota por rótulo, não por forma.** Não existe gatilho de forma para "qual é
a versão atual deste fato", e a memória dela roda só em quem já sabe que a
pergunta é de KU. Os 70/78 são número de envelope, e as 78 não são held-out —
é a categoria em que o projeto se desenvolveu.

## Arquivos

- `sistema.py` / `sistema_ku.py` — o sistema em código, verificado contra o cache
  pergunta a pergunta (392 de 392 idênticas à rodada publicada)
- `sonda_k_temporal.py` — a curva de `k` e o acervo
- `sonda_acervo_rotas.py` / `sonda_ku_acervo.py` — o acervo nas outras quatro
- `sonda_licenca_acervo.py` — a sétima tentativa de abstenção
- `corretor_oficial.py` — o juiz oficial, verbatim
- `benchmark_testing/LEIA-ME-ANTES.md` — por que aqueles 100% não são resultados
