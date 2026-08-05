# Detalhe da proveniência no balão — design

Data: 2026-08-05. Status: **IMPLEMENTADO E REVERTIDO no mesmo dia.**

> **REVERTIDO em 2026-08-05, antes de qualquer uso.**
>
> O recurso foi implementado (17b7875) e desfeito. O dono do projeto fez a
> pergunta que eu devia ter feito antes de propor: *"mas já mostramos os fatos
> abaixo da mensagem, não?"* — e a resposta é sim.
>
> Confrontando o cartão com o que a tela já mostrava: `sujeito` e `relacao` já
> viviam na chave do slot, que é literalmente `sujeito|relacao`; `valor` e a
> marca de superado estavam no resumo compacto; `turno` e `unidade` estavam a
> um clique, no painel do slot. Dos sete campos do cartão, **um** era novo: o
> `indice`, o número da linha que o modelo viu.
>
> Quando propus, escrevi que a tela "descartava cinco campos". Foi impreciso a
> meu favor — eu tinha olhado a estrutura de dados, não a tela.
>
> **O que ficou no lugar:** o `#índice` acrescentado à linha do resumo compacto
> que já existia. Uma linha de código, entrega o único campo que faltava, sem
> interação nova. Ver o commit que reverte o cartão.
>
> Este documento fica como registro do que foi tentado e por que foi desfeito.
> O que vem abaixo é o desenho original, preservado como estava.

## Por que

O demo já mostra, abaixo de cada resposta, a lista dos fatos que a produziram —
mas compacta: só `slot · valor`, mais a marca de valor superado.

A proveniência que a biblioteca devolve carrega mais do que isso, e a tela
descarta: `indice` (o número da linha que o modelo viu), `sujeito`, `relacao`,
`turno` e `unidade` de origem. Quem está investigando uma resposta estranha
quer justamente esses campos — o `indice` é o que liga a resposta ao que o
modelo leu, e o par `turno`/`unidade` é o que liga o fato ao momento em que foi
dito.

## Decisão do dono do projeto

O resumo compacto **fica visível**; o clique **acrescenta** o detalhe.

A alternativa considerada e recusada foi esconder o bloco inteiro atrás do
clique, deixando a conversa mais limpa. Recusada porque a marca de **valor
SUPERADO** vive nesse bloco, e ela existe precisamente para ser vista de
relance — foi construída hoje para dispensar investigação. Escondê-la atrás de
um clique desfaria parte do que a proveniência veio resolver.

## O que muda

**Um arquivo: `demo/chat/pagina.html`.** Nada no servidor, nada na biblioteca.

Todo o dado necessário já chega no payload de `/turno` desde a task da
proveniência, em `registro.memoria.fatos[]`, com os campos `indice`, `slot`,
`sujeito`, `relacao`, `valor`, `corrente`, `turno`, `unidade`.

### Gatilho

O balão da resposta (`.balao.ela`) vira clicável **apenas** quando o turno tem
fatos citados. Ganha `cursor: pointer` e um sinal discreto de que há mais ali.

Balões sem proveniência — as confirmações de escrita ("Guardei — …") e as
respostas em que o leitor não citou nada — continuam inertes, sem `cursor:
pointer`. Um balão que parece clicável e não responde é pior que um que não
parece.

### O detalhe

Abre **abaixo** do resumo compacto, sem substituí-lo. Um cartão por fato citado,
reusando a classe `.inspecao` que o painel de inspeção de slot já usa: mesma
moldura, mesmo cabeçalho (`.cab`), mesma tipografia. Nenhum estilo novo.

```
┌─ fato #3 ─────────────────────────────┐
│ sujeito   research budget             │
│ relação   amount                      │
│ valor     r$ 180.000        CORRENTE  │
│ origem    turno 2 · unidade t2        │
└───────────────────────────────────────┘
```

Quando o valor é superado, a marca `SUPERADO` no lugar de `CORRENTE`, com o
mesmo tratamento tipográfico que `.valor-item.superado` já aplica no painel de
slot.

### Comportamento

- Clique abre; clique de novo fecha.
- Estado por turno: abrir um detalhe não fecha os outros.
- **Correção de premissa (2026-08-05, na escrita do plano):** uma versão
  anterior desta seção mandava proteger o clique contra links internos, "senão
  clicar num slot dentro do detalhe fecharia o detalhe". A premissa era falsa —
  o detalhe é IRMÃO do balão no DOM, não filho, então um clique nele nunca
  borbulha pelo balão. A proteção defenderia um caso que não existe e fica de
  fora. Se algum dia o detalhe for movido para dentro do balão, ela passa a ser
  necessária.

**O detalhe é construído JUNTO com o bloco, oculto, e o clique só alterna a
visibilidade.** Não é construído sob demanda. A razão é concreta: `desenhaTurno`
registra os handlers de `rolaAteSlot` uma única vez, com
`bloco.querySelectorAll('code.link[data-slot]')` (`pagina.html:250`). Um cartão
criado depois do clique nasceria com links `data-slot` que aquele
`querySelectorAll` nunca viu — inertes, sem handler. Construir junto e esconder
faz o registro existente pegar os links do detalhe de graça, sem delegação de
evento nem re-registro.

O custo é HTML a mais no DOM por turno com proveniência. É irrelevante nesta
escala: um cartão por fato citado, e a leitura cita poucos.

## Verificação

A página não tem harness de teste JS, e este desenho **não cria um**. A
verificação é dirigir o navegador de verdade, com playwright, como já foi feito
duas vezes neste projeto:

1. montar uma cena com supersessão e fazer uma pergunta;
2. clicar no balão da resposta e conferir que o cartão aparece, com `indice`,
   `sujeito`, `relacao`, `turno`, `unidade` e a marca correta de
   corrente/superado;
3. clicar de novo e conferir que fecha;
4. clicar num balão de confirmação de escrita e conferir que **nada** acontece;
5. clicar num link de slot dentro do detalhe e conferir que ele rola até o slot
   **sem** fechar o detalhe;
6. conferir que o console não acusou erro de JS;
7. olhar a captura de tela.

## Fora de escopo

- Os alertas, que já aparecem por extenso abaixo do resumo.
- O painel da cena, à direita.
- Qualquer mudança no servidor ou na biblioteca.
- Harness de teste JS para o demo.
