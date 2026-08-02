# Rails de agentes: a infraestrutura entre os sistemas

**Horizonte A (6m):** ago/2026 – jan/2027 · **Horizonte B (12m):** ago/2026 – jul/2027
**Referência:** 31/07/2026 · **Decisão que apoia:** roadmap de produto e infraestrutura, 12 meses. Build / buy / wait.
**Escopo:** eixo 4 do briefing, separado por ter base de fontes distinta dos outros três. Eixos 1–3 (infraestrutura, tecnologia, adoção) estão em `pesquisa-desafios-ia-2026-2027.md`.

Este documento é sobre o que falta **entre** os sistemas, não dentro do modelo.

---

## Nota de método e o limite mais importante deste eixo

Verificação adversarial de 3 votos por afirmação, 2 refutações matam. Do eixo de rails, **30 afirmações foram extraídas de 6 fontes primárias e 12 foram verificadas** — 8 confirmadas, 4 refutadas. As 18 restantes não entraram na fila por limite de orçamento: **"não verificado neste ciclo" não é "refutado", e nenhum dos dois é "não existe no mundo".**

Duas fontes coletadas cujas afirmações **não** chegaram à verificação, e que portanto estão ausentes deste relatório sem que isso signifique nada sobre elas: `agenticcommerce.dev` (o Agentic Commerce Protocol) e a página de Intelligent Commerce da Visa — esta última classificada como blog de fornecedor, que por critério do briefing seria no máximo evidência da posição do fornecedor.

**O limite que define este eixo inteiro:** o status **normativo** dos protocolos está verificado em fonte primária — texto de spec, tags de repositório, arquivos de governança. A **adoção real** não está. Nenhum número de integrações independentes em produção, tráfego ou volume transacionado foi verificado para nenhum dos quatro protocolos. Enquanto isso não existir, qualquer afirmação sobre "qual protocolo importa" é anúncio, não medição — inclusive as minhas. O briefing pedia explicitamente para não presumir que os nomes mais citados hoje sejam os que importam, e eu não consigo responder isso com evidência.

Os verificadores desta passagem esgotaram o orçamento de busca da sessão (200/200), o que impediu varredura por fontes contraditórias. As afirmações sobreviventes foram checadas contra o documento primário original — padrão forte para "a spec diz X", que é o tipo de afirmação dominante aqui.

---

## 1. Sumário executivo

1. **Identidade e autorização de agente é gargalo de HOJE, não de 2028.** Na revisão corrente do MCP (2026-07-28) autorização é literalmente **OPCIONAL**, a identidade autodeclarada é explicitamente não confiável para decisão de segurança, e os três RFCs que codificariam delegação, escopo rico e revogação estão ausentes da lista de conformidade. → **Build** sua própria camada.
2. **Nenhum dos quatro protocolos cobre pagamento, liquidação, disputa, estorno ou responsabilidade no núcleo.** No A2A isso é verificável por grep: zero ocorrências de dez termos de pagamento nas tags v1.0.0 e v1.0.1. → **Wait**; não construa dependência de pagamento autônomo de agente na janela.
3. **O trilho agente-a-agente quebrou compatibilidade dentro de 2026 e pulou o aviso.** A política de versionamento do próprio A2A previa uma série 0.4.x marcando nomes legados como deprecated; ela **nunca foi publicada**. Quem integrou em 2025 foi de 0.3.0 direto para uma 1.0 com quebra. → Trate spec de rails como superfície instável; isole atrás de abstração sua.
4. **Os rails de commerce estão sendo definidos por um consórcio de plataformas de distribuição, não por redes de pagamento.** No UCP, o Google detém voto de procuração de todos os assentos abertos até dez/2028, e Visa, Mastercard, PayPal, Adyen e Klarna aparecem apenas como endossantes — nenhum tem assento em Governing Council ou Technical Committee. → Se seu produto depende de commerce agêntico, você está construindo sobre governança de terceiro.
5. **Spec publicada em uma de três verticais anunciadas.** Só Shopping tem spec funcional, com 13 schemas e SDKs. Lodging e Food estão marcados *"coming soon"*, sem schema e sem trimestre-alvo. → Construa contra Shopping se precisar; **não** contra Lodging ou Food, que não existem.
6. **A camada de pagamento está em v0.2 dentro de um processo de padronização sem marco publicado.** O AP2 foi doado à FIDO Alliance, tem dois releases na história e nenhuma designação v1.0; a página de especificações da FIDO não lista nenhum output de agentic auth ou agent payments, nem draft. → Construir é possível hoje; o risco é mudança de spec, não impossibilidade.
7. **Responsabilidade, seguro e volume de pagamento M2M: zero evidência verificada.** Nenhuma jurisprudência, orientação de regulador, regra de rede de cartão ou produto de seguro. Isso é a descoberta, e ela vale mais que um survey de técnicas. → Se seu modelo de negócio exige agente transacionando com recurso jurídico definido, ele exige uma aposta não fundamentada.
8. **A adoção medida de qualquer um destes protocolos é a pergunta que continua aberta.** Nenhum número de integração, tráfego ou volume sobreviveu. → Não escolha protocolo por contagem de logos de anúncio.

