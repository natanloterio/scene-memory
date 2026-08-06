# Proveniência da leitura — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fazer a leitura da cena devolver, junto com o texto, quais fatos a
compuseram — citados pelo modelo e conferidos pelo código.

**Architecture:** `render_scene` já numera os fatos que o modelo lê; hoje essa
numeração é jogada fora. Extraímos `scene_rows()` como fonte da numeração,
pedimos ao modelo que termine com `Used: 3, 7`, resolvemos os números contra as
linhas e verificamos estruturalmente o que dá para verificar (valor superado,
índice inexistente). `answer()` passa a devolver `Resposta`, que **herda de
`str`** para que nenhum call site existente precise mudar.

**Tech Stack:** Python 3, stdlib apenas no núcleo. pytest. Sem dependências
novas.

**Spec:** `docs/superpowers/specs/2026-08-05-proveniencia-da-leitura-design.md`

## Global Constraints

- **Só stdlib** no `scene_memory/`. Nenhuma dependência nova.
- **`render_scene()` tem de sair byte-idêntica** ao fim da Task 1. É a peça
  compartilhada com o caminho medido da pesquisa.
- **Nenhum call site existente pode ser editado para acomodar o TIPO novo**
  (Task 2). Se algum precisar, a tese do subclasse de `str` falhou — pare e
  reporte. Call sites: `scene_memory/eval/sq_route.py:105`,
  `scene_memory/eval/sq_reader.py:135`, `demo/chat/memoria.py:134`, e 8 testes.
- **Exceção declarada, e só ela:** a Task 5 muda o prompt do caminho default,
  e `tests/test_chat_demo.py` tem `assert cliente.systems == [SYSTEM]` —
  asserção que existe justamente para travar qual prompt é usado. Ela **tem**
  de ser atualizada na Task 5, deliberadamente. Isso é mudança de
  comportamento declarada, não acomodação de tipo. Qualquer OUTRO teste que
  precise mudar é sinal de problema.
- **Marcador da citação é `Used:`**, nunca `Facts:` — o prompt do leitor já
  começa com `f"Facts:\n{fatos}\n\n…"` e reusar a palavra colidiria.
- **`SYSTEM` é CONGELADO.** 24 arquivos em `results/extractor_experiment/`
  importam a constante direto (`from scene_memory.scene.answer import SYSTEM`),
  incluindo `sonda_e2e_canonica.py`, que reproduz o placar de **477/500 contra
  a Mastra**. Três dos seis indicadores estão EXATAMENTE no alvo — KU 76, user
  68, temporal 128 — ou seja, **margem zero**. `SYSTEM_CITED` é ADITIVO:
  derivado por `replace`, nunca substituindo. Congelado por hash na Task 3.
  Se algum dia alguém "simplificar" editando o `SYSTEM` no lugar, o placar da
  Mastra se move em silêncio.
- **Rodar testes com** `python3 -m pytest` a partir da raiz do repositório.
  O interpretador é o `.venv/bin/python3` do repo.
- Comentários e docstrings em português, seguindo o arquivo em que entram.
- Commits em conventional commits, em português, sem atribuição.

## File Structure

| arquivo | responsabilidade | tasks |
|---|---|---|
| `scene_memory/scene/answer.py` | numeração (`scene_rows`), prompt citado, parser, verificador | 1, 3, 4 |
| `scene_memory/memory.py` | `Resposta(str)`, fiação em `answer()` | 2, 5 |
| `scene_memory/__init__.py` | exportar os tipos novos no topo do pacote | 2, 4 |
| `tests/test_provenance.py` | **novo** — todos os testes deste plano | 1–5 |
| `demo/chat/memoria.py` | preencher `slot`/`turno_de_origem`, expor fatos | 7 |
| `demo/chat/servidor.py` | serializar a proveniência no `/turno` | 7 |
| `demo/chat/pagina.html` | mostrar os fatos citados, ligados aos slots | 7 |

Task 6 não escreve código: é a medição do portão.

---

### Task 1: `scene_rows` — a numeração deixa de se perder

**Files:**
- Modify: `scene_memory/scene/answer.py` (a função `render_scene`, hoje nas
  linhas 106-120)
- Test: `tests/test_provenance.py` (criar)

**Interfaces:**
- Consumes: `Scene`, `Slot`, `SlotValue`, `MemoryUnit` (já existentes).
  `Slot` tem `.subject`, `.relation`, `.key`, `.values`, `.current`.
  `SlotValue` tem `.obj`, `.display`, `.unit`. `MemoryUnit` tem `.id`, `.ts`.
- Produces: `SceneRow` (dataclass) e `scene_rows(scene, include_assistant=True)
  -> tuple[SceneRow, ...]`. As Tasks 4 e 5 dependem de `SceneRow.index`,
  `.slot_key`, `.subject`, `.relation`, `.display`, `.current`, `.ts`,
  `.unit_id`.

- [ ] **Step 1: Escrever o teste-ouro que trava `render_scene`**

Este teste passa ANTES da mudança. É teste de caracterização: existe para
provar que o refactor não mexeu numa vírgula.

Criar `tests/test_provenance.py`:

