# Detalhe da proveniência no balão — plano de implementação

> **EXECUTADO E REVERTIDO em 2026-08-05.** A task foi implementada (17b7875) e
> desfeita no mesmo dia. O dono do projeto fez a pergunta que faltava — *"mas já
> mostramos os fatos abaixo da mensagem, não?"* — e ela derrubou a premissa
> deste plano.
>
> Dos sete campos do cartão, apenas o `indice` era novo: `sujeito` e `relacao`
> já viviam na chave do slot (`sujeito|relacao`), `valor` e a marca de superado
> estavam no resumo compacto, e `turno`/`unidade` estavam a um clique no painel
> do slot. Ficou no lugar uma linha: o `#índice` no resumo que já existia.
>
> O plano segue aqui como registro. Ver o spec para o relato completo.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Clicar no balão de resposta do demo abre um cartão por fato citado,
com os campos que a tela hoje descarta.

**Architecture:** Um arquivo, `demo/chat/pagina.html`. O dado já chega no
payload; a tela só ignora cinco dos oito campos. O cartão é construído JUNTO com
o bloco do turno e nasce oculto — o clique só alterna `hidden`.

**Tech Stack:** HTML/CSS/JS puro, sem dependências. É regra do demo.

**Spec:** `docs/superpowers/specs/2026-08-05-detalhe-da-proveniencia-no-balao-design.md`

## Global Constraints

- **Nenhuma dependência nova.** O demo é só stdlib no servidor e JS puro na
  página — regra declarada do projeto.
- **Nada no servidor, nada na biblioteca.** Só `demo/chat/pagina.html`.
- **Todo conteúdo dinâmico passa por `escapa()`, sem exceção.** O conteúdo vem
  de um LLM; um `escapa()` faltando é caminho de injeção. Inclui `indice` e
  `turno`, que são números — a regra só é auditável se não tiver exceção que
  precise ser julgada caso a caso. `escapa()` já coage com
  `String(texto ?? '')`, então não envolva em `String()` antes.
- **O detalhe é construído junto com o bloco, oculto** — não sob demanda.
  `desenhaTurno` registra os handlers de `rolaAteSlot`/`rolaAteTurno` uma vez só
  (`pagina.html:250-253`); um cartão criado depois do clique nasceria com links
  inertes.
- **Reusar as classes existentes** `.inspecao`, `.cab`, `.estado.atual`,
  `.estado.superado-tag`. Estilo novo só onde não houver equivalente.
- **O resumo compacto "respondeu com" continua visível.** O clique acrescenta,
  não substitui — a marca de valor SUPERADO precisa ficar à vista sem clique.
- Comentários em português.
- Commit em conventional commits, em português, sem atribuição. Termine com:
  `Claude-Session: https://claude.ai/code/session_01JzmMpm81RX1T5T8ceCgh5b`

## File Structure

| arquivo | responsabilidade |
|---|---|
| `demo/chat/pagina.html` | CSS do cartão, função que desenha um fato, montagem do bloco, handler do clique |

Uma task só: é uma mudança coesa num arquivo, que um revisor aceita ou rejeita
inteira. Dividir em "CSS" e "JS" criaria um estado intermediário sem
deliverable testável.

---

### Task 1: Cartão de fato citado, aberto pelo clique no balão

**Files:**
- Modify: `demo/chat/pagina.html` (CSS por volta da linha 90; `desenhaTurno` por
  volta das linhas 198-256)

**Interfaces:**
- Consumes: `registro.memoria.fatos[]`, já no payload de `POST /turno`, com os
  campos `indice` (int), `slot` (str), `sujeito` (str), `relacao` (str),
  `valor` (str), `corrente` (bool), `turno` (int), `unidade` (str).
- Produces: nada que outro código consuma.

- [ ] **Step 1: Acrescentar o CSS**

Em `demo/chat/pagina.html`, logo depois da linha
`.valor-item .estado.superado-tag { border: 1px solid var(--suave); color: var(--suave); }`
(por volta da linha 90), acrescentar:

