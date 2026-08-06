# Achados de API — o que o demo descobriu consumindo a biblioteca de fora

O chat em `demo/chat/` existe como **instrumento**: é o primeiro consumidor do
`scene_memory` escrito de fora, sob a regra de importar só do topo do pacote.
Cada vez que ele precisou descer abaixo dessa linha, ou contornar um
comportamento, virou um item aqui. Esta lista é o insumo do redesenho do
`__init__.py` — cada achado nasceu de um uso real, não de especulação.

Estado em 27/07/2026, contra o commit `ab84f85`.

> Original em português — é aqui que achado novo se escreve primeiro. A tradução
> para inglês está em [`ACHADOS.md`](ACHADOS.md); onde as duas divergirem, esta
> vale.

## O que está certo (não mexer)

- **O cliente de LLM é duck-typed.** Basta expor `.complete(system, user)`,
  `.model` e `.seed`. A bancada de replay (`eval/bancada_replay.py`) já explora
  isso com um cliente que recusa chamadas, e funciona. "Traga seu próprio LLM"
  já é verdade — falta declarar (ver achado 4).
- **`repair_triples` devolve dicionário novo**, sem mutar o cache do chamador.
  O demo depende disso para reconstruir a cena a cada turno.
- **A `Scene` já é inspecionável de fábrica**: `slots`, `slot.current`,
  `slot.superseded`, `conflicts()`, `open_slots()`, `stats()`. O painel do demo
  é quase só serialização disso. Esta parte está pronta para consumidor.

## Achados

### 1. O tipo de entrada não era exportado — RESOLVIDO
`extract_session_facts` recebe `list[MemoryUnit]`, e `MemoryUnit` está em
`scene_memory.types`. Não existia caminho público para construir a entrada da
única função pública.

**Resolvido por eliminação:** `SceneMemory.remember(texto)` recebe TEXTO e monta
a unidade — id, ts e falante — por dentro. Consumidor nenhum precisa mais
conhecer o tipo.

### 2. A leitura não era pública — RESOLVIDO
O `__init__` exporta `Scene` e `extract_session_facts` — como *escrever*. Nada
sobre como *perguntar*. `resolve_query_llm_select` está em
`scene_memory.scene.query`. A biblioteca publicava metade do ciclo.

**Resolvido:** `SceneMemory.ask(pergunta)` devolve uma `Recollection` com o
valor legível, o valor que o matcher veria, o slot e o turno de origem.

**Revisto depois:** era o método errado para publicar. `ask()` resolve UM slot,
e nada na assinatura dizia isso — pergunta cuja resposta atravessa dois fatos
recebia meia resposta com cara de resposta inteira. Pior: ele ficava ao lado de
`FactStore.recall()` (que nem chama modelo) e de `answer_from_scene()` (que lê a
cena inteira e é de onde saem TODOS os números medidos — `eval/` não chama
nenhum outro). Três caminhos públicos, três comportamentos, nenhuma pista de
qual escolher. Os dois primeiros viraram `_ask` e `_recall`; a leitura pública é
`SceneMemory.answer(pergunta)` — método da memória, não da cena, porque só ela
sabe rodar a segunda extração e aplicar o portão.

### 3. Os mecanismos aceitos estavam fora do caminho público — RESOLVIDO
Todo o ganho da pesquisa (composição por falante, coalescências, reparo de
oração, recomposição da enumeração — de 13.7% a 29.6%) está em `repair_triples`
(`scene_memory/scene/value_repair.py`), aplicado dentro de `_retrieve_scene`,
função **privada do harness de eval**. Quem seguir a API pública documentada
monta a cena com `Scene.from_multi(units, facts)` e recebe o pipeline de antes
da pesquisa toda, sem aviso.

**Resolvido:** `build_scene(units, triples)` (`scene_memory/scene/assembly.py`,
exportado no topo) monta a cena já reparada, e `_retrieve_scene` passou a
chamá-lo — um caminho só, medido, para dentro e para fora. `Scene.from_multi`
continua sendo o construtor CRU, e deve: o multi-hop tem cena pré-registrada e
não pode receber o reparo.

Verificado sem LLM, que é o que remove a dúvida: as cenas montadas pelos dois
caminhos são idênticas em **422 de 422**, slot a slot, valor a valor.

### 4. O protocolo do cliente era implícito — RESOLVIDO
Não havia `Protocol` declarando o contrato, e `make_client` só conhecia
`ollama:`, `openai:` e `echo` — plugar outro provedor exigia engenharia reversa
do extrator.

**Resolvido:** `scene_memory/client.py` declara `LLMClient` e o que é
obrigatório (`model`, `complete`) contra o que é honrado se existir (`seed`,
`num_predict` — o `OpenAIClient` não tem nenhum dos dois e funciona).
`check_client` valida na fronteira, com o que falta nomeado, em vez de estourar
um AttributeError no meio da montagem do cache; `SceneMemory` o chama na
construção. `register_client(esquema, factory)` abre a fábrica, e
`make_client` passou a ser público.

### 5. O cache era tudo-ou-nada, e o default não é instalável — RESOLVIDO
`extract_session_facts` cacheia por arquivo `(cache_key, version, passes,
model)`. Se o arquivo existe, ele é devolvido **inteiro** e as unidades novas
são **ignoradas em silêncio**. Um chat que passe a lista crescente de turnos com
uma chave fixa congela a memória no primeiro turno e nunca reclama.

**Resolvido:** `extract_session_facts` passou a extrair só as unidades que
faltam, mesclando no arquivo existente. E preserva a ancoragem: a extração v3/v4
é GUIADA — cada unidade recebe um menu dos rótulos já vistos —, então o menu é
reconstruído a partir do cache antes de extrair as novas. Sem isso, cada turno
sairia com menu vazio e o extrator inventaria rótulo novo para fato já nomeado.

Foi exatamente esse o bug do demo enquanto ele extraía turno a turno com uma
chave por turno: "me mudei para o Porto" criava `user|location` em vez de
atualizar `user|residence`. Com o menu preservado, o turno passou a escrever
`residence · porto` e a supersessão aconteceu — o achado 9 desaparece no caso
entre turnos (permanece quando o extrator emite os dois rótulos na MESMA
unidade, como `name` e `nome` juntos).

Medido: nas 422 do dev set o cache já cobre tudo (422 de 422), então o caminho
do eval devolve o cache inteiro como antes, byte a byte.

Somado: `_CACHE` default aponta para `<repo>/data/session_facts`, resolvido a
partir do arquivo do módulo. Instalado como wheel esse caminho não é gravável —
o próprio docstring do `ingest` já admite.

### 6. O cliente era afinado para extração e truncava geração — RESOLVIDO
`OllamaClient` tem `num_predict=32`, dimensionado para devolver triplas. Reusá-lo
para gerar a frase de resposta cortava no meio, sem erro nenhum.