```python
"""Proveniência da leitura — a numeração, a citação e o verificador."""
from scene_memory.scene.answer import render_scene
from scene_memory.scene.scene import Scene
from scene_memory.types import MemoryUnit


def _cena_de_exemplo() -> Scene:
    """Dois slots, um deles com supersessão — o caso que interessa."""
    units = [MemoryUnit(id="t1", text="", ts=1),
             MemoryUnit(id="t2", text="", ts=2)]
    return Scene.from_multi(units, {
        "t1": [("projeto", "orçamento inicial", "r$ 1.000"),
               ("rafael", "cargo", "engenheiro")],
        "t2": [("projeto", "orçamento inicial", "r$ 2.000")]})


def test_render_scene_permanece_byte_identica():
    """Teste-ouro: `render_scene` é peça compartilhada com o caminho medido."""
    esperado = (
        "1. projeto orçamento inicial: r$ 1.000\n"
        "2. rafael cargo: engenheiro\n"
        "3. projeto orçamento inicial: r$ 2.000")
    assert render_scene(_cena_de_exemplo()) == esperado
```

- [ ] **Step 2: Rodar e confirmar que JÁ PASSA**

Run: `python3 -m pytest tests/test_provenance.py::test_render_scene_permanece_byte_identica -v`
Expected: PASS. Se falhar, a string esperada está errada — rode
`python3 -c "..."` para imprimir a saída real e corrija a constante do teste
ANTES de seguir. Não altere `render_scene` para fazer este teste passar.

- [ ] **Step 3: Escrever o teste que falha para `scene_rows`**

Acrescentar a `tests/test_provenance.py`:

```python
from scene_memory.scene.answer import scene_rows


def test_scene_rows_alinha_com_as_linhas_do_prompt():
    """O índice de cada registro é a linha que o modelo vê. Se desalinhar,
    a citação aponta para o fato errado — o defeito silencioso pior."""
    cena = _cena_de_exemplo()
    linhas = render_scene(cena).splitlines()
    registros = scene_rows(cena)
    assert len(registros) == len(linhas) == 3
    for registro, linha in zip(registros, linhas):
        assert linha.startswith(f"{registro.index}. ")
        assert linha == f"{registro.index}. {registro.subject} {registro.relation}: {registro.obj}"


def test_scene_rows_marca_o_corrente():
    """`corrente` sai de Slot.current por identidade, não por heurística."""
    registros = scene_rows(_cena_de_exemplo())
    orcamento = [r for r in registros if r.relation == "orçamento inicial"]
    assert [r.obj for r in orcamento] == ["r$ 1.000", "r$ 2.000"]
    assert [r.current for r in orcamento] == [False, True]
    assert all(r.current for r in registros if r.relation == "cargo")


def test_scene_rows_respeita_o_portao_do_assistente():
    units = [MemoryUnit(id="t1", text="", ts=1)]
    cena = Scene.from_multi(units, {
        "t1": [("user", "cidade", "lisboa"), ("assistant", "sugeriu", "porto")]})
    assert any(r.subject == "assistant" for r in scene_rows(cena))
    assert not any(r.subject == "assistant"
                   for r in scene_rows(cena, include_assistant=False))
```

- [ ] **Step 4: Rodar e confirmar a falha**

Run: `python3 -m pytest tests/test_provenance.py -v`
Expected: os três testes novos falham com
`ImportError: cannot import name 'scene_rows'`.

- [ ] **Step 5: Implementar**

Em `scene_memory/scene/answer.py`, acrescentar o import do topo se faltar
(`from dataclasses import dataclass`) e substituir a função `render_scene`
inteira por:

```python
@dataclass(frozen=True)
class SceneRow:
    """Uma linha da cena como o LEITOR a vê, com a origem preservada.

    `index` é 1-based e casa com a numeração do prompt: é o que torna a
    citação do modelo resolvível de volta para um fato concreto.
    """
    index: int
    slot_key: str
    subject: str
    relation: str
    obj: str
    display: str
    current: bool
    ts: int
    unit_id: str


def scene_rows(scene: Scene, include_assistant: bool = True) -> tuple[SceneRow, ...]:
    """A cena como registros numerados, na ordem em que o leitor os recebe.

    `render_scene` formata ISTO. Ter as duas coisas saindo da mesma função é o
    que garante que o número citado pelo modelo e o número renderizado sejam o
    mesmo número.
    """
    brutas = []
    for slot in scene.slots.values():
        if not include_assistant and slot.subject == "assistant":
            continue
        atual = slot.current
        for value in slot.values:
            brutas.append((value.unit.ts, slot, value, value is atual))
    # ordena SÓ por ts, como sempre: sort estável, empate mantém a ordem de
    # extração. Ordenar pela tupla inteira compararia Slot no desempate e
    # quebraria (ou reordenaria) — o teste-ouro existe por causa disto.
    brutas.sort(key=lambda bruta: bruta[0])
    return tuple(
        SceneRow(index=indice + 1, slot_key=slot.key, subject=slot.subject,
                 relation=slot.relation, obj=value.obj, display=value.display,
                 current=corrente, ts=ts, unit_id=value.unit.id)
        for indice, (ts, slot, value, corrente) in enumerate(brutas))


def render_scene(scene: Scene, include_assistant: bool = True) -> str:
    """The scene as compact numbered lines, every value in chronological order.

    include_assistant=False drops slots whose subject is the assistant — the
    read-side gate for user-fact questions (§3c). Default True keeps every
    published render byte-identical for v1-v4 scenes (which have no assistant
    slots anyway)."""
    return "\n".join(f"{row.index}. {row.subject} {row.relation}: {row.obj}"
                     for row in scene_rows(scene, include_assistant))
```

- [ ] **Step 6: Rodar tudo**

Run: `python3 -m pytest tests/test_provenance.py tests/test_core.py tests/test_scene_memory.py -q`
Expected: todos passam, incluindo o teste-ouro.