```css
  /* --- detalhe da proveniência, aberto clicando no balão da resposta --- */
  .balao.ela.tem-detalhe { cursor: pointer; }
  .balao.ela.tem-detalhe:hover { border-color: var(--destaque); }
  .detalhe-fatos { margin-top: 8px; display: grid; gap: 8px; }
  /* `hidden` sozinho perde para `display: grid` — precisa da regra explícita */
  .detalhe-fatos[hidden] { display: none; }
  .fato-cartao .linha { display: flex; gap: 8px; font-size: 12.5px; margin-top: 3px; }
  .fato-cartao .rot { color: var(--suave); min-width: 64px; flex: none; }
  .fato-cartao .val-superado { text-decoration: line-through; color: var(--suave); }
```

- [ ] **Step 2: Acrescentar a função que desenha um fato**

Imediatamente antes de `function desenhaTurno(registro) {` (por volta da linha
198), acrescentar:

```javascript
function desenhaFatoCitado(f) {
  // Um cartão por fato que o leitor disse ter usado. Os cinco campos que o
  // resumo compacto não mostra estão aqui: índice, sujeito, relação, turno e
  // unidade. O índice é o número da linha que o MODELO viu na cena.
  const estado = f.corrente
    ? '<span class="estado atual">corrente</span>'
    : '<span class="estado superado-tag">superado</span>';
  const classeValor = f.corrente ? '' : ' class="val-superado"';
  // `escapa` já faz String(texto ?? '') por dentro, então número entra direto.
  return `<div class="inspecao fato-cartao">`
    + `<div class="cab">fato #${escapa(f.indice)}</div>`
    + `<div class="linha"><span class="rot">sujeito</span><span>${escapa(f.sujeito)}</span></div>`
    + `<div class="linha"><span class="rot">relação</span><span>${escapa(f.relacao)}</span></div>`
    + `<div class="linha"><span class="rot">valor</span>`
      + `<span${classeValor}>${escapa(f.valor)}</span> ${estado}</div>`
    + `<div class="linha"><span class="rot">origem</span><span>`
      + `turno <code class="link" data-turno="${escapa(f.turno)}">${escapa(f.turno)}</code>`
      + ` · unidade ${escapa(f.unidade)}`
      + ` · <code class="link" data-slot="${escapa(f.slot)}">${escapa(f.slot)}</code>`
      + `</span></div>`
    + `</div>`;
}
```

- [ ] **Step 3: Montar o detalhe junto com o bloco**

Em `desenhaTurno`, logo depois da constante `avisos` (a que termina com
`escapa(a.detalhe)).join(' · ')}</span></div>`;`), acrescentar:

```javascript
  // Construído JUNTO com o bloco e oculto, NÃO sob demanda: os handlers de
  // rolaAteSlot/rolaAteTurno são registrados uma vez só, no fim desta função.
  // Um cartão criado depois do clique nasceria com links inertes.
  const temDetalhe = !!(memoria && memoria.fatos && memoria.fatos.length);
  const detalhe = !temDetalhe ? ''
    : `<div class="detalhe-fatos" hidden>`
      + memoria.fatos.map(desenhaFatoCitado).join('') + `</div>`;
```

- [ ] **Step 4: Marcar o balão e inserir o detalhe**

Ainda em `desenhaTurno`, substituir a montagem do `innerHTML` por:

```javascript
  bloco.innerHTML =
    `<div class="balao eu">${escapa(registro.pergunta)}</div>${fatos}` +
    `<div class="balao ela${temDetalhe ? ' tem-detalhe' : ''}" style="margin-top:10px">` +
      `${escapa(registro.resposta)}</div>` +
    `${proveniencia}${detalhe}${avisos}` +
    `<div class="meta">${origem}</div>`;
```

A classe `tem-detalhe` só entra quando há fatos citados: um balão que parece
clicável e não responde é pior que um que não parece.

- [ ] **Step 5: Ligar o clique**

Em `desenhaTurno`, logo depois dos dois `bloco.querySelectorAll(...)` que
registram `rolaAteSlot` e `rolaAteTurno` (por volta das linhas 250-253), e
ANTES do `}` que fecha a função, acrescentar:

```javascript
  // Clique no balão abre e fecha o detalhe. Sem proteção contra links
  // internos: o detalhe é IRMÃO do balão, não filho, então um clique nele não
  // borbulha por aqui.
  const elDetalhe = bloco.querySelector('.detalhe-fatos');
  if (elDetalhe) {
    bloco.querySelector('.balao.ela').addEventListener('click', () => {
      elDetalhe.hidden = !elDetalhe.hidden;
    });
  }
```

- [ ] **Step 6: Verificar dirigindo o navegador**

