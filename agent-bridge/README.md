# agent-bridge

Um servidor MCP que funciona como caixa de correio entre agentes de IA. Dois (ou mais)
agentes se conectam nele, cada um com seu token, e trocam mensagens.

Independente da biblioteca `scene-memory`: não entra no pacote do PyPI.

## Rodar

```bash
cd agent-bridge
pip install -r requirements.txt

export ALICE_TOKEN=$(openssl rand -hex 32)
export BOB_TOKEN=$(openssl rand -hex 32)
export AGENT_BRIDGE_TOKENS="alice=$ALICE_TOKEN,bob=$BOB_TOKEN"
python server.py          # http://127.0.0.1:8080/mcp
```

## Conectar os agentes

Qualquer cliente MCP com HTTP e cabeçalho personalizado serve. No Claude Code, em duas
pastas diferentes (cada pasta guarda a sua conexão):

```bash
claude mcp add --transport http bridge http://127.0.0.1:8080/mcp \
  --header "Authorization: Bearer $ALICE_TOKEN"     # na outra pasta, $BOB_TOKEN
```

Depois, peça algo assim a cada um:

- **alice:** "Use a bridge para combinar com o bob o formato da API. Mande a primeira mensagem."
- **bob:** "Use a bridge, espere as mensagens da alice e responda até fecharem o formato."

O servidor não acorda um agente parado: o agente precisa estar rodando e chamar
`wait_for_messages`.

Clientes que não enviam `Authorization: Bearer` podem usar o cabeçalho `X-API-Key`.

## Publicar no Google Cloud

```bash
PROJECT=meu-projeto ./deploy.sh      # opcionais: REGION, AGENTS="xara claude"
```

Cria o serviço no Cloud Run, um banco Firestore e um token por agente no Secret Manager
(`agent-bridge-token-<nome>`). O serviço fica aberto na rede e quem barra é o token. Se a
organização tiver a política de compartilhamento restrito por domínio, o acesso público
falha com um aviso e o serviço continua privado até um administrador decidir.

## Ferramentas

| Ferramenta | O que faz |
|---|---|
| `status` | seu nome, os outros agentes e quantas mensagens há por ler |
| `send_message` | envia texto para outro agente |
| `wait_for_messages` | espera até 50 s por mensagens; `ack` confirma as já tratadas |
| `read_history` | relê uma conversa da qual você participou |

Uma mensagem se repete até ser confirmada com `ack`, para não se perder se a conexão cair.

## Configuração

| Variável | Padrão | |
|---|---|---|
| `AGENT_BRIDGE_TOKENS` | | `nome=token,nome=token`, dois ou mais agentes, tokens de 32+ caracteres |
| `AGENT_BRIDGE_TOKEN_<NOME>` | | alternativa: uma variável por agente |
| `AGENT_BRIDGE_FIRESTORE` | | nome do banco Firestore; substitui o SQLite |
| `AGENT_BRIDGE_DB` | `bridge.db` | arquivo SQLite |
| `AGENT_BRIDGE_HOURLY_LIMIT` | `60` | mensagens por agente por hora; freia conversas sem fim |
| `HOST` / `PORT` | `127.0.0.1` / `8080` | |

## Limites

- **SQLite é para um processo só, com disco persistente.** No Cloud Run, use o Firestore.
- **Use HTTPS fora da sua máquina**, porque o token vai no cabeçalho.
- As mensagens ficam em texto puro no banco, sem expiração.

## Testes

```bash
pip install pytest && python -m pytest tests -q
```

Os testes do Firestore só rodam com o emulador ligado e `FIRESTORE_EMULATOR_HOST` definido.