- [ ] **Step 7: Commit**

```bash
git add scene_memory/scene/answer.py tests/test_provenance.py
git commit -m "refactor(leitura): extrai scene_rows — a numeração que o prompt já tinha deixa de se perder"
```

---

### Task 2: `Resposta(str)` — o tipo muda, o comportamento não

**Files:**
- Modify: `scene_memory/memory.py` (a classe nova, e os dois `return` de
  `answer()`, hoje nas linhas 260 e 272)
- Modify: `scene_memory/__init__.py` (exportar `Resposta`)
- Test: `tests/test_provenance.py`

**Interfaces:**
- Consumes: nada da Task 1.
- Produces: `Resposta(texto, fatos=(), alertas=())`, com `.fatos` e `.alertas`.
  A Task 5 preenche os dois; aqui saem sempre vazios.

- [ ] **Step 1: Escrever os testes que falham**

Acrescentar a `tests/test_provenance.py`:

```python
import json

from scene_memory import Resposta, SceneMemory


class _LeitorFixo:
    """Cliente de leitura que devolve sempre a mesma coisa."""
    def __init__(self, saida): self.saida = saida
    def complete(self, system, user): return self.saida


def test_resposta_e_uma_string_de_verdade():
    """O eval compara, mede e serializa a resposta como string. Se qualquer
    uma dessas operações mudar, o tipo novo custou edição de call site —
    que é exatamente o que este desenho se propôs a evitar."""
    r = Resposta("porto")
    assert r == "porto"
    assert len(r) == 5
    assert json.dumps({"ans": r}) == '{"ans": "porto"}'
    assert isinstance(r, str)
    assert r.upper() == "PORTO"


def test_resposta_carrega_proveniencia():
    r = Resposta("porto", fatos=("f",), alertas=("a",))
    assert r.fatos == ("f",)
    assert r.alertas == ("a",)


def test_operacao_de_string_DESCARTA_a_proveniencia():
    """A armadilha do subclasse de `str`, documentada como teste para não
    virar surpresa: quem precisa da proveniência guarda o objeto ANTES de
    mexer no texto."""
    r = Resposta("  porto  ", fatos=("f",))
    limpo = r.strip()
    assert limpo == "porto"
    assert type(limpo) is str
    assert not hasattr(limpo, "fatos")


def test_answer_devolve_Resposta_sem_mudar_o_texto():
    cena = _cena_de_exemplo()
    saida = SceneMemory.for_scene(cena, _LeitorFixo("r$ 2.000")).answer("quanto?")
    assert saida == "r$ 2.000"
    assert isinstance(saida, Resposta)
    assert saida.fatos == ()          # ainda sem citação, esta é a Task 5
```

- [ ] **Step 2: Rodar e confirmar a falha**

Run: `python3 -m pytest tests/test_provenance.py -v -k resposta or answer`
Expected: falha com `ImportError: cannot import name 'Resposta'`.

- [ ] **Step 3: Implementar a classe**

Em `scene_memory/memory.py`, logo após a definição de `Recollection`:

```python
class Resposta(str):
    """O texto da leitura, com a proveniência do que o compôs.

    Herda de `str` DE PROPÓSITO: `answer()` é consumido pelo eval e por testes
    que comparam, medem e serializam o retorno como string. Trocar por uma
    dataclass obrigaria a editar todos eles — e o eval é o artefato medido.

    ATENÇÃO: operação de string devolve `str` PURO e DESCARTA `fatos` e
    `alertas`. `resposta.strip()` perde a proveniência. Quem precisa dela
    guarda o objeto antes de mexer no texto.
    """

    def __new__(cls, texto: str, fatos: tuple = (), alertas: tuple = ()):
        obj = super().__new__(cls, texto)
        obj.fatos = tuple(fatos)
        obj.alertas = tuple(alertas)
        return obj
```

- [ ] **Step 4: Fazer `answer()` devolvê-la**

Em `scene_memory/memory.py`, no método `answer`, trocar os dois pontos de
retorno. Linha ~260:

```python
        if not enumerate_totals:
            return Resposta(self._select_client.complete(SYSTEM_LEITOR, prompt))
```

Linha ~272:

```python
            bruto = cliente.complete(SYSTEM_LEITOR_ENUMERADO, prompt)
            return Resposta(recompute_total(bruto))
```

- [ ] **Step 5: Exportar no topo do pacote**

Em `scene_memory/__init__.py`, na linha que já importa de `.memory`:

```python
from .memory import Resposta, SceneMemory, Turn
```

Se o arquivo tiver `__all__`, acrescentar `"Resposta"` na lista.

- [ ] **Step 6: Rodar a suíte inteira**

Run: `python3 -m pytest tests/ -q`
Expected: tudo passa **sem nenhuma edição** nos testes existentes. Se algum
teste existente precisar mudar, PARE: a tese do subclasse falhou e o desenho
precisa voltar para a dataclass pura (opção 2 do spec).

- [ ] **Step 7: Commit**

```bash
git add scene_memory/memory.py scene_memory/__init__.py tests/test_provenance.py
git commit -m "feat(leitura): answer() devolve Resposta, que herda de str — tipo novo sem custo de call site"
```

---

### Task 3: `SYSTEM_CITED` e o parser da citação

**Files:**
- Modify: `scene_memory/scene/answer.py`
- Test: `tests/test_provenance.py`

