# Handoff — 2026-08-02 (noite)

Meta declarada: **superar todos os indicadores da Mastra com gpt-5-mini.**
Traduzida em perguntas, ela pede 475/500. O estado reprodutível é 439/500.

## Onde o sistema está, agora que ele existe em código

`results/extractor_experiment/sistema.py` e `sistema_ku.py` rodam o sistema
inteiro. Antes desta sessão ele não existia em código — os oito braços que
produziram o estado publicado commitaram **resultado sem código**, inclusive a
rodada ponta a ponta das 422.

| categoria | reprodutível | publicado | Mastra gpt-5-mini | falta para superar |
|---|---:|---:|---:|---:|
| single-session-assistant | **56/56** | 56 | 53 | já acima |
| multi-session | 115/133 | 115 | 116 | +2 |
| single-session-user | 64/70 | 64 | 67 | +4 |
| temporal-reasoning | 114/133 | 114 | 127 | +14 |
| knowledge-update | **64**/78 | 69 | 75 | +12 |
| single-session-preference | 26/30 | 26 | 30 | +4 (empate é o máximo) |
| **TOTAL** | **439/500** | 444 | 474 | **+36** |

Os 5 de diferença em KU são reais: a memória híbrida que os produziu não tem
receita em lugar nenhum, e 54 combinações testadas não batem no cache.

## O que a reconstrução provou

O cache é o verificador — `request_fingerprint` deriva a chave do pedido real,
então pedido byte a byte igual dá cache hit.

| rota | cache hit | acerto |
|---|---:|---:|
| temporal | 129/129 = 100% | 114/129 |
| contagem | 135/135 = 100% | 115/135 |
| tronco | 128/128 = 100% | 120/128 |
| recomendação | 0/30 (prompt reescrito) | 26/30 |
| KU fatos | 78/78 = 100% | 64/78 |

**392 de 392 perguntas fora de preferência têm o mesmo veredito da rodada
publicada.** Zero divergência.

## O achado que muda a direção

**O teto de oráculo não é um teto.** Re-corrigidos sob o critério oficial, os
oráculos ficam assim:

| categoria | hoje | teto oficial | alvo | folga de evidência |
|---|---:|---:|---:|---:|
| temporal | 114 | 124 | 128 | +10 |
| user | 64 | 65 | 68 | +1 |
| assistant | 56 | 56 | 53 | 0 |
| preference | 26 | **15** | 30 | **−11** |
| multi-session (113) | 98 | **97** | — | **−1** |

Em duas categorias o sistema, com evidência **imperfeita**, acerta mais que o
oráculo com evidência **perfeita**. Isso é impossível para um teto de verdade. A
causa está medida: a sonda de teto usou o leitor do projeto em toda categoria, e
o sistema troca de leitor por rota. O teto congelou no leitor de ontem.

**Consequência para a meta:** com evidência perfeita e o leitor de hoje sobram no
máximo +11 das +36 que faltam. As outras ~25 têm que vir do **leitor**. Isso
também explica o número da concorrência que a lei 5 não explicava — a Mastra
ganha 10,5 pontos trocando gpt-4o por gpt-5-mini sem tocar na arquitetura.

## O eixo da abstenção está fechado nas duas direções

Seis mecanismos, dois formatos, e o pote continua medido e fora de alcance:

| mecanismo | direção | resultado |
|---|---|---:|
| licença v1 global | abster mais | −15 |
| licença v1 em temporal | abster mais | −6 |
| licença v2 em todas as rotas | abster mais | −13 |
| conferência de identidade | abster mais | −3 |
| segunda passada (chamada separada) | abster mais | **−62** |
| conferente v2 (proíbe valor derivado) | abster mais | morre na tela barata |
| licença v3 (proíbe valor derivado) | abster **menos** | **−2** |
| licença com gatilho na rota de contagem | abster mais | **+3**, a única que pagou |

A segunda passada tem **96% de recall** no alvo e leva a abstenção de 14 para 23
de 24 — e morre porque dispara em 20% das perguntas que já estavam certas. A
licença v3 faz **exatamente** o que foi desenhada para fazer (+2 no alvo, zero
dano nas dez recusas certas) e morre por −4 difuso em 117 perguntas que não têm
nada a ver com recusa.