---

## 2. Tabela mestre

Probabilidade é INFERÊNCIA MINHA; impacto é sobre empresa de software da camada de aplicação.

| # | Desafio | Gargalo agora ou problema de 2028? | Horiz. | Prob. | Impacto | Conf. |
|---|---|---|---|---|---|---|
| R1 | MCP sem autorização exigível nem primitiva de identidade de agente | **Gargalo de hoje** — morde quem já dá acesso a sistema real | 6m agudo | Alta | Alto | Alta |
| R2 | A2A com quebras em 2026 e núcleo sem pagamento, disputa ou responsabilidade | Gargalo de 12m para interop; pagamento é 2027+ | 12m | Alta | Médio | Alta |
| R3 | UCP/AP2: governança concentrada, spec parcial, sem marco | Gargalo de 12m para commerce agêntico | 12m | Média | Médio | Alta |
| R4 | Responsabilidade, seguro e volume M2M sem nenhuma evidência | **Indeterminado** — a pergunta não tem resposta empírica | — | — | — | Nula |

---

## 3. R1 — MCP: sem baseline exigível de autorização, sem primitiva de identidade de agente

O trilho de conexão agente↔ferramenta não tem baseline **exigível** de segurança nem primitiva de identidade de agente. Autorização é opcional, a identidade autodeclarada é explicitamente não confiável para decisão de segurança, e delegação, concessão de escopo e revogação vivem fora do escopo da spec.

**Evidência.** FATO OBSERVADO — revisão **2026-07-28**, corrente conforme a página de versioning (anterior: 2025-11-25). Na data de referência a spec tem **3 dias**. Seção Protocol Requirements, verbatim:

> *"Authorization is **OPTIONAL** for MCP implementations. When supported: Implementations using an HTTP-based transport **SHOULD** conform to this specification. Implementations using an STDIO transport **SHOULD NOT** follow this specification, and instead retrieve credentials from the environment."*

Note SHOULD, não MUST, mesmo em HTTP. O base protocol reforça: *"All implementations MUST support the base protocol, versioning, and the message patterns. Other components MAY be implemented"* — Authorization está entre os "other components" — e *"clients and servers MAY negotiate their own custom authentication and authorization strategies"*.

Consequência estrutural: **todos** os MUST de segurança da seção security-considerations (validação de audience, PKCE S256, HTTPS, redirect URIs, *"MCP servers MUST validate access tokens before processing the request"*) são **condicionais** a já se ter implementado autorização. O changelog da revisão traz quatro mudanças de autorização — `iss`/RFC 9207, `application_type` em DCR, credenciais keyed por issuer, e depreciação de DCR em favor de Client ID Metadata Documents — e **nenhuma** altera OPTIONAL para REQUIRED. A revisão apertou o "como" e manteve o "se" facultativo.

**Identidade.** FATO OBSERVADO: *"clientInfo and serverInfo are self-reported by the sender and are not verified by the protocol... SHOULD NOT rely on them for security decisions"*. E a revisão tornou o MCP **stateless** — removeu sessões de protocolo e o handshake `initialize` —, então não há âncora de identidade nem em nível de conexão.