**Resolvido:** `make_client(spec, max_tokens=...)`. O nome do teto é problema da
biblioteca, não de quem chama — Ollama diz `num_predict`, OpenAI diz
`max_tokens`, e `set_token_budget` acha o que existir. Pedir teto a um provedor
que não modela nenhum é **erro**, não no-op: ignorar em silêncio devolveria
exatamente a frase truncada que o parâmetro existe para evitar.

O default continua o de extração, de propósito — é o caminho medido. Quem vai
gerar texto pede o teto explicitamente.

### 7. A biblioteca não separava o que se escreve do que se pergunta — RESOLVIDO
Num chat, o mesmo texto é turno de conversa *e* possível pergunta. **Pergunta
não afirma nada**, mas o extrator não sabe disso e inventa fato a partir dela.

Observado ao vivo, e é destrutivo:

| turno | texto | tripla escrita |
|---|---|---|
| 1 | "Olá, eu me chamo natan" | `(user, name, natan)` |
| 2 | "eu me chamo loterio" | `(user, name, loterio)` |
| 3 | "e como que se chama meu nome?" | `(user, name, **não informado**)` |

No turno 4 o `não informado` era o valor **corrente** do slot, com `natan` e
`loterio` empurrados para o histórico: a memória passou a responder *"Você não
informou o seu nome"* com uma coisa que ela mesma inventou.

Mitigar respondendo contra a cena anterior ao turno não resolve — só adia o
estrago em um turno. A correção é na causa: o demo passou a ingerir **apenas a
parte assertiva** do turno (corte por pontuação, não por
vocabulário), então `"Fui ao médico ontem. O que você acha?"` ainda escreve a
ida ao médico e turno que é só pergunta não chega a chamar o modelo.

E pontuação não basta. `"me mudei para porto, onde eu moro?"` é **uma frase
só** — o corte a lê como pergunta pura e a mudança para o Porto se perde. Não
há regra de pontuação que resolva, e lista de palavras interrogativas seria a
tabela de keywords que a pesquisa já provou ser overfit. O demo passou a chamar
o próprio modelo como árbitro, só nos turnos que a pontuação
marca como duvidosos, com duas guardas: se o árbitro devolver texto que não
está no original, ou se falhar, o turno conta como pergunta pura — perde-se uma
afirmação, nunca se escreve invenção.

**Resolvido na biblioteca** (`scene_memory/scene/utterance.py`, exportado como
`split_utterance` / `Utterance`): separar afirmação de pergunta exigiu um
módulo, uma chamada opcional de LLM e onze testes, e é pré-requisito de QUALQUER
consumidor conversacional — sem isso todo mundo reimplementaria, provavelmente
sem perceber que precisava. O demo apagou as suas duas cópias locais e passou a
consumir do topo do pacote, que é a prova de que o achado fechou.

Sem cliente, `split_utterance` é só a pontuação: determinístico, sem custo, e
correto na maioria dos turnos. Com cliente, os ambíguos vão ao árbitro. Nada no
caminho medido da pesquisa importa o módulo, então o protocolo congelado segue
intocado — é adição, não mudança.

No eval o problema não existe porque corpus e query são separados por
construção — mais um caso em que o benchmark protege o pipeline de uma entrada
que qualquer consumidor real produz no primeiro minuto.

### 8. O valor do slot era otimizado para o matcher, não para exibição — RESOLVIDO
`repair_triples` concatena ao valor os modificadores da oração de origem. Isso
sobe a acurácia contra o `obj_match` lexical do benchmark, mas o que sai é:

```
user|residence -> "lisboa; eu moro em lisboa e trabalho como engenheiro de software."
```

Nenhum consumidor mostra isso a um usuário.

**Resolvido:** `SlotValue` passou a carregar os dois. `obj` é o valor
enriquecido, que o matcher vê e que nada mudou; `display` é o núcleo que o
extrator copiou. O pareamento é POSICIONAL, feito no `build_scene` — não por
recorte do separador, porque 0.56% dos objetos já saem da extração com '; '
dentro e cortar ali truncaria valor legítimo. Medido em 6.080 valores: 90.6%
têm enriquecimento, e em 100% deles o núcleo é prefixo exato do `obj`.

    exibe  'home office'
    casa   "home office; i've recently converted my guest room into a home office"

Nada em `scene_memory/` lê `display` ou `core` — o eval só lê `obj`. A mudança é
estruturalmente incapaz de mover qualquer número medido.

### 9. Slot partido: relação renomeada não supersede
O caso mais interessante, reproduzido numa conversa de 5 turnos:

| turno | texto | efeito na cena |
|---|---|---|
| 1 | "Eu moro em Lisboa…" | cria `user\|residence = lisboa` |
| 3 | "Na verdade me mudei para o Porto…" | cria `user\|location = porto` — **slot novo** |

O extrator nomeou a mesma relação de dois jeitos, então não houve supersessão: a
cena guarda os dois como fatos correntes. E o resultado depende da formulação da
pergunta:

- *"Onde eu moro agora?"* → **Porto** (`user|location`, turno 3) ✅
- *"Qual é a minha cidade de residência?"* → **Lisboa** (`user|residence`, turno 1) ❌

Mesma conversa, mesmo fato, duas respostas contraditórias. O merge de irmãos do
`merged_pool` não salva porque decide por Jaccard dos tokens da relação, e
`residence` e `location` não compartilham nenhum.

Isto não é bug do demo: é exatamente a fronteira que o loop `melhoria-leitor`
persegue, e a hipótese que atacava isso (coeficiente de cobertura, l3c4/l3c5) foi
a que não passou. Vale como caso de teste vivo para o próximo lote — muito mais
legível que um id do LongMemEval.

### 10. Seis parâmetros de protocolo crus, em duas assinaturas — RESOLVIDO
`version`, `passes`, `assistant_version` na escrita; `merge_sim`, `prev_aware`,
`strict` na leitura. Ninguém de fora sabe o que é `v4` ou `a1`.

**Resolvido:** `SceneMemory` tem todos como keyword-only com o protocolo
congelado por default — quem não souber o que está fazendo não escolhe nada, e
mudar continua sendo decisão explícita.

### 11. A composição por falante (`a1`) era inalcançável — RESOLVIDO
Ela é condicional à pergunta (`wants_assistant_facts`) e vivia dentro de
`_retrieve_scene`. Um consumidor não tinha como ativá-la sem reimplementar a
lógica do harness, e portanto rodava um write-side diferente do medido — a
biblioteca prometia "o pipeline da pesquisa" e entregava quase isso.

