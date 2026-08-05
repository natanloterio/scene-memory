# Chat de demo — a cena ao vivo

Um chat mínimo contra um LLM local, com a **cena do scene-memory ao lado**: dá
para ver cada slot nascendo, recebendo valor novo e sendo supersedido, turno a
turno, e de onde veio cada resposta.

```bash
ollama serve                                  # em outro terminal
python3 demo/chat/servidor.py                 # http://127.0.0.1:8000
```

Opções: `--porta`, `--host`, `--modelo`, `--host-ollama`, `--passadas`, `--cache`.

**De outro dispositivo (Tailscale):** o default escuta só em `127.0.0.1`.
Para testar do celular/outro computador da tailnet, amarre no IP Tailscale
desta máquina — só a tailnet alcança:

```bash
python3 demo/chat/servidor.py --host $(tailscale ip -4)
# → http://100.x.y.z:8000 nos outros dispositivos
```

Alternativa sem flag: `tailscale serve --bg 8000` publica o `127.0.0.1:8000`
na tailnet com HTTPS e nome de máquina. Evite `--host 0.0.0.0` fora de rede
confiável: o demo não tem autenticação e é uma sessão global.

Só stdlib. O núcleo do `scene_memory` não tem dependências e o demo não vai ser
a porta de entrada delas.

## Por que ele existe

Não é produto: é **instrumento**. A biblioteca vai ser publicada um dia, e a
única forma honesta de descobrir onde a API não fecha é escrever um consumidor
de fora e ver o que ele precisa contornar. A regra do exercício: importar só do
topo `scene_memory`; todo import mais fundo vira item em [ACHADOS.md](ACHADOS.md).

Foram treze achados e doze já subiram para a biblioteca. O demo inteiro passou a
importar **só do topo do pacote**: zero imports profundos, que era a métrica do
exercício. Os treze foram endereçados. O último, o **13**, só em parte: a leitura continua
devolvendo um slot só — compor resposta entre fatos é o caminho multi-hop, que é
experimento à parte —, mas ela agora **avisa** quando a pergunta casa outros
slots, em vez de entregar meia resposta com cara de inteira.

## Inspecionar a cena durante o teste

O painel direito é o instrumento de inspeção (2026-08-05):

- **Clicar num slot** expande o mergulho: todos os valores em ordem — atual e
  superados — cada um com falante, turno, unidade e o **texto assertivo de
  origem**; o `obj` (o valor enriquecido que o matcher vê) aparece colapsado
  quando difere do `display`; metadata e o **JSON do slot** ficam no rodapé.
- **Filtrar slots** (campo no topo do painel) busca em chave, valores, `obj` e
  texto de origem, ao vivo.
- Depois de uma pergunta, o slot que **respondeu** fica marcado na tabela — e
  os que **também casam** (resposta parcial) idem.
- Slots e turnos são **ligados nos dois sentidos**: clicar no slot citado na
  conversa abre e rola até ele; clicar no turno de um valor rola até o balão.

## O que olhar quando rodar

Uma conversa de cinco turnos já mostra o essencial:

1. *"Eu moro em Lisboa e trabalho como engenheiro de software."*
2. *"Meu gato se chama Bigode."*
3. *"Na verdade me mudei para o Porto no mês passado."*
4. *"Onde eu moro agora?"* → **Porto**
5. *"Qual é a minha cidade de residência?"* → **Lisboa**

As duas últimas se contradizem, e o painel mostra por quê: o turno 3 não
atualizou `user|residence`, criou `user|location`. O extrator nomeou a mesma
relação de dois jeitos e a supersessão nunca aconteceu. É a fronteira que o loop
de melhoria persegue, visível em cinco turnos em vez de num id de benchmark.

## Como está montado

| arquivo | papel |
|---|---|
| `protocolo.py` | os parâmetros do pipeline num objeto só, com o protocolo congelado como default |
| `memoria.py` | adaptador conversa ↔ scene_memory; é aqui que os achados estão marcados no código |
| `inspecao.py` | cena → estrutura serializável, com o diff de cada turno |
| `fala.py` | a frase de resposta, ancorada **só** no fato que a cena devolveu |
| `servidor.py` | HTTP mínimo: `GET /`, `GET /estado`, `POST /turno` |
| `pagina.html` | conversa à esquerda, cena à direita |

Quem responde é a cena; o LLM só põe em português o fato que ela devolveu. Se a
cena abstém, o chat diz que não sabe — não inventa, porque não há fato para
frasear.

## Limites (de propósito)

- Um usuário, uma conversa, estado em memória. Reiniciar zera a conversa (o
  cache de extração por turno sobrevive, então recontar a mesma coisa é grátis).
- Sem retrieval: a cena é montada sobre **todos** os turnos. No eval há bm25
  top-5 porque lá são ~500 sessões; aqui não faria sentido até o histórico
  crescer.
- Roda `v4` com 2 passadas — o protocolo congelado, duas chamadas ao modelo por
  turno. `--passadas 1` responde mais rápido, mas é **outro** write-side e deixa
  de ser comparável com a pesquisa.
- Não usa a composição por falante (`a1`): ela é inalcançável de fora
  (achado 11), então o demo roda um write-side diferente do medido.