**Interfaces:**
- Consumes: `SYSTEM` (já existe em `answer.py`).
- Produces: `SYSTEM_CITED: str` e
  `split_citation(bruto: str) -> tuple[str, tuple[int, ...]]`. A Task 5 usa
  os dois.

- [ ] **Step 1: Escrever os testes que falham**

```python
from scene_memory.scene.answer import SYSTEM, SYSTEM_CITED, split_citation


def test_SYSTEM_esta_congelado():
    """A constante que 24 sondas importam direto.

    `results/extractor_experiment/sonda_e2e_canonica.py` reproduz o placar de
    477/500 contra a Mastra lendo com ESTE prompt. Três dos seis indicadores
    estão exatamente no alvo — KU 76, user 68, temporal 128 —, margem zero.
    Editar o SYSTEM no lugar moveria o placar sem ninguém perceber. Este teste
    é o alarme: SYSTEM_CITED tem de ser ADITIVO.
    """
    import hashlib
    assert hashlib.sha256(SYSTEM.encode()).hexdigest() == (
        "30da960d9a211c7a0cacabf99a1284a896c6c370ca0d1e673c2c8cea65a96c44")


def test_system_cited_deriva_do_system_por_replace():
    """Mesmo mecanismo do SYSTEM_ENUMERATE: troca a última frase, não empilha
    um prompt novo por cima."""
    assert SYSTEM_CITED != SYSTEM
    assert "Used:" in SYSTEM_CITED
    assert SYSTEM_CITED.startswith(SYSTEM.split("Answer with ONLY")[0])


def test_system_cited_nao_usa_a_palavra_Facts_como_marcador():
    """O prompt do leitor já começa com 'Facts:'. Reusar a palavra faria o
    marcador de saída colidir com o cabeçalho de entrada."""
    assert "Facts:" not in SYSTEM_CITED


def test_split_citation_bem_formada():
    texto, indices = split_citation("porto\nUsed: 3, 7")
    assert texto == "porto"
    assert indices == (3, 7)


def test_split_citation_tolera_espaco_e_caixa():
    assert split_citation("porto\nused:  3 ,7  ")[1] == (3, 7)
    assert split_citation("porto\nUSED: 1")[1] == (1,)


def test_split_citation_ausente_preserva_o_texto_inteiro():
    texto, indices = split_citation("porto e lisboa")
    assert texto == "porto e lisboa"
    assert indices == ()


def test_split_citation_malformada_preserva_o_texto_inteiro():
    """Errar para o lado de NÃO mutilar a resposta."""
    texto, indices = split_citation("porto\nUsed: as duas primeiras")
    assert texto == "porto\nUsed: as duas primeiras"
    assert indices == ()


def test_split_citation_ignora_marcador_que_nao_e_a_ultima_linha():
    texto, indices = split_citation("Used: 1\nporto")
    assert texto == "Used: 1\nporto"
    assert indices == ()
```

- [ ] **Step 2: Rodar e confirmar a falha**

Run: `python3 -m pytest tests/test_provenance.py -v -k "cited or citation"`
Expected: `ImportError: cannot import name 'SYSTEM_CITED'`.

- [ ] **Step 3: Implementar**

Em `scene_memory/scene/answer.py`, depois de `SYSTEM_ENUMERATE`:

```python
# A variante que pede PROVENIÊNCIA. Troca a última frase do SYSTEM, como o
# SYSTEM_ENUMERATE faz — não empilha instrução nova por cima, porque empilhar
# já custou -15 em 156 aqui (ver o comentário do SYSTEM_ENUMERATE).
#
# O marcador é `Used:`, nunca `Facts:`: o prompt do leitor já começa com
# "Facts:\n…" e reusar a palavra faria o marcador de saída colidir com o
# cabeçalho de entrada.
SYSTEM_CITED = SYSTEM.replace(
    "Answer with ONLY the value, no explanation.",
    "Answer with ONLY the value, no explanation. Then add one final line, "
    "nothing after it, listing the numbers of the facts you used, exactly "
    "in this form: Used: 3, 7")

# Âncora no FIM (`\Z`): só a ÚLTIMA linha conta como citação. Com `^` em
# MULTILINE e `\Z`, um "Used: 1" no meio do texto não casa — e não deve casar,
# senão o parser mutila uma resposta que por acaso contenha a palavra.
_LINHA_CITACAO = re.compile(r"^[ \t]*used[ \t]*:[ \t]*([0-9][0-9 ,\t]*?)[ \t]*\Z",
                            re.IGNORECASE | re.MULTILINE)


def split_citation(bruto: str) -> tuple[str, tuple[int, ...]]:
    """Separa o texto da resposta da linha final de citação.

    Devolve `(texto, indices)`. Quando a linha não existe ou não casa o
    formato, devolve o bruto INTEIRO e nenhum índice: mutilar a resposta por
    causa de uma citação malformada seria trocar um defeito por outro pior.
    """
    # rstrip ANTES de casar: saída de modelo quase sempre termina em \n, e
    # `\Z` não perdoa. Sem isto, toda citação real seria lida como ausente.
    bruto = (bruto or "").rstrip()
    achado = _LINHA_CITACAO.search(bruto)
    if achado is None:
        return bruto.strip(), ()
    indices = tuple(int(n) for n in re.findall(r"\d+", achado.group(1)))
    return bruto[:achado.start()].strip(), indices
```

- [ ] **Step 4: Rodar**

Run: `python3 -m pytest tests/test_provenance.py -v`
Expected: todos passam.

- [ ] **Step 5: Commit**