**O modelo de autorização é humano→app, não humano→agente→recurso.** FATO OBSERVADO: *"An MCP client acts as an OAuth 2.1 client, making protected resource requests on behalf of a resource owner... The implementation details of the authorization server are beyond the scope of this specification."* Ausentes da lista de Standards Compliance exatamente os três instrumentos que codificariam identidade de agente:

| RFC | O que codificaria | Presente? |
|---|---|---|
| RFC 8693 | Token exchange — cadeia de delegação, actor claims | Não |
| RFC 9396 | Rich authorization requests — escopo estruturado por tarefa | Não |
| RFC 7009 | Token revocation | Não |

Não há actor claims, cadeia de delegação, atestação nem seção de revogação. A única distinção próxima é por grant type: *"Clients acting on behalf of a user SHOULD attempt the step-up authorization flow. Clients acting on their own behalf (client_credentials clients) MAY..."*

**As duas extensões oficiais não resolvem.** Enterprise-Managed Authorization (stable) usa RFC 8693, mas sobre a identidade **do usuário**, não do agente. Client Credentials (draft) é M2M *"without user interaction"* — sem delegação, escopo de usuário ou revogação.

**Precisões para não exagerar.** Escopo **não** está inteiramente fora da spec: há maquinário normativo do lado do cliente — Scope Selection Strategy, `scope` no `WWW-Authenticate`, `403 insufficient_scope`, Step-Up Authorization Flow com união de escopos, *"Servers MUST account for scope hierarchies"*. O que fica no authorization server é definição, concessão, consentimento e revogação. E "não há baseline" deve ser lido como **"não há gatilho obrigatório"**: uma vez que o servidor opte por se proteger sobre HTTP, o baseline imposto é rígido (OAuth 2.1, RFC 9728 MUST, RFC 8707 MUST, validação de audience MUST).

**Refutada (1-2), não usar:** a tese de risco concreto de retrabalho por DCR depreciado em favor de Client ID Metadata Documents em draft -00. **Não verificada:** a premissa acessória de que o MCP é o protocolo mais adotado de conexão agente↔ferramenta — precisa de fonte própria de integrações ou tráfego.

**Gargalo agora ou 2028?** **Agora.** O raciocínio: a lacuna não é de capacidade futura, é de ausência de obrigação presente num protocolo que já está em uso conectando agentes a sistemas reais. Quem sente primeiro é quem der a um agente credencial de sistema de produção — o problema aparece na primeira due diligence de segurança de um cliente enterprise, não numa falha técnica.

**Indicador antecedente:** uma revisão que mova Authorization de OPTIONAL para REQUIRED em transporte HTTP, ou que inclua RFC 8693/9396/7009 em Standards Compliance. Fonte: página de versioning do MCP. Cadência observada: 25/11/2025 → 28/07/2026, ~8 meses — logo há chance material de nova revisão dentro dos 12 meses.

**Para este desafio não se materializar:** bastaria que a maior parte das implantações reais rodasse sobre STDIO com credencial de ambiente em perímetro confiável, caso em que a facultatividade em HTTP não importa. Não tenho dado de distribuição de transporte em produção — é lacuna.

**Roadmap: build.** Sua própria camada de identidade de agente, escopo por tarefa e revogação, com trilha de auditoria. Não é diferencial de produto, é pré-requisito para vender a cliente que faça due diligence. Assuma que vai reescrever parte disso quando o padrão estabilizar, e desenhe com essa camada isolada atrás de interface própria — o custo da abstração é o seguro contra a próxima revisão.

**Confiança: alta.** Sustenta o nível: é texto normativo citado verbatim de fonte primária, não interpretação de terceiro.

---

## 4. R2 — A2A: 1.0.0 recente, com quebras, e núcleo sem pagamento nem responsabilidade

O trilho agente↔agente é jovem e instável dentro de 2026, e seu núcleo não cobre pagamento, liquidação, limite de valor, disputa, estorno nem responsabilidade. Qualquer transação teria de vir como extensão opt-in, sem garantia de interoperabilidade entre fornecedores distintos.

