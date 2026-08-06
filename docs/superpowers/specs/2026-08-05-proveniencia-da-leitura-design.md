# Proveniência da leitura — design

Data: 2026-08-05. Status: **desenho, aprovado para planejamento**. Nenhum código
escrito ainda.

## Por que

Hoje o leitor respondeu `Total: 2.110.000` no cenário Mercúrio, contra um
gabarito de 1.080.000. Descobrir *por quê* custou cinco repetições da pergunta,
uma reingestão completa do cenário e uma comparação slot a slot entre duas
cenas — para chegar em: **ele usou um valor superado**, o `r$ 1.000.000` do slot
`projeto mercúrio|orçamento inicial aprovado`, cujo corrente é outra coisa.

A informação que resolveria isso estava disponível o tempo todo. `render_scene`
já numera os fatos que entrega ao modelo, e `Slot.current` já diz qual valor é
o corrente. O que falta é a leitura devolver **de onde a resposta veio**.

Fecha também um resíduo registrado: desde que a leitura passou de um-slot
(`ask`) para cena-inteira (`answer`), o `Resposta` do demo tem `slot` e
`turno_de_origem` fixos em `None`. É o achado 13 do `demo/chat/ACHADOS.md` — a
proveniência não sumiu porque não importa, sumiu porque a leitura mudou de forma
e ninguém a reconstruiu.

## Decisões do dono do projeto

Tomadas com o custo declarado antes da escolha:

1. **Proveniência = o modelo cita E o código confere.** A divergência entre os
   dois é o achado. Alternativas descartadas: só inferir por código (não
   alteraria o prompt, mas reportaria "fatos consistentes com a resposta", não
   "fatos usados") e só citar (sem verificação, a citação vira teatro).
2. **Mora na biblioteca, e vira o default** — não opt-in. Custo aceito
   explicitamente: o caminho de leitura medido muda e exige remedição do
   prereg-heldout antes de qualquer número novo valer.
3. **`Resposta` herda de `str`**, para que a mudança de tipo não custe edição
   nos dois call sites do eval nem nos 8 testes.

## O que muda

| peça | onde | natureza |
|---|---|---|
| `scene_rows()` | `scene_memory/scene/answer.py` | **nova, aditiva** — zero mudança de comportamento |
| `render_scene()` | idem | passa a formatar sobre `scene_rows`; saída byte-idêntica |
| `FatoCitado`, `Alerta` | idem | novos registros (campos abaixo) |
| `SYSTEM_CITED` | idem | novo prompt, derivado de `SYSTEM` por `replace` |
| `Resposta(str)` | `scene_memory/memory.py` | novo tipo de retorno de `answer()` |
| consumo | `demo/chat/memoria.py`, `pagina.html` | preenche o que era `None` |

### `scene_rows(scene, include_assistant=True)`

Devolve uma tupla de registros, um por valor renderizado, na mesma ordem
cronológica que a numeração vista pelo modelo:

```
indice  slot_key  sujeito  relacao  valor_obj  valor_display
corrente(bool)  turno  unidade
```

`corrente` sai de `slot.current` por identidade — a mesma regra que
`demo/chat/inspecao.py` já usa (`v is atual`). É estrutural, não heurística.

`render_scene` passa a ser um formatador fino em cima disso. **Teste-ouro trava
a saída byte a byte**, porque é peça compartilhada com o caminho medido.

### `Resposta(str)`

```python
class Resposta(str):
    fatos: tuple[FatoCitado, ...]      # o que o modelo citou, resolvido
    alertas: tuple[Alerta, ...]        # o que o código contestou
```

É uma string de verdade: `ans == "não sei"`, `len(ans)`, `json.dumps(ans)` e a
pontuação do eval continuam funcionando sem uma linha alterada.

**Armadilha, que vai no docstring em letra clara e num teste dedicado:**
`ans.strip()` e `ans + x` devolvem `str` puro e **descartam** a proveniência.
Quem precisa dela guarda o objeto antes de mexer no texto.

### `FatoCitado` e `Alerta`

`frozen dataclass`, seguindo o estilo de `Turno` e `Recollection`.

```python
FatoCitado:  indice  slot  sujeito  relacao  valor  corrente(bool)  turno  unidade
Alerta:      codigo  detalhe
```

`codigo` é estável para teste asseverar; `detalhe` é legível para o painel
mostrar. Códigos previstos: `indice_invalido`, `valor_superado`, `sem_citacao`,
`valor_ausente_no_texto` (este último informativo — ver abaixo).

### `SYSTEM_CITED`

Derivado de `SYSTEM` por `replace` da última frase, o mesmo mecanismo do
`SYSTEM_ENUMERATE`. A frase que sai é exatamente a que a citação contradiz:
*"Answer with ONLY the value, no explanation."* A que entra pede a resposta
seguida de uma linha final de citação.

**Formato da citação, fixado aqui para o parser não ter de adivinhar:** última
linha da saída, exatamente `Used: <n>[, <n>]*`. Em inglês porque o `SYSTEM` é em
inglês. O parser ancora no fim, aceita espaços variáveis em volta das vírgulas e
é insensível a maiúsculas. Qualquer outra coisa conta como "malformada" e cai no
caminho de preservar o texto inteiro.