```bash
git add scene_memory/scene/answer.py tests/test_provenance.py
git commit -m "feat(leitura): SYSTEM_CITED e o parser da linha Used: — citação separada do texto sem mutilar a resposta"
```

---

### Task 4: O verificador

**Files:**
- Modify: `scene_memory/scene/answer.py`
- Modify: `scene_memory/__init__.py`
- Test: `tests/test_provenance.py`

**Interfaces:**
- Consumes: `SceneRow` e `scene_rows` (Task 1).
- Produces: `FatoCitado`, `Alerta`, e
  `resolve_citations(indices: tuple[int, ...], rows: tuple[SceneRow, ...],
  texto: str) -> tuple[tuple[FatoCitado, ...], tuple[Alerta, ...]]`.
  A Task 5 chama isto.

- [ ] **Step 1: Escrever os testes que falham**

```python
from scene_memory.scene.answer import Alerta, FatoCitado, resolve_citations


def test_resolve_citacao_valida():
    linhas = scene_rows(_cena_de_exemplo())
    fatos, alertas = resolve_citations((3,), linhas, "r$ 2.000")
    assert len(fatos) == 1
    assert fatos[0].indice == 3
    assert fatos[0].valor == "r$ 2.000"
    assert fatos[0].corrente is True
    assert alertas == ()


def test_valor_superado_levanta_alerta_e_MANTEM_o_fato():
    """A checagem que motivou o desenho inteiro: o leitor citou um valor que
    a cena já supersedeu. É o caso do total de 2.110.000 no Mercúrio."""
    linhas = scene_rows(_cena_de_exemplo())
    fatos, alertas = resolve_citations((1,), linhas, "r$ 1.000")
    assert len(fatos) == 1 and fatos[0].corrente is False
    assert [a.codigo for a in alertas] == ["valor_superado"]
    assert "r$ 2.000" in alertas[0].detalhe        # aponta o corrente


def test_indice_inexistente_e_descartado():
    linhas = scene_rows(_cena_de_exemplo())
    fatos, alertas = resolve_citations((47,), linhas, "seja o que for")
    assert fatos == ()
    assert [a.codigo for a in alertas] == ["indice_invalido"]


def test_sem_citacao_levanta_alerta():
    linhas = scene_rows(_cena_de_exemplo())
    fatos, alertas = resolve_citations((), linhas, "porto")
    assert fatos == ()
    assert [a.codigo for a in alertas] == ["sem_citacao"]


def test_indices_repetidos_sao_deduplicados_preservando_ordem():
    linhas = scene_rows(_cena_de_exemplo())
    fatos, _ = resolve_citations((3, 1, 3), linhas, "r$ 2.000 e r$ 1.000")
    assert [f.indice for f in fatos] == [3, 1]


def test_valor_ausente_no_texto_e_informativo_nao_erro():
    """Paráfrase legítima não contém o valor cru. Informa, não acusa."""
    linhas = scene_rows(_cena_de_exemplo())
    _, alertas = resolve_citations((2,), linhas, "Ele é engenheiro de software.")
    assert [a.codigo for a in alertas] == ["valor_ausente_no_texto"]
```

- [ ] **Step 2: Rodar e confirmar a falha**

Run: `python3 -m pytest tests/test_provenance.py -v -k "resolve or superado or indice or citacao"`
Expected: `ImportError: cannot import name 'Alerta'`.

- [ ] **Step 3: Implementar**

Em `scene_memory/scene/answer.py`, depois de `split_citation`:

```python
@dataclass(frozen=True)
class FatoCitado:
    """Um fato que o leitor disse ter usado, resolvido contra a cena."""
    indice: int
    slot: str
    sujeito: str
    relacao: str
    valor: str
    corrente: bool
    turno: int
    unidade: str


@dataclass(frozen=True)
class Alerta:
    """O que o CÓDIGO contestou na citação do leitor.

    `codigo` é estável para teste asseverar; `detalhe` é para humano ler.
    """
    codigo: str
    detalhe: str


def resolve_citations(indices, rows, texto):
    """Resolve os números citados contra as linhas da cena, e confere.

    Confere só o que é estrutural — se o índice existe e se o valor citado é
    o corrente do slot. NÃO tenta julgar se o fato citado é o fato certo para
    a pergunta: isso exige semântica que o código não tem, e fingir que tem
    seria cometer aqui o mesmo erro que este verificador existe para expor.
    """
    por_indice = {linha.index: linha for linha in rows}
    correntes = {linha.slot_key: linha.display
                 for linha in rows if linha.current}
    fatos, alertas, vistos = [], [], set()

    if not indices:
        alertas.append(Alerta("sem_citacao",
                              "o leitor não citou fato nenhum"))

    for indice in indices:
        if indice in vistos:
            continue
        vistos.add(indice)
        linha = por_indice.get(indice)
        if linha is None:
            alertas.append(Alerta(
                "indice_invalido",
                f"citou #{indice}; a cena tem {len(rows)} linhas"))
            continue
        fatos.append(FatoCitado(
            indice=linha.index, slot=linha.slot_key, sujeito=linha.subject,
            relacao=linha.relation, valor=linha.display,
            corrente=linha.current, turno=linha.ts, unidade=linha.unit_id))
        if not linha.current:
            # A ressalva não é decoração. Medido (2026-08-05, gemma4:12b): à
            # pergunta "qual ERA o orçamento inicial?", o modelo citou o valor
            # superado — e citá-lo estava CERTO, porque o SYSTEM autoriza
            # ("unless the question asks about a past/previous state"). Sem a
            # ressalva, o alerta acusa a resposta correta. Distinguir presente
            # de passado é a semântica que este verificador recusa ter, então
            # o conserto é dizer o que se sabe, não adivinhar o resto.
            alertas.append(Alerta(
                "valor_superado",
                f"#{linha.index} '{linha.relation}' = {linha.display}; "
                f"o corrente é {correntes.get(linha.slot_key)!r}. "
                f"Esperado quando a pergunta é sobre estado anterior."))
        if linha.display.lower() not in (texto or "").lower():
            alertas.append(Alerta(
                "valor_ausente_no_texto",
                f"#{linha.index} = {linha.display!r} não aparece na resposta "
                f"(paráfrase é legítima; isto é informação, não erro)"))
    return tuple(fatos), tuple(alertas)
```