**Resolvido:** `SceneMemory._scene_for(pergunta)` espelha o `_retrieve_scene`.
Quando a pergunta se dirige ao assistente, uma segunda extração (versão `a1`)
é unida à primeira e a cena é remontada. A união é de LEITURA e condicional de
propósito: render assistente em toda cena triplicou o texto e derrubou as
perguntas sobre o usuário (0.641 -> 0.590 medido).

**Limite declarado:** o portão default é regex em INGLÊS
(`you|your|yours|assistant`), portado verbatim e medido lá (0/336 ativações fora
da classe alvo). Numa conversa em português ele **nunca dispara** — daí o
parâmetro `assistant_gate`, para quem precisa de outro idioma. Mudar o default
mudaria a medição congelada, então ele fica como está.

Achado de higiene no caminho: `wants_assistant_facts` e o seu regex estavam
definidos DUAS VEZES em `answer.py`, byte a byte iguais, com a segunda
sombreando a primeira. Removida a duplicata.

### 12. Relação canonicalizada para vazio colidia fatos sem relação nenhuma — RESOLVIDO
`canon.slot_key` trata algumas palavras como relações **vazias** — a lista
inclui `name`, `who`, `which`, `where`, `current`. Existe para o benchmark, onde
*"the name of the current head of X"* precisa reduzir para *"current head"*.

Num chat, `name` é a relação de verdade — e o resultado é que a chave do slot
fica com a relação em branco:

```
(user, name,      loterio)     -> chave 'user|'
(user, who,       engenheiro)  -> chave 'user|'
(user, current,   no porto)    -> chave 'user|'
```

As três caem no **mesmo slot**, e cada uma supersede a anterior. A cena guarda
`no porto` como valor corrente e marca `loterio` e `engenheiro` como versões
antigas *do mesmo fato*. Nome, profissão e cidade viram um único campo que se
sobrescreve. Foi assim que o demo mostrou `user|` em vez de `user|name`.

Medido nas 422 cenas do dev set com `eval/bancada_replay.py`: **0 de 19.522
slots** têm relação vazia. O benchmark nunca produz o caso, e é por isso que a
pesquisa nunca tropeçou nele — é bug de consumidor, invisível ao eval.

**Resolvido:** sem token sobrando, a chave cai para os tokens crus; a redução
segue valendo onde deixa algo de pé (`"the name of the current head"` ->
`user|head`).

Correção de uma medição minha: eu havia contado `slot.relation` — a relação
CRUA, que nunca é vazia — e reportado 0 ocorrências. Contando a chave canônica
são **46 slots em 19.522**, 4 deles engolindo valores: em `29f2956b` o nome do
amigo, "alex", foi supersedido por "not stated".

Medido nas 422 contra o l3c6: delta −0.00237, CI90 [−0.00948, +0.00474] — não
separa de zero. Três ids se moveram e os três são variância do seletor (dois na
lista medida de instáveis; `gpt4_5438fa52` flipou também num run de código
PROVADAMENTE idêntico). Zero mudanças estáveis atribuíveis. Não passa o critério
de aceite do loop e não tenta: é conserto de corrupção a custo medido nulo.

### 13. A leitura é de UM slot só — SINALIZADO (composição segue fora de escopo)
`resolve_query_llm_select` devolve um `SlotValue`, não um conjunto. Observado:

```
t1 "meu nome é natan"        -> user|           = natan
t2 "meu sobrenome é lotério" -> user|sobrenome  = lotério
t3 "qual é meu nome?"        -> "Seu nome é Natan."          ✅
t4 "qual é meu nome completo?" -> "Seu nome é Natan."        ❌ falta o sobrenome
```

O seletor escolhe o melhor slot e para aí. Nenhuma pergunta cuja resposta
atravesse dois fatos tem como ser respondida, e o consumidor não recebe sinal
de que a resposta está incompleta — ela chega com a mesma cara de uma completa.

No benchmark isso não aparece: as perguntas do LongMemEval-S miram um fato só, e
o caso multi-hop é experimento à parte, congelado em `feat/multihop`. Para uma
biblioteca de memória conversacional, porém, "nome completo", "endereço" e
"quanto gastei no total" são o pão de cada dia.

Não é conserto de empacotamento — é decisão de escopo, e ela foi tomada em duas
partes.

**Feito:** a metade enganosa fechou. `Recollection.may_be_partial` fica
verdadeiro quando a pergunta casa outros slots além do respondido, e
`other_matching_slots` os nomeia. O consumidor deixa de receber resposta pela
metade com cara de completa. O sinal é determinístico e sem LLM — reusa o mesmo
escore de sobreposição de tokens do resolvedor heurístico, exposto como
`matching_slots`.

Medido no demo: *"qual é meu sobrenome?"* → `parcial=False`; *"qual é meu nome e
meu sobrenome?"* → `parcial=True, outros=['user|sobrenome']`. O sinal é
específico; marcar toda resposta o tornaria ruído.

**Fora de escopo, por decisão:** compor a resposta a partir de vários slots. É o
caminho multi-hop, experimento à parte e congelado na `feat/multihop` — entra
como hipótese de um lote do loop, com comparação pareada, não como mudança de
biblioteca.

**Resíduo fechado (2026-08-05), por outro caminho que não o esperado.** Quando a
leitura passou de um-slot (`ask`) para cena-inteira (`answer`), o `Resposta` do
demo ficou com `slot` e `turno_de_origem` em `None`: não havia UM slot de origem
para apontar, porque a resposta podia vir de vários. A proveniência da leitura
resolveu isso — mas **não preenchendo aqueles dois campos**, que continuam
`None` e devem continuar. Preenchê-los seria voltar a fingir que existe uma
origem única.

O que existe agora é `Resposta.fatos`: a lista dos fatos que o leitor disse ter
usado, cada um com slot, valor, turno, unidade e se é o valor CORRENTE do slot.
Uma resposta composta por três fatos devolve três. A pergunta "de onde veio esta
resposta?" passou a ter resposta; a pergunta "qual slot?" continua sem — e essa
é a forma certa.

Não confundir com a composição multi-hop, que segue fora de escopo: o leitor
continua sem COMPOR entre fatos. A proveniência diz o que ele usou, não o
ensina a usar mais.

### 14. A pergunta vaza para a cena pela unidade do turno só-pergunta — RESOLVIDO
Achado no primeiro teste real do painel de inspeção (2026-08-05): o turno
*"Quando for que eu ligue o meu cão para passear?"* foi classificado como
só-pergunta (`so_pergunta=True`, nada extraído naquele turno) — e mesmo assim a
cena tem o fato `(user, action performed, "ligue o meu cão para passear")` com
`ts=6`, confirmado no cache `chat.v4x2.gemma4_12b.json`.