O marcador **não** pode ser `Facts:`: o prompt do leitor já começa com
`f"Facts:\n{fatos}\n\n…"`, e reusar a palavra faria o marcador de saída colidir
com o cabeçalho de entrada que o modelo acabou de ler. `Used:` não aparece em
lugar nenhum do prompt.

O texto devolvido é a saída **sem** a linha de citação. Se a linha não aparecer
ou vier malformada, nada é removido: o texto volta inteiro e entra um alerta.
Errar para o lado de preservar a resposta.

## O verificador

O que o código **sabe**, sem inferir:

| checagem | ação |
|---|---|
| índice fora de `1..N` | descarta a citação, levanta alerta |
| **linha citada não é `slot.current`** | mantém o fato, levanta alerta |
| nenhuma citação emitida | resposta volta inteira, levanta alerta |

O que entra como **informação, nunca como acusação**: o valor citado não
aparecer no texto. Paráfrase legítima faz isso — *"O backend é liderado por
Rafael Lima"* não contém a string `líder do desenvolvimento do backend`.

### O que este desenho recusa implementar

A checagem *"a linha citada é o total geral, não uma parcela"*. Distinguir um
total de uma parcela exige saber a semântica da rubrica; o código não sabe.
Implementá-la como heurística seria cometer, dentro do verificador, o mesmo
erro que o verificador existe para expor.

**E não é preciso.** A checagem de valor superado, sozinha, pega o caso que
motivou este desenho:

```
Total: 2.110.000
  ⚠ superado: #3 'orçamento inicial aprovado' = r$ 1.000.000
    corrente é 'aporte adicional de r$ 80.000, destinado…'
```

Índices citados são deduplicados preservando a ordem.

## Fluxo

```
cena → scene_rows() → render_scene() → prompt(SYSTEM_CITED)
            ↓                                  ↓
       registros                      "texto…\nFatos: 3, 7"
            └───────────┬──────────────────────┘
                 resolve + verifica
                        ↓
           Resposta(texto, fatos, alertas)
```

## Ordem de trabalho

A ordem separa o que é risco zero do que precisa de medição.

1. **`scene_rows`, comportamento inalterado.** Teste-ouro travando
   `render_scene`. Nada mais muda.
2. **`Resposta(str)` como retorno, ainda sem citação.** `SYSTEM` intocado,
   `fatos` vazio. O tipo mudou, o comportamento não. É o teste real da tese do
   subclasse de `str`: se algo quebrar, quebra antes de qualquer custo de
   medição.
3. **`SYSTEM_CITED`, parser, verificador.** Único passo que muda comportamento.
   É o passo que passa pelo portão.
4. **O demo consome.** O painel liga os fatos citados aos slots; a
   infraestrutura de clique já existe (`data-slot` → `rolaAteSlot`).

## Testes

Escritos antes da implementação.

- **Teste-ouro:** saída de `render_scene` byte-idêntica antes/depois do passo 1.
- **Alinhamento:** o `indice` de `scene_rows` corresponde à linha numerada do
  prompt, para toda linha.
- **Parser**, quatro casos: bem formado, ausente, malformado, fora do intervalo.
- **Verificador:** acusa valor superado; não acusa paráfrase.
- **`Resposta` é `str`:** igualdade, comprimento, serialização — e um teste que
  **documenta a perda** em `.strip()`, para a armadilha estar coberta e não só
  comentada.
- **Integração:** o total do Mercúrio dispara o alerta de superado.
- **Regressão:** os 8 testes existentes e os dois call sites do eval passam sem
  edição.

## O portão, no passo 3

Antes de `SYSTEM_CITED` valer como default:

- roda `scene-read` em `lme_heldout_s` (422 perguntas);
- comparação **pareada por pergunta, dentro do mesmo cache de extração**, como
  manda `docs/prereg-heldout.md`;
- banda de variância pela subamostra pré-fixada (primeiras 150, seeds
  1042/1043);
- efeito mínimo detectável estimado em ~4–5 pontos com n=422 pareado.

Aceita se a citação não custar acurácia além da banda. **Se cair, a decisão
volta para o dono do projeto com número na mão** — aceitar o preço da
proveniência sempre ligada, ou recuar a citação para opt-in mantendo o tipo novo
no default. Este desenho não decide isso; "vira o default" foi escolha do dono e
só um número deveria mudá-la.

## Riscos conhecidos

1. **Empilhar instruções já custou caro aqui.** O comentário em
   `scene/answer.py` registra: *"empilhar as duas custou -15 em 156 — lição
   registrada"*. A citação é uma terceira instrução, e no caminho agregativo ela
   empilharia sobre o `SYSTEM_ENUMERATE`, que já é a substituição da última
   frase. O portão existe por causa disto.
2. **O modelo pode citar falso.** É precisamente o motivo de o código conferir;
   a divergência é sinal, não ruído.
3. **`str` perde proveniência em operação de string.** Mitigado por docstring e
   teste, não por mecanismo — é o preço do subclasse.
4. **Custo de tokens de saída** em toda leitura, não só nas agregativas.

## Fora de escopo

- Composição multi-hop (achado 13). A proveniência aponta os fatos usados; não
  faz a leitura passar a compor entre eles.
- Consertar a escrita (achados 20, 21, 22, 24). A proveniência **expõe** a cena
  corrompida; não a conserta.
- A checagem "total vs parcela", pelas razões acima.