- [ ] **Step 4: Exportar no topo do pacote**

Em `scene_memory/__init__.py`, acrescentar:

```python
from .scene.answer import Alerta, FatoCitado, SceneRow, scene_rows
```

Se houver `__all__`, acrescentar `"Alerta"`, `"FatoCitado"`, `"SceneRow"`,
`"scene_rows"`.

- [ ] **Step 5: Rodar**

Run: `python3 -m pytest tests/ -q`
Expected: tudo passa.

- [ ] **Step 6: Commit**

```bash
git add scene_memory/scene/answer.py scene_memory/__init__.py tests/test_provenance.py
git commit -m "feat(leitura): verificador da citação — acusa valor superado e índice inexistente, recusa julgar semântica"
```

---

### Task 5: Fiação — `answer()` passa a citar

**Files:**
- Modify: `scene_memory/memory.py` (o método `answer`, linhas ~244-275)
- Test: `tests/test_provenance.py`

**Interfaces:**
- Consumes: `SYSTEM_CITED`, `split_citation`, `resolve_citations`,
  `scene_rows` (Tasks 1, 3, 4); `Resposta` (Task 2).
- Produces: `answer()` com proveniência preenchida. A Task 7 consome
  `.fatos` e `.alertas`.

**Este é o único passo que muda comportamento.** É o que passa pelo portão da
Task 6.

- [ ] **Step 1: Escrever os testes que falham**

```python
def test_answer_preenche_a_proveniencia():
    cena = _cena_de_exemplo()
    leitor = _LeitorFixo("r$ 2.000\nUsed: 3")
    saida = SceneMemory.for_scene(cena, leitor).answer("quanto?")
    assert saida == "r$ 2.000"                  # a citação NÃO vaza no texto
    assert [f.indice for f in saida.fatos] == [3]
    assert saida.fatos[0].corrente is True
    assert saida.alertas == ()


def test_answer_acusa_valor_superado_do_caso_mercurio():
    """O caso real: o leitor soma usando o orçamento inicial SUPERADO."""
    cena = _cena_de_exemplo()
    leitor = _LeitorFixo("r$ 1.000\nUsed: 1")
    saida = SceneMemory.for_scene(cena, leitor).answer("qual o orçamento?")
    assert saida == "r$ 1.000"
    assert [a.codigo for a in saida.alertas] == ["valor_superado"]


def test_answer_sem_citacao_preserva_texto_e_avisa():
    cena = _cena_de_exemplo()
    saida = SceneMemory.for_scene(cena, _LeitorFixo("sei lá")).answer("quanto?")
    assert saida == "sei lá"
    assert [a.codigo for a in saida.alertas] == ["sem_citacao"]
```

- [ ] **Step 2: Rodar e confirmar a falha**

Run: `python3 -m pytest tests/test_provenance.py -v -k "preenche or mercurio or sem_citacao"`
Expected: falham — `saida.fatos` está vazio, e o texto ainda traz a linha
`Used: 3`.

- [ ] **Step 3: Trocar os imports em `memory.py`**

Linhas 37-39, acrescentar o que falta:

```python
from .scene.answer import SYSTEM as SYSTEM_LEITOR
from .scene.answer import SYSTEM_CITED as SYSTEM_LEITOR_CITADO
from .scene.answer import SYSTEM_ENUMERATE as SYSTEM_LEITOR_ENUMERADO
from .scene.answer import (recompute_total, render_scene, resolve_citations,
                           scene_rows, split_citation, wants_assistant_facts)
```

- [ ] **Step 4: Implementar a fiação**

No método `answer`, substituir o corpo a partir de `fatos = render_scene(...)`:

```python
        cena_lida = self._scene_for(clean)
        linhas = scene_rows(cena_lida, include_assistant=incluir)
        fatos = render_scene(cena_lida, include_assistant=incluir)
        prompt = f"Facts:\n{fatos}\n\nQuestion: {clean}\nAnswer:"
        if not enumerate_totals:
            bruto = self._select_client.complete(SYSTEM_LEITOR_CITADO, prompt)
            return self._com_proveniencia(bruto, linhas)
        cliente = self._select_client
        tinha_teto = getattr(cliente, "num_predict", None)
        try:
            if hasattr(cliente, "num_predict"):
                cliente.num_predict = max(tinha_teto or 0, 1024)
            bruto = cliente.complete(SYSTEM_LEITOR_ENUMERADO, prompt)
            # SEM citação e SEM resolução no caminho enumerado: o
            # SYSTEM_ENUMERATE não pede citação, então rodar o parser aqui só
            # geraria um alerta `sem_citacao` em toda pergunta agregativa — e
            # arriscaria cortar uma linha que por acaso casasse o marcador.
            return Resposta(recompute_total(bruto))
        finally:
            if tinha_teto is not None:
                cliente.num_predict = tinha_teto

    def _com_proveniencia(self, bruto: str, linhas) -> "Resposta":
        """Separa a citação do texto e resolve os índices contra a cena."""
        texto, indices = split_citation(bruto)
        citados, alertas = resolve_citations(indices, linhas, texto)
        return Resposta(texto, citados, alertas)
```