**Cronologia.** FATO OBSERVADO — releases do repositório canônico `a2aproject/A2A` via API do GitHub: **v0.3.0 em 30/07/2025**, **v1.0.0 em 12/03/2026T16:34:41Z**, **v1.0.1 em 28/05/2026T11:34:36Z**. A rampa de depreciação prevista pela própria política de versionamento — *"0.4.x: Legacy names marked 'deprecated' in SDKs and schemas"* — **nunca foi publicada**. Quem integrou em 2025 foi de 0.3.0 direto para uma 1.0 com quebra, sem release intermediária de aviso.

**Quebras documentadas no Appendix A:**
- A.2.1, *"Breaking Change: Kind Discriminator Removed"*: *"Version 1.0 introduces a breaking change in how polymorphic objects are represented... This affects Part types and streaming event types"*, com exemplo do padrão legado v0.3.x usando `"kind": "text"`.
- A.2.2, *"Breaking Change: Extended Agent Card Field Relocated"*: `supportsExtendedAgentCard` sai do topo para `capabilities.extendedAgentCard`.

**Quebras nas release notes que não estão no Appendix A:** remoção dos flows OAuth2 implicit e password; consolidação de `TaskPushNotificationConfig` com `PushNotificationConfig`; remoção do campo `final` de `TaskStatusUpdateEvent`; e refatoração grande separando o protocolo de aplicação do mapeamento de transporte.

**Ausência de pagamento — verificada por grep**, não por leitura seletiva. Nas tags versionadas v1.0.0 e v1.0.1 de `docs/specification.md`, zero ocorrências de: *payment, billing, settlement, invoice, chargeback, refund, dispute, escrow, price, currency*. O único hit de *liabilit* é substring de *"reliability guarantees"* (§3.5.3, sobre entrega de push notification) — não é responsabilidade jurídica.

**Por que extensão não resolve.** §2.2 e §4.6: extensões são declaradas opcionalmente no AgentCard e exigem opt-in do cliente via header `A2A-Extensions`. §4.6.3: *"If a client requests a version of an extension that the agent does not support, the agent SHOULD ignore the extension for that interaction and proceed without it... It MUST NOT fall back to a previous version of the extension automatically."* Existe `ExtensionSupportRequiredError` (-32008) porque o cliente pode não suportar a extensão exigida. **Opt-in bilateral com degradação silenciosa é o oposto de garantia de interoperabilidade de pagamento entre fornecedores.**

**Refutadas (0-3), não usar** — e eu havia afirmado ambas erradamente numa síntese anterior:
- que o A2A não define primitiva de identidade de agente;
- que descoberta e confiança são inteiramente autodeclaradas, sem atestação.

**Precisões.** Cite v1.0.0/v1.0.1 (12/03/2026 e 28/05/2026), já que a corrente é a 1.0.1 e patch não afeta compatibilidade por §3.6. A recomendação do próprio Appendix A é migração **ou** dual-handling durante transição, não necessariamente rewrite. E "sem garantia de interoperabilidade" é leitura correta do texto normativo, mas **não** equivale a "não há interop na prática": se uma extensão comum ganhar adoção cruzada, existe interop de fato — apenas não garantida pelo núcleo.

**Gargalo agora ou 2028?** **Interop é gargalo de 12 meses; pagamento sobre A2A é 2027+.** O raciocínio: a instabilidade de spec já custa retrabalho hoje a quem integrou em 2025, e isso é mensurável. Pagamento no núcleo não está em rascunho sequer, então não há o que esperar dentro da janela.

**Indicador antecedente:** publicação de uma extensão de pagamento no A2A com mais de uma implementação independente declarada, ou de uma série 0.4.x/1.1 com política de depreciação cumprida.

**Para não se materializar:** bastaria que uma única extensão de pagamento fosse adotada simultaneamente pelos dois lados de pares relevantes — o que é possível e não observável pela spec.

**Roadmap: wait** em apostar arquitetura de pagamento sobre A2A. Se precisar de agente-a-agente na janela, trate como integração ponto a ponto com contrato bilateral e versão fixada, não como padrão interoperável.

**Confiança: alta** — cronologia e ausências verificadas contra tags versionadas do repositório canônico.

---

## 5. R3 — UCP e AP2: governança concentrada, spec parcial, processo sem marco

Os rails de commerce agêntico estão sendo definidos por um consórcio de plataformas de distribuição, com spec publicada em apenas uma das três verticais anunciadas e a camada de pagamento em v0.2 dentro de um processo de padronização sem marco publicado. Redes de cartão estão em posição de adesão, não de definição.

