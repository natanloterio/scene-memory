# Retratação do teto auditado — 2026-07-30

`teto_auditado.json` fica **como está**: é o registro de uma auditoria que
aconteceu, e reescrevê-lo apagaria a decisão em vez de corrigi-la. Este
documento retrata uma de suas conclusões e propaga a consequência.

## O que se retrata

A classe `rejeitados.B_recuperaveis_pelo_template_dupla_contagem_34` — 34
perguntas declaradas **recuperáveis** com base em um template de formato fixo:

> "Politica fixa de formato para perguntas de diferenca de dias: responder
> 'N days ago, N+1 days. N days, N+1 days.' com N calculado das datas pelo
> proprio sistema... Verificado por execucao: recupera 34/36 da classe B."

Essa reclassificação é o que levou o teto de 0.855 para **0.943**, e a meta
final para **0.893**.

**As 34 são retratadas: passam a contar como irrecuperáveis.**

## Por quê

Em 2026-07-30, `scene_memory/eval/e2e.py::is_unsatisfiable_gold` classificou as
mesmas 34 como não-pontuáveis. Interseção verificada por execução: **34 de 34**.
A contradição vale também sob `obj_match` — o gold tem 11 palavras, então o
atalho de tokens (guardado a ≤6 palavras) não dispara e `obj_match` degrada para
`substring_match_relaxed`.

Os dois artefatos estão corretos sobre o matcher. Divergem sobre uma questão
normativa: **emitir o hedge duplo conta como saída legítima do sistema?**

O argumento decisivo não é o matcher, é o que ele rejeita:

```
gold  '30 days. 31 days (including the last day) is also acceptable.'
pred  '30 days'                                     -> REJEITADO
pred  'It was about 30 days between the two events' -> REJEITADO
pred  '30 days ago, 31 days. 30 days, 31 days.'     -> aceito
```

A resposta correta — a que o próprio gold declara correta — é rejeitada. A única
string aceita tem **um único consumidor: o scorer**. Nenhum sistema entregaria
"30 days ago, 31 days. 30 days, 31 days." a uma pessoa que perguntou quantos
dias se passaram; são dois números contraditórios, repetidos.

Um teto definido como *"o que um sistema que explora o matcher conseguiria
pontuar"* não é um teto de capacidade. Se o loop mede capacidade — e é o que ele
afirma medir — a classe B fica de fora.

O critério da própria auditoria exige que a string recuperadora seja
*"(a) resposta correta ou abstenção correta com evidência"*. O hedge duplo passa
em (b) e (c) e falha em (a).

## Consequência: a meta era inatingível por construção

```
teto auditado                (422 − 24)/422 = 0.943  ->  meta 0.893
com a classe B retratada     (422 − 58)/422 = 0.863  ->  meta 0.813
```

**O loop perseguiu 0.893 contra um teto real de 0.863** — três pontos acima do
próprio teto, por 16 ciclos. Toda distância-até-a-meta registrada em
`ciclos.jsonl` foi medida contra um alvo mal especificado. Nenhum aceite
individual é invalidado por isso (cada um foi julgado por bootstrap pareado
contra o estado anterior, não contra o teto), mas todo enunciado da forma
"faltam X pontos para a meta" está errado.

## Uma quarta discrepância, encontrada na mesma reconciliação

`is_rubric_gold` sinaliza **30** perguntas `single-session-preference`. A
auditoria confirmou **18** (`A_rubrica_preferencia_18`) e **nunca classificou as
outras 12** — elas não estavam no conjunto de 61 candidatos do diagnóstico do
ciclo 1. São da mesma espécie das 18: gold de rubrica que casamento por
substring não pode satisfazer.

Contando-as:

```
(422 − 70)/422 = 0.834  ->  meta 0.784
```

Não fixo esse número aqui. Ele exige uma decisão explícita sobre se as 12 devem
entrar, e essa decisão é de quem tocar o loop — mas ela não pode ficar
implícita, porque hoje os dois artefatos discordam sobre 46 ids no total
(34 + 12), não sobre 34.

## O que precisa mudar a jusante

1. A meta final do loop passa a **0.813** (ou 0.784 com as 12), não 0.893.
2. `docs/workflow-melhoria-leitor.md:137` — *"O teto auditado (0.943) e a meta
   final (0.893) ficam FIXADOS do lote 1"* — fica desatualizado. A justificativa
   original para fixar ("re-auditar o teto a cada lote convidaria a afrouxá-lo")
   continua boa; esta retratação **aperta** o teto, não o afrouxa, então não é o
   caso que ela previne.
3. Qualquer relato futuro do progresso do loop cita o teto retratado.

## Em defesa da auditoria original

A auditoria não se favoreceu. Sua regra de desempate — *"Em dúvida, o auditor
rejeita: teto superestimado é pior que meta apertada"* — a empurrou
consistentemente para um teto MAIS ALTO e portanto uma meta MAIS DIFÍCIL. Errar
para o lado de tornar a própria meta mais dura é o oposto de trapaça, e a
auditoria verificou cada mecanismo por execução em vez de asseverá-lo.

O que ela não fez foi perguntar se a string recuperadora era algo que alguém
entregaria a um usuário. Essa pergunta só apareceu quando o mesmo padrão foi
reencontrado pelo lado oposto — a partir das falhas do leitor, e não da busca
por um teto.