**A lei, agora com seis medições: texto acrescentado ao prompt do leitor cobra em
perguntas que ele não menciona.** Não é sobre o conteúdo da instrução — é sobre
acrescentar instrução. As três que pagaram têm gatilho por forma da pergunta.

## O pote que sobrou medido, e sem mecanismo

As 9 perguntas que o oráculo erra em temporal, auditadas uma a uma:

- **5 são de abstenção** — o gabarito diz "a informação não é suficiente" e o
  oráculo responde com um valor;
- 2 são aritmética de data errada (11,57 semanas contra 15; 9 contra 3);
- 1 é ordenação (uma troca numa sequência de seis museus);
- 1 é artefato de correção (o oráculo lista as peças, o gabarito diz "meu
  conjunto de ferramentas" — e o sistema acerta essa).

**Nenhuma das 9 é problema de evidência.** As nove são do leitor.

Nas 422: 24 perguntas de abstenção, o sistema acerta 14. Em temporal, 1 de 6.

| população | acerto |
|---|---:|
| abstenção (24) | 58% |
| normais (398) | 89% |

Nas duas direções: 10 perguntas de abstenção que o sistema erra, e 9 recusas
falsas (o sistema diz "not mentioned" e a resposta está lá). Dezenove perguntas,
nenhum mecanismo de prompt que as alcance.

## O que fazer, em ordem

1. **Liberar acesso a um leitor pro da mesma geração.** É a alavanca mais direta
   que existe e está bloqueada por acesso, não por medição: `gemini-3-pro` dá 404
   neste projeto, e o único "modelo maior" já testado foi `gemini-2.5-pro`, que é
   geração anterior e perdeu. A Mastra ganha 10,5 pontos trocando gpt-4o por
   gpt-5-mini sem tocar na arquitetura, e ~25 das 36 perguntas que faltam estão
   do lado do leitor. Enquanto isso não abrir, o teto do que dá para fazer aqui
   está medido.
2. **Híbrido no tronco.** Hoje KU só roda porque alguém disse que a pergunta é de
   KU — não existe gatilho de forma para "qual é a versão atual deste fato". Se a
   memória híbrida no tronco segurar o ganho de KU sem machucar o resto, a rota
   passa a ser por forma e o total vira comparável. Hoje não é.
3. **Recuperar o híbrido de KU** ou refazê-lo com receita commitada. São 5
   perguntas que existem só como número.
4. **O leitor, que é a alavanca medida.** ~25 das 36 estão do lado dele.

## O que NÃO refazer

Trinta braços rodaram. Além dos 29 já listados no handoff anterior:

teto de oráculo sob o corretor oficial (a régua não move nada em temporal, user e
assistant; e **derruba** preferência de 17 para 15) · híbrido de KU reconstruído
com `---` e top-5 (64, cinco abaixo, e 0% de cache hit — não falsifica o
original, só não o reproduz)

## A ressalva que precisa ir junto do número

**KU é rota por rótulo, não por forma.** Os 64/78 (ou 69) dela são número de
envelope: a memória híbrida destrói a contagem (−13, medido), então ela só pode
rodar em quem já sabe que a pergunta é de KU. Comparar 439/500 com um sistema
que não vê a categoria é comparar coisas diferentes, e isso vale para qualquer
total que inclua as 78 enquanto o item 2 não for medido.

## Arquivos

- `sistema.py` — o sistema: despacho por forma, memória e leitor por rota.
  `--verificar` roda só a impressão digital, sem gastar chamada.
- `sistema_ku.py` — a rota de KU, com o que voltou e o que não voltou marcado
- `teto_oficial.py` — re-correção dos oráculos sob o critério oficial
- `resultados_teto_oficial_veredito.json` — o veredito do instrumento quebrado
- `corretor_oficial.py` — o juiz oficial, verbatim
- `benchmark_testing/LEIA-ME-ANTES.md` — por que aqueles 100% não são resultados