**Composição.** FATO OBSERVADO — UCP, acesso 31/07/2026, rodapé *"Copyright 2026 UCP Authors"*, Apache-2.0. Cabeçalho *"Co-developed by industry leaders"*:

| Vertical | Co-desenvolvedores |
|---|---|
| Shopping | Google, Shopify, Etsy, Wayfair, Target, Walmart, Amazon, Microsoft, Meta, Salesforce, Stripe |
| Lodging | Amadeus, Booking.com, Expedia Group, Google, Hilton, Marriott, Trip.com |
| Food | DoorDash, Google, Square, Toast, Uber Eats |

Seção **separada** *"Endorsed across the ecosystem"* (~70+ empresas, **não** "50+") inclui Visa, Mastercard, Amex, PayPal, Adyen, Affirm, Klarna. Nenhuma menção a Linux Foundation, W3C, OASIS ou OpenWallet; as referências normativas são AP2, A2A, MCP e OAuth 2.0.

**Governança.** FATO OBSERVADO — GOVERNANCE.md do org `Universal-Commerce-Protocol`: *"GC serves as the ultimate owner of all UCP assets. Google acts as the custodian of the UCP.dev domain"*. Governing Council de 5 assentos, 1 permanente para cada fundadora (Google e Shopify), e **"Google holds proxy vote for all open seats until Dec 2028"**. Shopping TC com 8 de 16 votos permanentes das fundadoras; Food TC com 10 de 16 permanentes, **6 do Google**. MAINTAINERS.md: GC preenchido = Amit Handa (Google), Ilya Grigorik (Shopify), Twum Djin (Stripe), mais 2 assentos abertos.

**A assimetria que interessa para decisão:** Visa, Mastercard, PayPal, Adyen, Affirm e Klarna **não aparecem em nenhum roster** de GC, Shopping TC ou Food TC. Um PSP incumbente (Stripe) tem assento fundador, enquanto as redes de cartão e PSPs rivais são endossantes. Quem escreve a regra de commerce agêntico, hoje, é a camada de distribuição.

**Não é claim reciclada de 2025:** org criada em 13/11/2025, atas de TC e GC de 10/07/2026, push no repo `ucp` em 31/07/2026.

**Escopo publicado.** Só Shopping tem spec funcional — Checkout, Identity Linking, Order — com **13 schemas** em `source/schemas/shopping/` (`cart`, `checkout`, `order`, `payment`, `fulfillment`, `split_payments`, `ap2_mandate`, `buyer_consent`, `catalog_search`, `catalog_lookup`, `discount`, `permalink`, `types`), repo de conformance e SDKs oficiais JS e Python. Lodging e Food estão marcados *"Detailed specifications coming soon!"*, sem diretório de schema — busca no org retorna 7 hits de "lodging", todos em docs, CSS e atas — e o `roadmap.md` descreve ambos em tempo futuro, **sem trimestre-alvo**.

**AP2.** FATO OBSERVADO: o site apresenta *"AP2 v0.2 Release and FIDO Alliance Donation"* e *"Standardization of the specification will continue within the Agentic Authentication Technical and Payments Technical Working Groups in FIDO"*. A spec no repositório se titula *"Agentic Payment Protocol (v0.2)"*, com commit *"feat: Release Ap2 v0.2 (#233)"* em 28/04/2026 e apenas **dois releases na história** (v0.1.0 em 16/09/2025, v0.2.0 em 28/04/2026) — nenhuma designação v1.0, stable ou final. Press release da FIDO de 28/04/2026: contribuições *"will be reviewed and further developed through the FIDO Alliance's collaborative standards process"*; Agentic Authentication TWG presidido por CVS Health, Google e OpenAI; Payments TWG por Mastercard e Visa. Sobre prazo, apenas: *"Work has commenced within these workstreams, and the FIDO Alliance will provide reports as it progresses."* E `fidoalliance.org/specifications` lista somente U2F, UAF e CTAP — **nenhum output de agentic auth ou agent payments, nem draft**. O versionamento de mandate no AP2 (sufixo numérico em `vct`, *"A future incompatible schema revision would introduce a new suffix"*) antecipa revisão incompatível.

