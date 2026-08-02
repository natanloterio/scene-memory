# Sub-listagem ou erro de soma? O braço PAROU na própria guarda.

Previsão em `previsao_sublistagem.json`, commitada antes (a1b39f6).
Código: `sonda_sublistagem.py` (a partição) e `sonda_sublistagem_guarda.py` (a
segunda metade da guarda de reprodução).
Custo: **ZERO chamadas**. As 113 respostas cruas do braço campeão foram lidas do
`cache-leitor` pela impressão digital do pedido; 113 de 113 estavam lá.

## 1. O rascunho existe SEMPRE — e isso falsificou a minha própria previsão

| medido | previsto | |
|---|---|---|
| respostas sem a linha `ANSWER` | 0 | 0 (faixa 0–3) — bate |
| respostas sem lista nenhuma | **0** | 12 (faixa 4–30) — **FORA DA FAIXA** |

Eu previ que as perguntas de valor (`how much`, `total`) mostrariam conta em vez
de lista. Nenhuma. Todas as 113 escrevem linhas de item antes da linha `ANSWER`,
mediana de 3 itens. O rascunho é matéria-prima confiável; o que falhou foi o que
eu fiz com ele.

## 2. A guarda de reprodução FALHOU — e a falha é o resultado

A guarda dizia: se a fração de erros para baixo na célula auditada não cair em
[50%, 72%], o braço PARA e reporta que a célula não é a que gerou o 61%.

Deu **39%**. A guarda disparou.

Ao varrer as células de contagem já publicadas com a mesma regra (`num` = os dois
lados têm número e diferem; `corrigido` = só as que o corretor reprovou):

| célula | palavras | cobertura | acerto | erros p/ baixo (num) | (corrigido) |
|---|---|---|---|---|---|
| texto cru top-3 | 6.447 | 51% | 53/113 | 38/50 = **76%** | 76% |
| texto cru top-5 | 10.423 | 61% | 66/113 | 28/40 = **70%** | 72% |
| texto cru top-10 | 18.724 | 79% | 75/113 | 16/30 = **53%** | 55% |
| texto cru top-20 (campeã) | 38.834 | 88% | 79/113 | 11/28 = **39%** | 42% |
| texto cru TODAS | 78.983 | 100% | 79/113 | 8/28 = **29%** | 31% |
| oráculo (sessões de ouro) | 6.091 | 100% | 91/113 | 5/15 = **33%** | 36% |
| linha de fato + enumerar v2 | 2.000 | 79% | — | 31/41 = **76%** | 79% |
| citação + enumerar v2 | 2.000 | 79% | — | 23/37 = **62%** | 66% |

O 61% da tarefa é a célula de **citação em linha de fato** (62%), não a campeã.

**A subcontagem não é uma propriedade do leitor. É uma função da cobertura.**
Monotônica: 76% → 70% → 53% → 39% → 29% conforme o ouro entra no top-k. As duas
células de 100% de cobertura (todas as sessões, 29%; oráculo, 33%) são as mais
baixas, e são as únicas onde o viés para baixo praticamente some.

Confundimentos declarados: (a) top-3/top-5/top-10 rodaram com truncagem em
120.000 chars (74 dos 113 textos do top-10 cortados), top-20 e top-999 sem
truncagem — a queda de 53% para 39% carrega isso junto; (b) as notas `corrigido`
das células de texto cru são do corretor V1; a coluna `num` não usa corretor
nenhum e é a que sustenta a leitura.

## 3. A partição declarada é INVÁLIDA. Não a use.

Os números que saíram (23 erros no escopo de 63): lista errada/soma certa 43%,
lista certa/soma errada 4%, os dois 52%.

**Não reporto isso como diagnóstico**, pelo risco que a própria previsão
declarou: *"O CONTADOR DE ITENS É MEU. Se a minha regra de 'linha de item'
discordar do que o modelo considerou item, eu meço o meu parser e não o leitor."*
Foi o que aconteceu.

A prova: das **40 perguntas que o leitor ACERTOU** dentro do escopo, meu contador
de itens bate com a resposta em **16**. Discorda de **24 respostas certas**. Um
contador que acusa erro de contagem em 60% dos acertos está medindo a si mesmo.

Por quê: `how many` quase nunca é "conte as linhas".

- `10d9b85a` "how many days ... in April" — 2 linhas, 1 dia + 2 dias = 3. Certo.
- `2311e44b` "how many pages left" — 2 linhas, 440 − 250 = 190. Certo.
- `28dc39ac` "how many hours playing games" — 6 linhas de durações a somar.
- `2788b940` "how many fitness classes in a typical week" — 4 linhas, resposta 5:
  uma linha diz "Zumba on Tuesdays and Thursdays", duas aulas.
- `60472f9c` "how many projects, excluding my thesis" — 3 linhas, resposta 2: uma
  das linhas é a tese, que a pergunta manda excluir.

Das 63 do escopo, 22 pedem unidade contínua (dias, horas, páginas) e o contador
acerta 1. Nas 41 de item discreto ele acerta 25 — 61%, ainda longe de instrumento.

## 4. O que sobra de pé

1. O rascunho da lista existe em 113 de 113, com mediana de 3 itens. Custa zero.
2. O "61% para baixo" descreve as memórias de linha de fato e os k baixos. Na
   configuração campeã de hoje são 39%, e com cobertura completa, 29%.
3. O viés para baixo cai monotonicamente com a cobertura de busca — consistente
   com sub-listagem por falta de evidência, e não com falha aritmética. É
   **consistente com**, não prova: nenhuma das duas causas foi isolada aqui.
4. A pergunta original continua **em aberto**. Responder exige um instrumento que
   eu não tinha: comparar o total que o leitor escreve com os números dentro das
   linhas que ele mesmo listou (`"Total: 2"`, `"250 - 200 = 50"`, `"$60 / 5 =
   $12"` estão no rascunho), e comparar os itens listados com as
   `answer_session_ids` do gabarito. Isso é outro braço, com previsão própria.

Nenhum conserto é proposto aqui — é diagnóstico, e este diagnóstico não fechou.