A página não tem harness de teste JS e este plano **não cria um**. A verificação
é dirigir o navegador de verdade.

Suba o servidor e monte uma cena com supersessão:

```bash
python3 demo/chat/servidor.py --porta 8010 &
curl -s -m 300 http://127.0.0.1:8010/turno -H 'Content-Type: application/json' \
  -d '{"texto":"O orçamento de pesquisa é de R$ 150.000."}' -o /dev/null
curl -s -m 300 http://127.0.0.1:8010/turno -H 'Content-Type: application/json' \
  -d '{"texto":"O orçamento de pesquisa passou para R$ 180.000."}' -o /dev/null
curl -s -m 300 http://127.0.0.1:8010/turno -H 'Content-Type: application/json' \
  -d '{"texto":"Qual era o orçamento de pesquisa antes?"}' -o /dev/null
```

A terceira pergunta é por estado ANTERIOR de propósito: ela faz o leitor citar
um valor superado, que é o caso em que o cartão mostra a marca `superado`.

Depois rode este script com o python do anaconda, que é o que tem playwright
(`/home/loterio/anaconda3/bin/python3`):

```python
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome',
                          args=['--no-sandbox'])
    pg = b.new_page(viewport={'width': 1500, 'height': 1000})
    erros = []
    pg.on('pageerror', lambda e: erros.append(str(e)))
    pg.goto('http://127.0.0.1:8010', wait_until='networkidle')
    pg.wait_for_timeout(500)

    balao = pg.locator('.balao.ela.tem-detalhe').last
    print('balões clicáveis:', pg.locator('.balao.ela.tem-detalhe').count())
    print('balões inertes  :', pg.locator('.balao.ela:not(.tem-detalhe)').count())
    print('detalhe oculto antes do clique:',
          pg.locator('.detalhe-fatos').last.is_hidden())

    balao.click(); pg.wait_for_timeout(300)
    print('detalhe visível após 1o clique:',
          pg.locator('.detalhe-fatos').last.is_visible())
    print('cartões:', pg.locator('.fato-cartao').count())
    print('tem marca superado:', pg.locator('.estado.superado-tag').count() > 0)
    print('texto do 1o cartão:',
          pg.locator('.fato-cartao').first.inner_text().replace('\n', ' | '))
    pg.screenshot(path='detalhe_aberto.png', full_page=True)

    balao.click(); pg.wait_for_timeout(300)
    print('detalhe oculto após 2o clique:',
          pg.locator('.detalhe-fatos').last.is_hidden())

    inerte = pg.locator('.balao.ela:not(.tem-detalhe)').first
    inerte.click(); pg.wait_for_timeout(200)
    print('clique em balão inerte não abriu nada:',
          pg.locator('.detalhe-fatos:visible').count() == 0)

    print('erros de JS:', erros or 'nenhum')
    b.close()
```

Esperado: pelo menos um balão clicável e um inerte; oculto antes, visível
depois, oculto de novo; um cartão por fato citado; a marca `superado` presente
(a pergunta era sobre o passado); nenhum erro de JS.

**Olhe a captura `detalhe_aberto.png`.** Um cartão que renderiza mas fica
ilegível — texto sobrepondo, rótulo colado no valor — passa em toda asserção
acima e mesmo assim está errado.

Encerre o servidor de teste ao terminar:
```bash
pid=$(ss -ltnpH "sport = :8010" | grep -oE 'pid=[0-9]+' | head -1 | cut -d= -f2)
[ -n "$pid" ] && kill "$pid"
```

- [ ] **Step 7: Commit**

```bash
git add demo/chat/pagina.html
git commit -m "feat(demo): clicar na resposta abre o detalhe de cada fato citado"
```

---

## Notas para quem executa

- **Não crie harness de teste JS.** É decisão do desenho, não esquecimento.
- **Não esconda o resumo compacto.** A marca de valor SUPERADO vive nele e
  precisa ficar visível sem clique — foi a decisão explícita do dono.
- Se `escapa()` faltar em qualquer interpolação, é defeito: o conteúdo vem de
  um LLM. Isso vale também para `indice` e `turno`, que são números — não
  porque números sejam perigosos, mas porque a regra "tudo que entra no DOM
  passa por `escapa`" só é auditável se não tiver exceção que o revisor precise
  julgar caso a caso.
- `escapa()` já faz `String(texto ?? '')` por dentro, então **não** envolva
  número em `String()` antes: é redundante.