**Precisões.** "Spec parcial" **não** é vaporware: Shopping é implementável com tooling, e equipes constroem contra o AP2 v0.2 hoje (SDK, samples Python/Go/Android, caminho de integração com UCP). O que a evidência sustenta é **risco de mudança de spec sob processo aberto sem marco**, não impossibilidade de construir. A leitura de governança teve voto 2-1. **Refutada (0-3):** que a página do UCP não publique nenhum número de versão, programa de conformidade ou contagem de integrações — não use essa formulação.

**Gargalo agora ou 2028?** **Gargalo de 12 meses para quem tem commerce agêntico no roadmap; fora da janela para os demais.** O raciocínio: Shopping é construível hoje, então não trava implantação — o que trava é comprometer arquitetura com uma spec cuja governança tem voto de procuração concentrado até dez/2028 e cujas outras duas verticais não existem.

**Indicador antecedente:** publicação de schema para Lodging ou Food no repo do UCP; ou qualquer draft de agentic auth / agent payments em `fidoalliance.org/specifications`.

**Para não se materializar:** uma designação v1.0 do AP2 sob processo FIDO com data, ou entrada das redes de cartão no Governing Council do UCP — o que converteria "governança de terceiro" em "padrão multilateral".

**Roadmap:** se commerce agêntico está no roadmap de 12 meses, implemente contra UCP Shopping **atrás de abstração sua** e orce reescrita. **Não** construa contra Lodging ou Food — não há spec. E não trate endosso de rede de cartão como sinal de que a rede define a regra: ela não está na mesa.

**Confiança: alta** para composição, governança e escopo publicado — todos verificados em arquivos do repositório e páginas primárias datadas.

---

## 6. R4 — Responsabilidade, recurso, seguro e volume de pagamento M2M: zero evidência

Esta é a resposta, e é sobre o processo tanto quanto sobre o mundo. **Nenhuma** jurisprudência, orientação de regulador financeiro, regra de rede de pagamento ou produto de seguro foi verificado. Nenhum volume transacionado, limite de valor ou mecanismo de disputa e estorno. A afirmação de que a capacidade virou produto de hyperscaler — Payments no Bedrock AgentCore — foi votada **1-2 e não sobreviveu**; e mesmo se tivesse sobrevivido, seria evidência de disponibilidade de produto, não de adoção medida.

O briefing pede, para cada item deste eixo, a mesma pergunta operacional: gargalo que trava implantação nos próximos 6-12 meses, ou problema de 2028 discutido cedo demais? Para responsabilidade e recurso, **eu não consigo responder com evidência**, e prefiro dizer isso a escolher um lado.

A única pista é indireta e vale pouco: a ausência total do tema no núcleo do A2A e a inexistência de spec final na FIDO sugerem "não é gargalo ativo, porque ninguém está em produção com volume não-trivial". Mas isso é inferência a partir de ausência — e a ausência aqui é também consequência do orçamento de busca esgotado, não prova de que a bibliografia não exista. Uma fonte coletada e não verificada neste ciclo tratava exatamente disso (Baker McKenzie sobre responsabilidade legal por agentes de IA nos EUA, jun/2026); ela não entrou na fila e não posso citá-la como evidência.

**Roadmap:** não construa dependência de pagamento autônomo de agente na janela de 12 meses. Se o modelo de negócio exige agente transacionando com recurso jurídico definido, ele exige uma aposta que a evidência disponível não fundamenta — e essa é uma decisão de risco consciente, não uma escolha técnica.

**Confiança: nula.** Não há o que sustentar em nenhuma direção.

---

## 7. Painel de monitoramento