**Mecanismo, localizado:** `SceneMemory.remember` (memory.py:175) guarda
`spoken.asserted or clean` no texto da unidade. Num turno só-pergunta,
`asserted` é vazio e o fallback grava a PERGUNTA INTEIRA na unidade. Naquele
turno o guard funciona (`_extract` não roda) — mas a unidade envenenada fica em
`units`, e a re-extração POR CONVERSA do turno assertivo seguinte lê todas as
unidades, inclusive ela, e extrai fato da pergunta. O comentário duas linhas
acima diz "a pergunta não pode entrar aí"; o `or clean` a deixa entrar pela
porta dos fundos. É exatamente o defeito medido que motivou o split ("e como
que se chama meu nome?" → `(user, name, "não informado")`), voltando um turno
depois.

**Resolvido (2026-08-05):** turno só-pergunta **não cria unidade nenhuma** —
o turno fica registrado (`Turn` com `asserted=""` e numeração normal), a
memória não. É a semântica que o docstring já declarava ("pergunta não afirma
nada"); a alternativa `text=spoken.asserted` deixaria uma unidade de texto
vazio no acervo, artefato sem significado. Fatos órfãos de caches antigos
(o `t6` sujo) são inertes: `from_multi` itera as unidades, não o dicionário.
Regressão coberta por dois testes (`test_turno_so_pergunta_nao_cria_unidade`
e `test_pergunta_nunca_chega_ao_extrator`, que grava os prompts de extração e
prova que a pergunta não aparece em nenhum); suíte inteira da biblioteca
verde (446). O caminho `remember()` não alimenta nenhum número publicado — o
eval monta unidades direto dos datasets —, então não há re-medição devida.

### 15. Fala relatada vira fato pleno; a negação se perde — ABERTO, limite de modelo
No mesmo teste: a história do dragão diz *"**Diziam que** … havia um baú cheio
de ouro"* e depois *"**não havia ouro**, só livros"*. A cena gravou
`treasure contents|items = "ouro, joias e pedras preciosas"` como fato pleno, e
*"aonde estava o ouro?"* respondeu *"no alto da montanha azul"* — o boato
servido como verdade.

**Repro mínimo (2 frases, extrator v4 real):** *"Diziam que havia um baú cheio
de ouro no alto da montanha. Miguel abriu o baú: não havia ouro, só livros
antigos."* →
`('baú','conteúdo original','cheio de ouro')` + `('baú','conteúdo real','não
havia ouro, só livros antigos')`. O extrator até PERCEBE a diferença, mas a
codifica como rótulo ad-hoc que varia por sorteio ("items"/"actual items" no
teste; "original"/"real" no repro) — viram chaves canônicas distintas, sem
ligação nem estatuto; a negação sobrevive só como string dentro do valor.

**Refinado no segundo teste (2026-08-05, sessão nova da mesma história):** o
extrator rotulou a modalidade POR CONTA PRÓPRIA desta vez — `baú | conteúdo da
lenda` vs `baú de madeira | conteúdo real` (ontem foi `items`/`actual items`,
em inglês; hoje em português: improviso por sorteio confirmado, e até os
SUJEITOS divergiram, "baú" vs "baú de madeira"). E mesmo com "da lenda"
escrito no render, *"aonde estava o ouro?"* respondeu *"no alto da montanha
azul"* sem ressalva — mas *"era de verdade?"* respondeu **"Não."**. Ou seja:
**a informação de modalidade chega ao leitor e ele só a pesa quando a pergunta
a interroga diretamente.** Isso muda o desenho do eventual v5: o gargalo é
menos extrair a marca (o extrator já a produz, informalmente) e mais (a)
torná-la CONTRATO em vez de sorteio e (b) a leitura declará-la junto da
resposta ("segundo a lenda, no alto da montanha — mas o baú tinha livros"),
não só sob interrogação explícita.

**Onde um canal de modalidade teria de entrar (tudo junto, não é patch):**
(1) a tripla — hoje uma 3-tupla sem lugar para `reported/negated/hypothetical`;
(2) o prompt de extração — pedir a marca é um extrator v5, e o v4 é protocolo
congelado: mudar exige decisão explícita e re-medição; (3) `SlotValue` carregar
a marca e a supersessão/co-temporal pesá-la (o real deveria vencer o relatado
no MESMO turno, coisa que o modelo de supersessão por ts não representa);
(4) o render/leitura mostrar a marca para o leitor pesar. O LongMemEval quase
não testa fala relatada — por isso a lacuna nunca apareceu nos números; o
paliativo existente é a proveniência por citação do `facts/`, que audita mas
não decide.

### 16. Exportar a cena deadlockava o servidor inteiro — RESOLVIDO
Sintoma relatado no teste: um turno novo fica em "loading" para sempre. As
threads do processo em `futex_do_wait`, nenhuma conexão com o Ollama, e o
último `generate` concluído com sucesso — o travamento era local. Causa: o
handler de `/download/cena` fazia `with sessao._lock:` e, dentro, chamava
`sessao.estado()` — que pega o MESMO lock. `threading.Lock` não é reentrante:
a thread trava consigo mesma SEGURANDO o lock, e todo request seguinte
(`/turno`, `/estado`) espera para sempre. Um clique em "Cena Completa" matava
a sessão inteira.

**Resolvido (2026-08-05):** handler nenhum toca o lock; a `Sessao` expõe
métodos que o gerem (`estado`, `historico_exportavel`, `fatos_exportaveis`,
`analise_de`). Regressão: `test_exportar_cena_nao_deadlocka` (falha em 5s se
voltar). E o servidor agora registra `faulthandler` em SIGUSR1 — o próximo
travamento imprime a stack de todas as threads com `kill -USR1 <pid>`, sem
arqueologia.

### 17. Servidor novo herdava os fatos da conversa anterior — RESOLVIDO
Confirmado por reprodução: com o cache da conversa de ontem no diretório, um
turno novo *"levei o meu cão para passear no parque"* respondeu **"Guardei —
dog's name: mel"**. A chave de conversa era o literal `"chat"` e o cache de
extração é por (chave, versão, modelo) com fatos por `unit.id`: o servidor
novo recomeça a numeração em `t1`, colide com os ids antigos, e
`extract_session_facts` — corretamente incremental — devolve os fatos velhos
sem chamar o modelo. O histórico em memória zera no restart; o cache não:
sempre bug, nunca continuidade.

**Resolvido (2026-08-05):** a chave de conversa ganha carimbo por processo
(`chat-AAAAmmdd-HHMMSS`). O cache continua incremental dentro da sessão — e
nunca colide entre sessões.

### 18. Pergunta ENTRE ASPAS vira afirmação — e envenena um slot bom — ABERTO
Terceiro teste (2026-08-05, cenário "projeto Atlas"): o turno `"Lucas usa
Go?"` — com aspas — foi classificado como afirmativo (`so_pergunta=False`),
ingerido, e o extrator produziu `(lucas almeida, uso de go em novos projetos,
"go")` — que **superou o valor correto** do slot ("apenas para manutenção de
sistemas legados", t7). O current virou lixo derivado de uma pergunta citada.
A resposta seguinte (turno sem aspas) ainda saiu certa porque `answer()` lê a
cena inteira com histórico — mas o slot está corrompido.

**Repro determinístico (as DUAS vias falham):**
`split_utterance('"Lucas usa Go?"', client)` → `asserted` = o texto inteiro;
o mesmo com `client=None` (via de pontuação — que exige `?` FINAL, e a string
termina em `"`). Sem aspas, ambas classificam como pergunta. O conserto óbvio
da via de pontuação é ignorar aspas/fechos ao testar o `?` final; a via LLM
precisa de exemplo de citação no prompt do split. Mexe na biblioteca
(`scene/utterance.py`) — decisão de conserto pendente.

### 19. "Orçamento atual total?" responde o INICIAL com confiança — limitação conhecida, cara nova
No mesmo cenário: após atualizações que mudaram três rubricas (marketing
80→110 mil, infra 200→170 mil, pesquisa 120→150 mil), *"Qual é o orçamento
atual total?"* respondeu **R$ 850.000** — o slot `orçamento inicial`, que
casa lexicalmente com "orçamento" e está semanticamente DESATUALIZADO (o
atual seria somar os currents das rubricas: 450+170+110+150 = R$ 880.000, ou
R$ 850.000 sob outra leitura da reserva — o texto é ambíguo, mas a resposta
não veio de conta nenhuma: veio do slot "inicial"). É a limitação de
agregação multi-slot já medida (H4 do held-out; a cena resolve validade de UM
slot), com o agravante de responder o valor velho **com confiança** em vez de
sinalizar. Perguntas agregativas ("total", "somando tudo") são detectáveis
por forma — um aviso de `may_be_partial`/abstenção nelas seria mais honesto
que um número errado dito com certeza. Registrado como limite + candidato a
guarda de leitura, não como bug do slot.

**Atacado (2026-08-05), com o gabarito fornecido pelo usuário** (Desenvolvimento
450 + Infraestrutura 170 + Pesquisa 150 + Marketing 110 + Reserva 30 =
**R$ 910.000**): a biblioteca ganhou leitura enumerada opt-in
(`answer(..., enumerate_totals=True)`, receita do enumerar-antes-de-contar que
pagou +6 na pesquisa — o caminho default segue byte-idêntico ao medido) e o
demo a dispara por FORMA da pergunta (`AGREGATIVA`, PT+EN). Duas descobertas no
caminho: (a) gemma+think via Ollama devolve resposta vazia — a armadilha do
§2f confirmada de novo; o think ficou FORA e (b) o modelo enumera bem e SOMA
mal (listou parcelas somando 1.790.000 e escreveu 1.840.000) — a soma virou
CÓDIGO (`recompute_total`), determinística.

**Resultado final: R$ 940.000** — as quatro rubricas corretas com os valores
CORRENTES, o "orçamento inicial" excluído (segunda redação do prompt, cláusula
positiva), soma exata. Os 30 mil de diferença para o gabarito são a RESERVA:
o slot diz 60 mil e a retirada de 30 mil vive noutro slot — derivação
multi-slot que o 12B sem raciocínio não aplica mesmo instruído. É a fronteira
que resta: de "R$ 850.000, seco, confiante e errado" para uma enumeração
auditável certa em 4 de 5 parcelas, com o modo de falha visível na resposta.

**Reproduzido em conversa nova (2026-08-05, quarta rodada de exports):** mesma
resposta, R$ 940.000, mesmas quatro rubricas corretas com valores CORRENTES,
soma exata em código — o caminho enumerado é estável entre conversas. E o
resíduo de 30 mil foi RE-JULGADO com o autor do cenário: a frase da reserva é
genuinamente ambígua (ver achado 22) — sob a leitura que o modelo adotou
(60 mil já líquidos da retirada), 940 é o total COERENTE; sob a leitura
canônica do gabarito (aporte de 60, retirada de 30), 910. O que resta de
defeito nosso em qualquer leitura está no achado 22: a reserva fragmentada em
duas entidades e um número derivado entrando como fato dito.

**Desfecho (2026-08-05):** com o cenário desambiguado, o achado 22 fechou e o
total passou a sair exato, **R$ 910.000 em 66 de 67 leituras** — e byte-idêntico
nas 60 medidas sob controle. A doença deste achado 19, responder pelo `orçamento
inicial`, reapareceu UMA vez, a partir de uma cena correta, e não reproduziu em
60 tentativas. Ou seja: a enumeração com soma em código resolveu o achado 19 de
fato, não por sorte de amostra. O evento único e sua causa provável estão no
achado 23.

### 20. O menu atrai fatos para rótulos existentes — e a supersessão apaga verdade — ABERTO

Quarta rodada do cenário Atlas (conversa nova, 2026-08-05). O mesmo menu de
atributos conhecidos ("Known attributes — reuse exact wording") que RESOLVE
correferência ("aquele projeto" → `projeto atlas`, medido em 2026-08-04) tem
um lado escuro, agora medido três vezes na mesma conversa: conteúdo VIZINHO
de um rótulo existente é puxado para dentro dele, e a supersessão transforma
o rótulo errado em APAGAMENTO de um fato correto:

1. "**Em abril de 2026** ocorreram algumas mudanças" (moldura narrativa, não
   asserção sobre o projeto) → `projeto atlas|data de início = abril de
   2026`, superseding "12 de março de 2026". A cena passou a responder ERRADO
   uma pergunta que respondia certo. As molduras "Em maio/junho/julho de
   2026:" dos turnos 3–5 NÃO dispararam — só a forma frase-completa "Em X
   ocorreram mudanças" foi lida como asserção.
2. "Ana Beatriz **criou o novo sistema de identidade visual**" (realização) →
   `ana beatriz|cargo no projeto atlas`, superseding "substituiu pedro
   martins" — o cargo real saiu do current, substituído por algo que não é
   cargo.
3. "Lucas **começou a utilizar Go, mas apenas para manutenção de sistemas
   legados**" → `lucas almeida|uso de go em novos projetos`, superseding "não
   utiliza go em novos projetos" — que continua VERDADE (o mesmo turno diz
   que a preferência para novos projetos segue Python e Rust).

4. **Cenário Mercúrio (2026-08-05) — a primeira vez que isto quebra uma
   RESPOSTA.** "A empresa aprovou um **aporte adicional de R$ 80.000**,
   destinado exclusivamente à criação de uma reserva financeira" → foi puxado
   para o rótulo existente `projeto mercúrio|orçamento inicial aprovado`,
   cujo corrente passou a ser a frase inteira do aporte e cujo `r$ 1.000.000`
   virou superado. Dois fatos sem relação — o orçamento inicial e o aporte —
   colidiram num slot só. Consequência medida: a enumeração do total lista
   `orçamento inicial aprovado: r$ 1.000.000` como se fosse parcela e erra o
   total em 5 de 5 repetições (achado 23). Nos casos 1–3 a supersessão errada
   estragava o slot; aqui ela estraga a resposta agregada, que é o produto.
   **Reingerido do zero em conversa nova: a colisão reaparece idêntica** — a
   cena inteira saiu byte-idêntica nas duas ingestões (ver achado 24).

Mecanismo: o prompt v4 manda reusar o rótulo exato, sem a contra-instrução —
reusar SÓ quando a frase afirma AQUELE atributo. Candidato (não lançado):
cláusula negativa no prompt + sonda com os três casos acima. Custo a vigiar:
a mesma força que erra aqui acerta a correferência do achado 21 — mexer numa
sem medir a outra é regressão às cegas.

### 21. Nome parcial cria entidade paralela — a correlação de entidades, medida ao natural — ABERTO

O turno 5 usou só primeiros nomes ("Lucas tirou férias", "Carlos assumiu",
"Mariana decidiu") e o extrator criou sujeitos NOVOS — `lucas`, `carlos`,
`mariana` — paralelos a `lucas almeida`, `carlos menezes`, `mariana costa`,
mesmo com os nomes completos disponíveis no menu. Consequência: as férias, a
liderança temporária e a regra de reunião estratégica ficaram DESLIGADAS das
entidades canônicas ("o que sabemos sobre Lucas Almeida?" não vê as férias).
De lambuja, `carlos|liderança técnica temporária = "durante esse período"` —
um dêitico que perdeu o referente (10–24 de julho) ao virar valor de slot.

É o caso natural da pergunta de correferência (2026-08-04): o demonstrativo
("aquele projeto") o menu resolve; o NOME PARCIAL, não — o extrator copia a
grafia do turno. Candidato mais barato que prompt: normalização
DETERMINÍSTICA de sujeito na escrita — nome curto cujos tokens são
subconjunto de EXATAMENTE UM sujeito conhecido canonicaliza para ele
("lucas" ⊂ "lucas almeida", único candidato); com dois candidatos, mantém
como veio. Zero LLM, auditável, e o caso 1-candidato é o que apareceu.

### 22. Referência para a frente fragmenta a reserva — e um valor INVENTADO entra na cena — RESOLVIDO NO ATLAS, NÃO GENERALIZA

> **Ressalva (2026-08-05, posterior à medição abaixo).** O rótulo "resolvido"
> vale para o texto do Atlas, e só. O cenário Mercúrio já nasceu com a receita
> da desambiguação aplicada — aporte explícito, reserva criada ANTES da
> retirada, valor final dito em voz alta — e **mesmo assim** fragmentou a
> reserva em cinco registros sob quatro sujeitos (achado 24). O que a redação
> conserta é aquela frase; o defeito de identidade de entidade na escrita
> continua aberto. Não leia o que vem abaixo como "a fragmentação acabou".

O texto do turno 2 tem uma referência para a FRENTE: "retirando R$ 30.000 da
reserva financeira **criada posteriormente**. Foi criada uma reserva de
R$ 60.000 para despesas inesperadas." O extrator produziu três registros para
UMA reserva:

- `reserva de despesas inesperadas|valor = r$ 60.000` (entidade 1);
- `reserva financeira|status = retirou r$ 30.000` (entidade 2 — a MESMA
  reserva com outro nome; o delta virou estado);
- `reserva financeira|valor original = r$ 90.000` — número que NÃO EXISTE no
  texto (reconciliação aritmética 60+30 sob uma das leituras). Primeiro valor
  FABRICADO observado entrando na cena como fato.

**Re-julgado com o autor do cenário (2026-08-05):** a frase é genuinamente
ambígua — o texto não diz de onde vieram os 60 mil nem se são o valor de
criação ou o já-descontado. O autor confirmou como canônica a leitura "aporte
adicional de 60 mil, depois 30 mil movidos para Marketing" (reserva final
30 mil; total R$ 910.000) e propôs redação desambiguada para o cenário
("A empresa aprovou um aporte adicional de R$ 60.000, destinado
exclusivamente à criação de uma reserva para despesas inesperadas."). Sob
essa luz, o modelo adotou uma TERCEIRA leitura defensável (60 mil já líquidos
→ original 90) — e sob ela o total 940 do achado 19 é coerente. O que
continua sendo defeito NOSSO, em qualquer leitura: (a) a MESMA reserva virou
duas entidades; (b) um número que não está no texto entrou na cena como fato
dito — a cena não distingue derivado de afirmado. Conserto pertence à ESCRITA
(identidade de entidade, mesma família do achado 21), não ao leitor; e o
cenário, com a redação desambiguada, passa a medir memória em vez de
interpretação.

**Medido com a redação aplicada (2026-08-05).** O cenário desambiguado virou
arquivo — `demo/chat/cenario_atlas.json`, com o gabarito e o texto original
preservado ao lado — reusando byte a byte o t2 que já existia em
`results/sonda_v5_delta/sonda_v5_delta.py`. Quatro conversas novas pelo caminho
do demo. Os dois defeitos sumiram:

| defeito | antes | com a redação |
|---|---|---|
| `reserva financeira\|valor original = r$ 90.000` (fabricado) | presente | **ausente** |
| a mesma reserva em duas entidades | 2 | **1** (`reserva para despesas inesperadas`) |
| os 30 mil finais na cena | ausentes | `valor após retirada = r$ 30.000` |

E `marketing` passou a supersedir certo (80 → 110 mil). A cena saiu IDÊNTICA
nas quatro conversas, comparada slot a slot.

A previsão de que a fragmentação sobreviveria à redação estava ERRADA, e o
motivo importa: o t2 reescrito muda duas coisas, não uma — o aporte explícito
(que desfaz a ambiguidade de VALOR) e a REORDENAÇÃO, que cria a reserva antes
da retirada e desfaz a referência para a frente. Quem matou a fragmentação foi
a reordenação. O título deste achado já dizia qual era a doença; a ambiguidade
de valor era a lesão vizinha, não a causa.

**Resíduo, aberto:** os mesmos 60 mil ficam na cena DUAS vezes, sob dois
sujeitos — `empresa|aporte adicional aprovado = r$ 60.000` e `reserva para
despesas inesperadas|valor inicial = r$ 60.000`. Não é valor inventado (ambos
estão no texto): é o mesmo dinheiro contado como dois fatos, a versão menor do
problema de identidade de entidade do achado 21. Se ele entrar na conta, o total
vira 970 mil — mas a enumeração o ignorou em **67 de 67** leituras (achado 23),
incluindo a única que errou por outro motivo. Armadilha armada, nunca disparada:
o duplo registro está na cena, não na resposta.

### 23. A enumeração lista o valor SUPERADO quando a cena colide — determinístico, 5/5 — ABERTO

> **Este achado foi escrito três vezes no mesmo dia. Vale ler a sequência, é
> instrutiva sobre o custo de concluir com n pequeno.**
>
> 1. *"Não é determinística, 5 de 6"* — n=7, com a contagem errada (eram 7
>    leituras, não 6). Propunha consertar o leitor.
> 2. *"Determinística e certa, 60/60; a falha única é provável artefato de
>    cache do Ollama"* — n=60 no cenário Atlas. Concluía que a fragilidade
>    estrutural descrita abaixo NÃO estava disparando, e que mexer no leitor
>    seria mau negócio.
> 3. **Esta.** O cenário Mercúrio (2026-08-05) falsificou a redação 2: a mesma
>    falha dispara **5 de 5**, byte-idêntica. O leitor nunca foi
>    não-determinístico. Ele é deterministicamente CERTO quando a cena está
>    limpa e deterministicamente ERRADO quando um slot colidiu. As 60 medições
>    do Atlas mediram uma cena limpa e foram lidas como se medissem o leitor.

Com o cenário desambiguado (achado 22), a cena passou a conter tudo o que a
resposta precisa. A leitura acertou o gabarito em **66 de 67** medições:

```
orçamento para desenvolvimento:    r$ 450.000
orçamento para infraestrutura:     r$ 170.000
orçamento para pesquisa:           r$ 150.000
orçamento para marketing:          r$ 110.000
reserva para despesas inesperadas: r$  30.000
Total: 910.000
```

Uma única leitura — a PRIMEIRA de todas — devolveu **R$ 1.700.000**, errando de
dois jeitos ao mesmo tempo: incluiu `orçamento inicial: r$ 850.000` como se
fosse uma parcela — a dupla contagem que a segunda redação do prompt do achado
19 tinha eliminado — e listou o marketing SUPERADO, r$ 80.000, em vez do
corrente r$ 110.000.

A cena dessa leitura é **idêntica** à das que acertaram, slot a slot, zero
diferenças. Não há defeito de memória para consertar aqui.

**Medido com n=60 (2026-08-05), em dois braços:**

| braço | condição | resultado |
|---|---|---|
| turno 6 | conversa nova a cada trial, pergunta como primeira leitura | **30/30** |
| releitura | uma cena só, pergunta repetida | **30/30** |

E o número que fecha a questão: as 60 respostas são **uma só string** —
textualmente distintas: 1. Byte-idênticas, com as cinco rubricas certas, sem
uma única aparição do `orçamento inicial` ou do marketing superado. Isso não é
"acerta quase sempre com variância": é um leitor determinístico. O braço da
releitura, que eu tinha desenhado como controle para separar "primeira leitura
é frágil" de "1 em N falha em qualquer posição", não separou nada — porque não
houve nada para separar.

Pela regra de três, 0 falhas em 60 põe o teto do intervalo de 95% em ~5%; com a
falha única do começo, a taxa observada é 1/67 ≈ 1,5%. Custo: 12,8 min de
relógio, mediana de 24,8 s por conversa completa.

**A hipótese que sobra, e que NÃO testei.** O que havia de único na leitura que
falhou: ela rodou num servidor recém-subido enquanto o mesmo slot do Ollama
acabara de processar a conversa do cenário ANTIGO — a versão ambígua, cujos
turnos 1, 3, 4 e 5 são idênticos aos do novo. O log do Ollama mostra reuso de
contexto por semelhança de prefixo (`selected slot by LCP similarity,
sim_best = 0.734`). Duas versões do mesmo cenário compartilham prefixo longo, e
a resposta errada, 850 mil com o marketing velho, é literalmente a resposta da
PRIMEIRA rodada do achado 19. Isso é sugestivo, não demonstrado: nunca reproduzi
a condição. O teste que decide é barato e específico — rodar o cenário antigo e,
sem reiniciar o Ollama, rodar o novo em seguida, algumas dezenas de vezes.
Enquanto não rodar, o mais honesto é: uma divergência, causa não estabelecida,
fora do leitor.

**O mecanismo está na peça compartilhada.** `render_scene` (em
`scene_memory/scene/answer.py`) despeja TODOS os valores de cada slot —
correntes e superados — numa lista numerada em ordem cronológica, sem nenhuma
marca de qual é qual. É de propósito: o leitor normal precisa do histórico para
responder "onde eu morava ANTES?" (é o `prev_aware`). Mas isso significa que a
enumeração recebe as duas linhas de marketing, 80 mil e 110 mil, indistintas, e
o `SYSTEM_ENUMERATE` pede ao MODELO que resolva as duas coisas por instrução:
"Use the MOST RECENT value of each part" e "a line that already represents the
whole (an overall or initial total) is the answer to recompute, never an item
to list". Ambas as regras são cláusulas de prompt sobre uma estrutura que não
as garante — e as duas falharam juntas na mesma leitura.

**No Atlas essa fragilidade não disparou**: 60 leituras aplicaram as duas regras
certo, sem variação de uma vírgula (reprodução em
`results/taxa_achado23/taxa_achado23.py`; as 60 respostas cruas no
`taxa_achado23.json` ao lado). Daí a redação 2 concluir que o risco era teórico.
Ele não era — só precisava de uma cena em que a regra fosse difícil.

**Falsificação, cenário Mercúrio (2026-08-05).** Cenário escrito pelo autor,
estrutura paralela à do Atlas, 6 turnos. Vinte perguntas de memória; 18
corretas. A do total:

```
orçamento inicial aprovado: r$ 1.000.000   <- SUPERADO, e não é parcela
valor para desenvolvimento: r$ 500.000
valor para infraestrutura:  r$ 220.000
valor para pesquisa:        r$ 180.000
valor para marketing:       r$ 130.000
aporte adicional aprovado:  r$ 80.000      <- o aporte, não a reserva
Total: 2.110.000                            (gabarito: 1.080.000)
```

**5 de 5 repetições, byte-idênticas.** As duas regras do prompt falharam juntas,
como na leitura única do Atlas: listou o total geral como parcela E usou um
valor superado. A diferença entre os cenários não está no leitor — está na
cena. No Mercúrio o slot `projeto mercúrio|orçamento inicial aprovado` teve o
corrente SOBRESCRITO pela frase do aporte, empurrando `r$ 1.000.000` para
superado (é o caso 4 do achado 20). O leitor recebeu as duas linhas indistintas
e pegou a errada — exatamente o mecanismo descrito acima, agora com causa
estabelecida.

Duas evidências de que o problema é de LEITURA e não de conhecimento: a mesma
cena responde **"Reserva = R$ 50.000"** certo quando perguntada isoladamente, e
responde certo 18 das 20. A informação está lá; a enumeração é que não a usa.

**Candidatos, agora com alvo mensurável:** (a) marcar o corrente na renderização
— `render_scene` já sabe quem é `slot.current` e hoje joga essa informação fora;
a marca serve às duas leituras, porque a pergunta por estado anterior continua
vendo o histórico inteiro; (b) filtrar em CÓDIGO as linhas que o enumerado não
deve listar, como a soma já é recomputada em `recompute_total`. Ambos mexem em
peça COMPARTILHADA com o caminho medido, então vão como opt-in, com o default
byte-idêntico — a mesma disciplina do `enumerate_totals`.

**Portão de aceite, fixado ANTES de rodar:** Mercúrio 2.110.000 → 1.080.000;
Atlas PERMANECE em 910.000; as outras 19 do Mercúrio não regridem. Falhar
qualquer um mata a hipótese e joga o conserto para a escrita.

**A proveniência da leitura NÃO fecha este achado (2026-08-05).** A biblioteca
ganhou citação verificada — o leitor diz quais fatos usou e o código acusa
quando um deles não é o corrente do slot (`valor_superado`). É exatamente o modo
de falha descrito aqui. Mas ela **não alcança o caminho enumerado**, que é onde
este achado vive: `answer(enumerate_totals=True)` devolve sem pedir nem resolver
citação, por decisão declarada — empilhar o pedido de citação sobre o
`SYSTEM_ENUMERATE`, que já é a substituição da última frase, é o empilhamento
que custou −15 em 156.

Ou seja: a pergunta agregativa do Mercúrio continua devolvendo 2.110.000 sem
alerta nenhum. O instrumento existe e está apontado para outro lugar.

**O que mudou a favor de um dia estendê-lo:** o portão do prereg mediu o custo
de pedir citação no caminho DEFAULT e ele foi nulo — 120/422 → 122/422, 10
discordantes, McNemar p=0.754, contra um efeito mínimo detectável de 4-5 pontos
(`results/portao_citacao/RESULTADO.md`). O medo de empilhar instrução, que
vinha dos −15 em 156, não se confirmou nessa passada. Isso não autoriza empilhar
no enumerado — é outro prompt e outra rota —, mas torna a pergunta barata de
testar em vez de teórica: rodar o enumerado com citação e comparar pareado,
como este portão fez.

### 24. Entidade paralela nascida de GRAFIA CORROMPIDA — o conserto do 21 não pega — ABERTO

Cenário Mercúrio, turno 2. O extrator produziu o sujeito **`projeto mercúário`**
— grafia que **não existe no texto-fonte** (verificado por código: `'mercúário'
in fonte` é `False`; o texto só tem `Mercúrio`). Não é nome parcial nem
abreviação: é um erro de digitação do modelo virando entidade.

Isto separa o achado 24 do 21. O candidato barato registrado no 21 —
normalização determinística por SUBCONJUNTO de tokens ("lucas" ⊂ "lucas
almeida") — **não pega este caso**: "mercúário" não é subconjunto de
"mercúrio", é uma corrupção de caracteres. O remédio seria distância de edição,
que é outra classe de risco: fundir por semelhança de string pode colar
entidades genuinamente distintas ("projeto atlas" / "projeto atlas nexus"), e
esse risco não existe na regra de subconjunto. Registrar separado para que o
conserto do 21 não seja creditado por resolver algo que não resolve.

**Contexto em que apareceu**, e que é o dano real: a MESMA reserva do Mercúrio
ficou espalhada em cinco registros sob quatro sujeitos —

```
projeto mercúrio  | aporte adicional aprovado  = r$ 80.000
projeto mercúrio  | uso da reserva financeira  = utilizando r$ 30.000 dessa reserva
projeto mercúrio  | reserva financeira         = passou a possuir r$ 50.000
projeto mercúário | reserva financeira         = destinado exclusivamente à criação…
reserva financeira| valor atual                = r$ 50.000
```

É o achado 22 (referência que fragmenta a reserva) reaparecendo num cenário
NOVO, escrito para ser desambíguo desde o início — o que mostra que a
fragmentação não era efeito da ambiguidade do texto do Atlas, e sim do jeito
como uma quantia que muda dentro do mesmo turno é escrita. O conserto continua
sendo identidade de entidade na ESCRITA, e agora tem duas famílias de causa:
nome parcial (21) e grafia corrompida (24).

**Reprodução da ESCRITA (2026-08-05).** O cenário foi reingerido do zero, em
conversa nova (chave nova, sem reuso de cache — as extrações levaram de 1,9 a
7,0 s, tempo de modelo, não de cache). A cena saiu **byte-idêntica**: 34 slots
nas duas, nenhum slot só numa delas, nenhum valor corrente divergente. A
entidade `projeto mercúário`, os quatro sujeitos da reserva e a colisão do
`orçamento inicial aprovado` reapareceram todos. A validação repetiu 18/20, com
as MESMAS duas falhas e o mesmo total errado de 2.110.000.

Isto tira os achados 20 (caso 4), 23 e 24 da categoria "acidente de uma
extração": com n=1 ingestão eles podiam ser ruído de amostragem, e não são.
Ressalva de escopo, para não inflar a conclusão: a extração roda com
temperatura 0, então prompts idênticos produzindo saídas idênticas é
determinismo BARATO. Confirma que os defeitos são propriedade do par
(cenário, modelo); não diz nada sobre sobreviverem a outro modelo ou outra
semente. Reprodução em `results/mercurio/` — `revalida_mercurio.py` (ingestão +
validação, comparando as duas rodadas), `perguntas_mercurio.py` (as 20 com o
gabarito do autor) e os JSON das duas rodadas.

## Forma proposta para a API pública

Sugestão a validar, não decisão:

```python
from scene_memory import SceneMemory, Protocolo

memoria = SceneMemory(cache_dir=..., protocolo=Protocolo())   # defaults = protocolo congelado
memoria.escreve(texto, falante="user", ts=...)                # incremental, cache por conteúdo
resposta = memoria.pergunta("onde eu moro?")                  # -> valor, slot, unidade de origem
memoria.cena                                                   # inspeção já pronta
```

Isso resolve 1, 2, 3, 5, 7 e 10 de uma vez, porque o objeto passa a ser dono do
cache, do reparo e da separação escrita/leitura. Ficam de fora — e merecem
decisão própria — os achados 8 (valor canônico vs enriquecido) e 9 (slot
partido), que são de pesquisa, não de empacotamento.