Atenção: `render_scene` e `scene_rows` têm de receber a MESMA cena
(`cena_lida`) e o MESMO `include_assistant`, senão os índices desalinham. Por
isso `self._scene_for(clean)` é chamado uma vez e guardado.

O caminho enumerado segue usando `SYSTEM_LEITOR_ENUMERADO`, **sem** citação:
empilhar citação sobre o procedimento de enumeração é exatamente o
empilhamento que custou -15 em 156. A proveniência do caminho agregativo fica
para depois do portão.

- [ ] **Step 5: Atualizar a asserção que trava o prompt — mudança declarada**

`tests/test_chat_demo.py`, no
`test_pergunta_agregativa_usa_leitura_enumerada`, tem:

```python
    memoria.answer("what is the budget?")
    assert cliente.systems == [SYSTEM]
```

Esse teste existe para travar QUAL prompt o caminho default usa. A Task 5 muda
isso de propósito. Trocar por:

```python
    from scene_memory.scene.answer import SYSTEM_CITED
    memoria.answer("what is the budget?")
    assert cliente.systems == [SYSTEM_CITED]
```

E acrescentar o import de `SYSTEM_CITED` junto de `SYSTEM_ENUMERATE`.

**Correção (2026-08-05):** uma versão anterior deste passo mandava manter
`SYSTEM` importado "porque a asserção do caminho enumerado ainda o referencia".
Isso era FALSO — aquela asserção referencia `SYSTEM_ENUMERATE`. Depois desta
task, `SYSTEM` não é usado nem no teste nem em `memory.py` (onde o alias
`SYSTEM_LEITOR` também fica morto, porque o caminho default passa a usar
`SYSTEM_LEITOR_CITADO`). Os dois imports mortos saem.

Esta é a **única** edição de teste existente autorizada por este plano. Se
outro teste quebrar, pare e reporte.

- [ ] **Step 6: Rodar**

Run: `python3 -m pytest tests/ -q`
Expected: tudo passa. Os demais stubs devolvem texto sem citação e continuam
passando: o texto é preservado, e o alerta `sem_citacao` que aparece junto
ninguém inspeciona.

- [ ] **Step 7: Commit**

```bash
git add scene_memory/memory.py tests/test_provenance.py tests/test_chat_demo.py
git commit -m "feat(leitura): answer() cita e o código confere — proveniência preenchida no caminho default"
```

---

### Task 6: O portão — medir antes de aceitar

**Files:** nenhum. Esta task produz um número e uma decisão.

**Interfaces:**
- Consumes: tudo das Tasks 1-5.
- Produces: um veredito registrado em `results/` e no spec.

- [ ] **Step 1: Registrar o número congelado de referência**

Antes de rodar, anotar o número atual do `scene-read` em `lme_heldout_s` a
partir de `results/prereg_sceneread_heldout.json`. Este é o alvo de
comparação; não rodar nada antes de tê-lo escrito.

- [ ] **Step 2: Rodar o eval com a citação ligada**

```bash
python3 -m scene_memory.cli scene-read --dataset lme_heldout_s \
    --resolver-model ollama:gemma4:12b --reader-model ollama:gemma4:12b \
    --version v4 --extract-passes 2
```

Isto leva horas. O cache de extração é compartilhado, então a escrita não
re-roda; o custo é a leitura das 422 perguntas.

- [ ] **Step 3: Comparar pareado**

Comparação **por pergunta, dentro do mesmo cache de extração**, como manda
`docs/prereg-heldout.md`. Banda de variância pela subamostra pré-fixada (as
primeiras 150 perguntas na ordem do dataset, seeds 1042/1043). Efeito mínimo
detectável estimado: ~4-5 pontos com n=422.

- [ ] **Step 4: Decidir, e a decisão NÃO é do implementador**

- **Se não cair além da banda:** a citação fica como default. Registrar o
  número novo no spec e em `results/`.
- **Se cair:** PARE. Leve o número ao dono do projeto. As opções são aceitar
  o preço ou recuar a citação para opt-in mantendo `Resposta` no default. A
  escolha de "vira o default" foi dele; só um número deveria mudá-la.

- [ ] **Step 5: Commit do resultado**

```bash
git add results/ docs/superpowers/specs/2026-08-05-proveniencia-da-leitura-design.md
git commit -m "test(leitura): portão do prereg para a citação — <resultado>"
```

---

### Task 7: O demo consome a proveniência

**Files:**
- Modify: `demo/chat/memoria.py` (a dataclass `Resposta` e o método `responde`)
- Modify: `demo/chat/servidor.py` (o dicionário `memoria` em `Sessao.processa`)
- Modify: `demo/chat/pagina.html` (`desenhaTurno`)

**Interfaces:**
- Consumes: `Resposta.fatos` e `.alertas` da biblioteca (Task 5).
- Produces: nada que outra task use.

- [ ] **Step 1: Escrever o teste que falha**

Em `tests/test_chat_demo.py`, acrescentar:

```python
def test_demo_expoe_a_proveniencia_da_leitura(tmp_path, monkeypatch):
    """O `Resposta` do demo tinha slot/turno_de_origem fixos em None desde que
    a leitura virou cena-inteira (achado 13). Com a proveniência, o demo passa
    a saber de onde a resposta veio — agora podendo apontar vários fatos."""
    import memoria as memoria_demo

    class ClienteFalso:
        model = "falso"
        seed = 0
        num_predict = 32

        def complete(self, system, user):
            # a leitura é a única chamada cujo prompt tem "Question:"
            if "Question:" in user:
                return "porto\nUsed: 1"
            return '{"s": "user", "r": "cidade", "o": "porto"}'

    # MemoriaDeConversa constrói o cliente por dentro (via make_client), então
    # a única costura para injetar um falso é o próprio make_client. Que isto
    # seja necessário É a fricção de API — anotar como achado se incomodar.
    monkeypatch.setattr(memoria_demo, "make_client",
                        lambda *args, **kwargs: ClienteFalso())
    mem = memoria_demo.MemoriaDeConversa(tmp_path, chave_da_conversa="t")
    mem.registra_turno("eu moro no porto.")

    resposta = mem.responde("onde eu moro?")
    assert resposta.valor == "porto"
    assert len(resposta.fatos) == 1
    assert resposta.fatos[0].relacao == "cidade"
    assert resposta.fatos[0].corrente is True
```

O `import memoria as memoria_demo` funciona porque `tests/test_chat_demo.py`
já põe `demo/chat` no `sys.path` — é assim que ele importa `AGREGATIVA` no
teste do achado 19. Confirme que o import de topo do arquivo já faz isso; se
não fizer, copie a linha de `sys.path` do teste vizinho.

Ao rodar pela primeira vez, confira a condição `"Question:" in user`: se o
`split_utterance` também produzir um prompt com essa marca, troque a condição
por algo que separe as duas chamadas sem ambiguidade (por exemplo, checar se
`system` é o `SYSTEM_CITED`).

- [ ] **Step 2: Rodar e confirmar a falha**

Run: `python3 -m pytest tests/test_chat_demo.py -v -k proveniencia`
Expected: FAIL — `Resposta` do demo não tem campo `fatos`.

- [ ] **Step 3: Levar a proveniência para o `Resposta` do demo**

Em `demo/chat/memoria.py`, acrescentar o campo à dataclass:

```python
    fatos: tuple = ()
    alertas: tuple = ()
```

E no método `responde`, no ramo sem filtros, trocar a construção final por:

```python
        valor = (texto or "").strip() or None
        return Resposta(valor=valor, slot=None, turno_de_origem=None,
                        abstencao=valor is None,
                        fatos=getattr(texto, "fatos", ()),
                        alertas=getattr(texto, "alertas", ()),
                        indice_utilizado="enumerar_total" if (filtros is None
                            and valor and agregativa) else None)
```

`getattr` com default porque `texto` pode ter virado `str` puro se alguém
mexer nele antes — a armadilha documentada na Task 2.

- [ ] **Step 4: Serializar no servidor**

Em `demo/chat/servidor.py`, no dicionário `"memoria"` de `Sessao.processa`,
acrescentar duas chaves:

```python
                            "fatos": [vars(f) for f in resposta.fatos],
                            "alertas": [vars(a) for a in resposta.alertas],
```

- [ ] **Step 5: Mostrar na página**

Em `demo/chat/pagina.html`, dentro de `desenhaTurno`, depois da linha que monta
`origem`, acrescentar um bloco que rende os fatos citados como links de slot
(reusando `data-slot`, que `rolaAteSlot` já trata) e os alertas em destaque.

```javascript
  const proveniencia = !memoria || !memoria.fatos || !memoria.fatos.length
    ? ''
    : `<div class="fatos">respondeu com:<ul>${memoria.fatos.map(f =>
        `<li><code class="link" data-slot="${escapa(f.slot)}">${escapa(f.slot)}</code>`
        + ` · ${escapa(f.valor)}`
        + (f.corrente ? '' : ' <span class="parcial">— valor SUPERADO</span>')
        + `</li>`).join('')}</ul></div>`;
  const avisos = !memoria || !memoria.alertas || !memoria.alertas.length
    ? ''
    : `<div class="meta"><span class="parcial">${memoria.alertas.map(a =>
        escapa(a.detalhe)).join(' · ')}</span></div>`;
```

E incluir `${proveniencia}${avisos}` no `bloco.innerHTML`, logo após o balão da
resposta.

- [ ] **Step 6: Rodar os testes e o demo**

Run: `python3 -m pytest tests/ -q`
Expected: tudo passa.

Depois, subir o demo e conferir na tela:

```bash
python3 demo/chat/servidor.py
```

Fazer uma afirmação e uma pergunta; a resposta tem de mostrar os fatos citados,
clicáveis até o slot.

- [ ] **Step 7: Commit**

```bash
git add demo/chat/memoria.py demo/chat/servidor.py demo/chat/pagina.html tests/test_chat_demo.py
git commit -m "feat(demo): painel mostra a proveniência da resposta e marca valor superado"
```

---

## Notas para quem executa

- **A Task 6 é um portão, não um passo.** Não siga para a 7 com o eval em
  queda sem falar com o dono do projeto.
- **A Task 2 é o teste da tese central.** Se algum teste existente precisar de
  edição ali, o desenho errou e a correção é voltar para a dataclass pura —
  não é ajustar o teste.
- **O teste-ouro da Task 1 não é burocracia.** `render_scene` alimenta o
  caminho medido da pesquisa; uma vírgula a mais invalida comparação com
  número já publicado.