| O que | Onde | Freq. | Limiar que muda a conclusão |
|---|---|---|---|
| Authorization OPTIONAL → REQUIRED; entrada de RFC 8693/9396/7009 | Página de versioning e Standards Compliance do MCP | Mensal | Mudança para REQUIRED → R1 cai muito |
| Série 0.4.x/1.1 com política de depreciação cumprida; extensão de pagamento com 2+ implementações independentes | Releases de `a2aproject/A2A` | Mensal | Qualquer uma → R2 enfraquece |
| Schema de Lodging ou Food | Repo `Universal-Commerce-Protocol` | Mensal | Publicação → parte de R3 resolve |
| Entrada de rede de cartão no Governing Council | MAINTAINERS.md do UCP | Trim. | Qualquer assento → R3 muda de natureza |
| Output de agentic auth ou agent payments | `fidoalliance.org/specifications` | Trim. | Qualquer draft publicado → R3 e R4 mudam |
| Designação v1.0 do AP2 com data | `ap2-protocol.org` e repo | Trim. | v1.0 com data → risco de spec cai |
| Primeira decisão judicial ou orientação de regulador sobre dano causado por agente autônomo | Bases de decisão judicial; reguladores financeiros | Trim. | Qualquer uma → R4 deixa de ser indeterminado |
| Número de integrações independentes em produção, tráfego ou volume | Qualquer fonte com metodologia publicada | Contínuo | Existir → resolve o limite central deste eixo |

---

## 8. Visão contrária

**1. "Os protocolos de agente já convergiram; é só escolher um."** A evidência normativa diz o contrário dentro de 2026: o MCP mudou de revisão em 28/07/2026 e ainda mantém autorização facultativa; o A2A chegou a 1.0.0 em 12/03/2026 com quebras e pulou a própria rampa de depreciação; o AP2 está em v0.2 sem marco na FIDO; o UCP publicou uma de três verticais. Convergência de **discurso** não é convergência de **spec**.

**2. "Endosso de Visa e Mastercard significa que as redes de pagamento estão definindo o rail."** Não neste rail. No UCP elas estão na seção de endossantes e ausentes de todo roster de governança, enquanto um PSP incumbente tem assento fundador e o Google detém procuração dos assentos abertos até dez/2028. No AP2, elas presidem um TWG da FIDO que ainda não produziu draft público. Posição de adesão, não de definição.

**3. "Identidade de agente é problema de 2028."** É o inverso da leitura que a evidência sustenta. Identidade é o **único** item deste eixo que morde hoje, porque a lacuna não é de capacidade futura — é de ausência de obrigação num protocolo já em uso ligando agentes a sistemas reais. O que é de 2027+ é pagamento M2M interoperável e responsabilidade, exatamente os dois temas que recebem mais atenção pública.

---

## 9. Lacunas de evidência

1. **Adoção medida — a lacuna que define este eixo.** Qual protocolo tem tráfego, número de integrações independentes ou implantações em produção **medidos**, não anunciados? Zero evidência para MCP, A2A, UCP e AP2. Sem isso, o briefing pedia para não presumir que os nomes mais citados sejam os que importam, e eu não consigo cumprir esse pedido.
2. **Volume de pagamento M2M em produção**, sob regra explícita de rede de pagamento, com limites de valor e mecanismo de disputa e estorno. Zero. Não sei distinguir piloto de produção porque não tenho número de nenhum dos dois.
3. **Responsabilidade, recurso e seguro.** Zero jurisprudência, orientação regulatória ou produto de seguro verificado. Uma fonte relevante foi coletada e não verificada neste ciclo.
4. **Descoberta e confiança.** As duas afirmações que tratavam disso no A2A foram refutadas 0-3, e não tenho substituta verificada. Não sei dizer, com evidência, como um agente decide confiar em outro serviço — nem se reputação, atestação ou sandbox existem em forma implantada.
5. **Distribuição de transporte em produção no MCP** (HTTP vs STDIO). É o dado que determina se a facultatividade de autorização em HTTP importa na prática, e é o falsificador mais direto de R1.
6. **Agentic Commerce Protocol e Visa Intelligent Commerce** foram coletados com afirmações extraídas, mas não verificados por limite de orçamento. Ausência deste relatório não é julgamento sobre eles.

**Causa comum:** dos 30 claims extraídos neste eixo, 12 foram verificados; e os verificadores esgotaram o orçamento de busca da sessão (200/200), o que impediu varredura por fontes contraditórias e por dados de adoção que não estivessem em documentos primários já identificados. As lacunas 1 e 3 são as que eu atacaria primeiro, e nenhuma das duas se resolve lendo specs — exigem telemetria de fornecedor com metodologia publicada e bases de decisão judicial.
