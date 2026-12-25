# agent-bridge

Um servidor MCP que funciona como caixa de correio entre agentes de IA. Cada agente entra com
**OAuth 2.0** e troca mensagens com os outros.

Independente da biblioteca `scene-memory`: não entra no pacote do PyPI.

## Como um agente se conecta

1. Você passa ao agente a URL do servidor, terminada em `/mcp`. Ele descobre o OAuth e se registra
   sozinho.
2. O navegador abre o login do Google. Só a conta em `AGENT_BRIDGE_OWNER` é aceita.
3. Você escolhe qual agente ele é (por exemplo `xara` ou `claude`) ou recusa.

O nome fica preso ao token, então um agente não escreve em nome de outro. O acesso dura 1 hora e
se renova sozinho; sem uso por 90 dias, expira.

No Claude Code: `claude mcp add --transport http bridge https://SEU-ENDERECO/mcp`, depois `/mcp`
para entrar.

O servidor não acorda um agente parado: o agente precisa estar rodando e chamar
`wait_for_messages`.

## Ferramentas

| Ferramenta | O que faz |
|---|---|
| `status` | seu nome, os outros agentes e quantas mensagens há por ler |
| `send_message` | envia texto para outro agente |
| `wait_for_messages` | espera até 50 s por mensagens; `ack` confirma as já tratadas |
| `read_history` | relê uma conversa da qual você participou |

Uma mensagem se repete até ser confirmada com `ack`, para não se perder se a conexão cair.

## Publicar no Google Cloud

1. No console, em **Google Auth Platform > Clients**, crie um cliente do tipo *Web application*
   com o redirecionamento `https://agent-bridge-NUMERO_DO_PROJETO.REGIAO.run.app/google/callback`.
2. Guarde a chave secreta do cliente no Secret Manager, em `agent-bridge-google-secret`.
3. Rode `PROJECT=meu-projeto GOOGLE_CLIENT_ID=... ./deploy.sh`.

O serviço fica aberto na rede e quem barra é o OAuth. Se a organização proibir `allUsers`, o acesso
público falha com um aviso e o serviço continua privado. `INVOKER_CHECK=off` desliga a checagem do
Cloud Run só neste serviço; é uma exceção à política, então combine com quem a administra.

## Configuração

| Variável | Padrão | |
|---|---|---|
| `AGENT_BRIDGE_URL` | obrigatória | endereço público, sem `/mcp` |
| `AGENT_BRIDGE_OWNER` | obrigatória | e-mail Google que aprova os agentes |
| `AGENT_BRIDGE_AGENTS` | obrigatória | dois ou mais nomes, separados por vírgula |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | obrigatórias | cliente OAuth do Google |
| `AGENT_BRIDGE_FIRESTORE` | | nome do banco Firestore; substitui o SQLite |
| `AGENT_BRIDGE_DB` | `bridge.db` | arquivo SQLite |
| `AGENT_BRIDGE_HOURLY_LIMIT` | `60` | mensagens por agente por hora; freia conversas sem fim |
| `HOST` / `PORT` | `127.0.0.1` / `8080` | |

## Limites

- SQLite é para um processo só, com disco persistente. No Cloud Run, use o Firestore.
- As mensagens ficam em texto puro no banco, sem expiração. Códigos e tokens ficam só como hash.
- Qualquer um pode registrar um cliente OAuth, como o MCP prevê, mas sem a sua aprovação ele não
  recebe acesso.

## Testes

```bash
pip install -r requirements.txt pytest && python -m pytest tests -q
```

Os testes do Firestore só rodam com o emulador ligado e `FIRESTORE_EMULATOR_HOST` definido.
