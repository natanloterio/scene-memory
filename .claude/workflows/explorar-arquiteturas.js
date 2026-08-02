export const meta = {
  name: 'explorar-arquiteturas',
  description: 'Explora arquiteturas alternativas até o TETO MEDIDO de cada categoria: calibra a régua, ataca a busca (o único gargalo que sobrou), despacha por forma de pergunta e só então mexe no leitor — com portão de morte em cada fase',
  whenToUse: 'Lançar só com decisão explícita. Gasta ~15 mil chamadas de modelo em Vertex e leva horas. Ler results/extractor_experiment/ e os commits de 2026-08-02 antes: onze braços já foram falsificados e estão listados no script para não serem repetidos.',
  phases: [
    { title: 'Régua', detail: 'corretor, gabaritos insatisfazíveis e teto de oráculo das 4 categorias sem um — não melhora nada, desbloqueia tudo' },
    { title: 'Busca', detail: 'embeddings reais, seletor LLM e recuperação por instância; cobertura medida ANTES de qualquer chamada de leitor' },
    { title: 'Despacho', detail: 'roteador de forma de pergunta para representação, leitor e orçamento' },
    { title: 'Leitura', detail: 'auto-consistência e contagem programática — a menor folga medida' },
    { title: 'Síntese', detail: 'o placar novo contra o teto, e o que ficou fora de alcance' },
  ],
}

// ---------------------------------------------------------------- constantes
const REPO = '/media/loterio/workspace/workspace/research/scene-memory'
const PY = '/home/loterio/anaconda3/bin/python3'
const DIR = `${REPO}/results/extractor_experiment`
const MODELO = 'vertex:gemini-3-flash-preview'

// O conjunto. 422 perguntas não-KU do LongMemEval-S, pré-registrado como
// held-out em docs/prereg-heldout.md.
const CATEGORIAS = {
  'multi-session': 133,
  'temporal-reasoning': 133,
  'single-session-user': 70,
  'single-session-assistant': 56,
  'single-session-preference': 30,
}

// Estado em 2026-08-02, tudo medido com previsão commitada ANTES da rodada.
const HOJE = {
  'multi-session': { acerto: '58%', config: 'k=10/2000 + enumerar v2', teto: null },
  'multi-session · contagem (113)': { acerto: '70%', config: 'texto cru do top-20, 38834 palavras', teto: '82%' },
  'temporal-reasoning': { acerto: '71%', config: 'data da sessão no render + extrator datado', teto: null },
  'single-session-user': { acerto: '86%', config: 'k=5/600, o tronco sem desvio', teto: null },
  'single-session-assistant': { acerto: '89%', config: 'k=5/600, extração dos dois falantes', teto: null },
  'single-session-preference': { acerto: '17%', config: 'k=5/600 — NUNCA foi tocada', teto: null },
}

// A DECOMPOSIÇÃO que define o alvo desta exploração. Medida nas 113 de contagem.
const DECOMPOSICAO = `
                       palavras  cobertura  acerto   acerto QUANDO coberta
  sistema (fatos)         2000      79%      59%          71%
  texto cru top-10       18724      79%      66%          81%
  texto cru top-20       38834      88%      70%          78%
  texto cru TODAS        78983     100%      70%          70%
  oráculo (ouro)          6091     100%      81%          81%

A última coluna é DEGRADAÇÃO POR COMPRIMENTO: plana até 19 mil palavras, -3 em
39 mil, -11 em 79 mil. Os dois efeitos se cancelam no limite e há um ótimo em
k=20. Os 12 pontos entre 70% e o teto de 82% são INTEIRAMENTE cobertura de
busca — é o único fator que sobrou depois de onze intervenções em representação.
`

// ------------------------------------------------------- lições que custaram
const LICOES = `
LIÇÕES JÁ PAGAS NESTA BANCADA — não as repita:

1. ONZE BRAÇOS JÁ FORAM FALSIFICADOS. Não os proponha de novo, e não proponha
   variações cosméticas deles sem um mecanismo que explique por que seria
   diferente. Efeito medido nas perguntas de contagem de multi-sessão:
     mais busca k=5→20 ......................... ~0
     acervo INTEIRO sem top-k .................. -1  (a seleção já cobria 84%)
     mais orçamento 2000→5291 palavras ......... ~0
     escopo perfeito (só as sessões de ouro) .... 0
     +33% de fatos (união de dois sorteios) .... -1
     classe do evento no fato .................. -1
     datas em multi-sessão ..................... -3 e -9
     citação no lugar da tripla ................ +1  (conserta 12, quebra 11)
     ranquear pela frase de origem ............. -6
     varredura em duas passadas ................ -5
     localizador de sessão por fatos ........... 31% de cobertura contra 51% do BM25
   O único que pagou foi ENUMERAR ANTES DE CONTAR: +6 nas 113.

2. TODA MUDANÇA GLOBAL É SOMA ZERO. Datar ajuda temporal +30 e fere
   multi-sessão -9. Citar ajuda contagem e fere temporal -6. As duas categorias
   fracas querem representações OPOSTAS, e isso está medido nas duas direções.
   Qualquer proposta de "um formato melhor para todos" já foi respondida: não
   existe. O que existe é despacho por forma de pergunta.

3. DUAS MUDANÇAS NUM BRAÇO SÓ CUSTARAM -15. A v1 do enumerar trocava a última
   frase do prompt por um bloco com DUAS coisas — enumerar E uma licença para
   dizer "não sei" — e a segunda dominou nas outras três categorias. Uma
   variável por braço, sem exceção.

4. O PISO DE RUÍDO É 1 PERGUNTA EM 122. Medido com dois sorteios do mesmo
   extrator. Efeito menor que isso não é conclusão.

5. TRUNCAGEM É GUARDA, NUNCA RELAXADA. O parser marca truncado quando o
   raw_decode falha, e isso dá FALSO POSITIVO — verifique finish_reason antes de
   invalidar um braço. Mas se finish_reason for MAX_TOKENS, o braço não vale:
   descubra o que cortou.

6. O ORÇAMENTO DE SAÍDA É UMA VARIÁVEL. O braço do teto quase publicou
   "raciocínio custa 15 perguntas" porque com 2048 tokens o modelo gastou tudo
   pensando e 49 de 113 respostas saíram sem a linha ANSWER. Conte e reporte
   quantas respostas vieram sem a linha esperada, sempre.

7. A CHAVE DE CACHE VEM DO PEDIDO REAL (request_fingerprint). Nunca monte a
   string enviada em dois lugares: se o texto do pedido e o texto da chave
   divergirem, o braço lê o cache errado em silêncio.

8. O CORRETOR TEM DOIS FUROS CONHECIDOS, e é por isso que a Fase 0 existe. A
   regra anti-espingarda chaveia na forma do GABARITO e não da pergunta: aceita
   seis itens contra um gabarito longo e recusa uma contagem correta contra um
   gabarito que enumera. Reporte SEMPRE os dois critérios lado a lado — o
   corretor LLM e o substring_match_relaxed.
`

const DISCIPLINA = `
DISCIPLINA OBRIGATÓRIA — é o que dá valor a qualquer número deste repositório:

1. ANTES de rodar qualquer medição, escreva a previsão em
   ${DIR}/previsao_<nome>.json com: de_onde_vem, hipotese, risco_declarado,
   previsao (ponto E faixa), falsificacao (a barra numérica que mata a
   hipótese), regras_de_leitura_declaradas_antes.
2. COMMITE a previsão ANTES de rodar. Mensagem no formato
   "docs(eval): previsao de X, commitada ANTES". Sem isso o resultado não vale.
3. Rode a medição. Escreva resultados_<nome>.json.
4. Commite o resultado com a mensagem dizendo o que aconteceu com a barra,
   inclusive quando falhou. Braço falsificado é resultado publicável.
5. Nunca mude o alvo, o subconjunto ou a barra depois de ver o número.
6. Interpretador: ${PY}. Repositório: ${REPO}.
7. Se o gcloud pedir reautenticação, PARE e reporte — não tente contornar.
`

const GUARDRAILS = `
PROIBIDO:
- rodar medição sem previsão commitada antes
- relaxar guarda de truncagem para "destravar" um braço
- comparar dois braços com configurações diferentes sem declarar o confundimento
- concluir a partir de diferença de 1 ou 2 perguntas
- alterar o corretor E medir um tratamento na mesma rodada
- mexer em código de scene_memory/ sem que a medição peça: os experimentos vivem
  em results/extractor_experiment/
- tocar em benchmark_testing/: os números de lá são de sete frases digitadas à
  mão e existe um LEIA-ME-ANTES.md explicando isso
`

// ------------------------------------------------------------------ esquemas
const MEDICAO = {
  type: 'object',
  required: ['nome', 'rodou', 'resumo', 'barra_passou'],
  properties: {
    nome: { type: 'string' },
    rodou: { type: 'boolean', description: 'false se travou; explique em resumo' },
    resumo: { type: 'string', description: 'até 6 linhas, com os números' },
    numeros: { type: 'object', additionalProperties: true },
    barra_passou: { type: 'boolean' },
    barra_texto: { type: 'string', description: 'a barra como estava escrita na previsão' },
    commits: { type: 'array', items: { type: 'string' } },
    surpresa: { type: 'string', description: 'o que contrariou a previsão, ou vazio' },
  },
}

const COBERTURA = {
  type: 'object',
  required: ['nome', 'cobertura_top10', 'cobertura_top20', 'palavras', 'vale_a_pena'],
  properties: {
    nome: { type: 'string' },
    cobertura_top10: { type: 'number', description: 'fração 0..1 das 113 com TODAS as sessões de ouro' },
    cobertura_top20: { type: 'number' },
    palavras: { type: 'number', description: 'palavras cruas médias no top-10' },
    vale_a_pena: { type: 'boolean', description: 'bate 0.79 no top-10 OU 0.88 no top-20' },
    resumo: { type: 'string' },
  },
}

const TETO = {
  type: 'object',
  required: ['categoria', 'teto', 'hoje', 'fora_de_alcance', 'resumo'],
  properties: {
    categoria: { type: 'string' },
    teto: { type: 'number', description: 'fração 0..1 com evidência perfeita e raciocínio' },
    hoje: { type: 'number' },
    fora_de_alcance: { type: 'number', description: 'perguntas que falham com tudo a favor' },
    quantas_por_defeito_do_medidor: { type: 'number' },
    resumo: { type: 'string' },
  },
}

const contexto = `${LICOES}\n${DISCIPLINA}\n${GUARDRAILS}\n
ESTADO EM 2026-08-02:
${JSON.stringify(HOJE, null, 2)}

A DECOMPOSIÇÃO QUE DEFINE O ALVO:
${DECOMPOSICAO}
`

// ===================================================================== FASE 0
phase('Régua')
log('Fase 0 — calibrar a régua. Não melhora nada e desbloqueia tudo.')

const regua = (await parallel([
  () => agent(`${contexto}

TAREFA 0.1 — O CORRETOR CHAVEIA NA FORMA DA PERGUNTA, NÃO DO GABARITO.

Hoje a regra anti-espingarda de \`leitor.py:SYSTEM_CORRETOR\` diz que uma
resposta com várias alternativas é FALSA, "exceto quando o gabarito é uma
lista". Isso chaveia na forma do GABARITO. O efeito medido: aceita uma
espingarda de seis itens contra um gabarito longo de preferência, e recusa uma
contagem correta contra um gabarito que enumera.

Reescreva a regra para chavear na forma da PERGUNTA: se a pergunta pede UM
valor, várias alternativas é falso; se pede uma lista ou uma recomendação,
julgue o conteúdo.

DEPOIS re-corrija com o corretor novo TODAS as respostas já em cache dos braços
publicados e produza a tabela "antes → depois" por categoria e por braço. Isso
reescreve a comparabilidade de tudo que já foi publicado: o entregável é
justamente o mapa de quanto cada número se move.

Não toque em nenhum leitor. Zero chamada de leitor nesta tarefa.`,
    { label: 'regua:corretor', phase: 'Régua', schema: MEDICAO }),

  () => agent(`${contexto}

TAREFA 0.2 — GABARITOS QUE NENHUM SISTEMA PODE SATISFAZER.

Já existe \`is_unsatisfiable_gold\` e ele contou 34 dos 133 temporais: gabaritos
que põem a alternativa numa segunda frase que o comparador lexical colapsa.

Rode a mesma auditoria nas CINCO categorias. Para cada uma reporte quantos são,
com exemplos, e classifique o motivo: (a) o comparador não alcança, (b) o
gabarito é uma régua e não uma resposta — o caso da preferência, com 58 palavras
de média —, (c) o gabarito é ambíguo ou está errado.

Custo zero de modelo: é código sobre os dados. Entregue a contagem por categoria
e uma recomendação explícita de excluir ou pontuar à parte, com o argumento.`,
    { label: 'regua:gabaritos', phase: 'Régua', schema: MEDICAO }),

  () => agent(`${contexto}

TAREFA 0.3 — O TETO DE ORÁCULO DAS QUATRO CATEGORIAS QUE NÃO TÊM UM.

Só a contagem tem teto medido: 82%, com o texto cru das sessões de ouro e
raciocínio ligado. Temporal, user, assistant e preference não têm, e sem eles
não existe meta honesta para elas.

Use a receita de \`sonda_teto_contagem.py\` sem alterá-la: texto CRU das sessões
que contêm a resposta, sem extração e sem corte, leitor, e um braço com
think=True. Conte e reporte as respostas sem a linha ANSWER — foi assim que
aquele braço quase publicou uma medição quebrada.

Para cada categoria devolva: teto, acerto de hoje, quantas perguntas ficam fora
de alcance com tudo a favor, e quantas dessas são defeito do MEDIDOR e não do
sistema. Devolva um objeto por categoria.`,
    { label: 'regua:tetos', phase: 'Régua', schema: MEDICAO }),
])).filter(Boolean)

const tetosBrutos = regua.find(r => r.nome && /teto/i.test(r.nome))
log(`Fase 0 concluída: ${regua.filter(r => r.rodou).length}/3 rodaram. ` +
    `Tetos: ${tetosBrutos ? tetosBrutos.resumo.slice(0, 160) : 'não medidos'}`)

// ===================================================================== FASE 1
phase('Busca')
log('Fase 1 — busca não-lexical. É o único gargalo que sobrou: vale +12 na contagem.')

// A COBERTURA É MEDIDA ANTES DA LEITURA em cada candidato. Foi assim que o
// localizador por fatos morreu sem custar uma chamada de leitor, e é a razão de
// isto ser pipeline e não parallel: cada candidato segue sozinho para o leitor
// assim que a sua cobertura passa, sem esperar os outros.
const CANDIDATOS = [
  {
    id: 'embeddings',
    prompt: `TAREFA 1.1 — EMBEDDINGS DE VERDADE.

\`scene_memory/retrieve/vector.py\` é um HashingEmbedder: projeção estável de
tokens, ou seja, lexical disfarçado de semântico. Ele não ataca o casamento de
vocabulário, que é a hipótese: a sessão de ouro diz "consulta" e "clínica" onde
a pergunta diz "médico".

Use um modelo de embedding real (Vertex text-embedding, ou local se for mais
barato) sobre o TEXTO CRU das sessões. Meça a cobertura completa do ouro nas 113
perguntas de contagem, em top-3, top-5, top-10 e top-20, contra a linha de base
do BM25: 51%, 61%, 79%, 88%.`,
  },
  {
    id: 'seletor-llm',
    prompt: `TAREFA 1.2 — SELETOR LLM SESSÃO A SESSÃO.

Para cada sessão, uma pergunta ao modelo: "esta sessão pode conter instâncias
de X?". Caro por construção, e é justamente por isso que vale: é o LIMITE
SUPERIOR de qualquer recuperador. Se nem ele melhorar a cobertura, a busca está
resolvida e os 12 pontos ficam inalcançáveis por este caminho.

Rode PRIMEIRO nas 24 perguntas de contagem cujo ouro não está no top-10 —
\`alvos_acervo.descobertas()\` devolve exatamente essa lista. É onde o efeito
pode existir; medir nas 89 cobertas é pagar cinco vezes para medir onde a busca
já acerta. Só estenda para as 113 se pagar nas 24.`,
  },
  {
    id: 'instancia',
    prompt: `TAREFA 1.3 — RECUPERAR INSTÂNCIA, NÃO SESSÃO.

Uma pergunta de contagem precisa de 2,6 sessões que JUNTAS respondem. O BM25
escolhe k sessões cada uma parecida com a pergunta inteira — redundantes entre
si. O objetivo é cobrir o CONJUNTO.

Atenção: a versão gulosa por cobertura de termos já foi medida e empatou (79%
no top-10), e o localizador que pontuava sessão pelos fatos dela foi pior (31%).
Uma proposta nova precisa de um mecanismo diferente desses dois — por exemplo
recuperar sobre instâncias candidatas com deduplicação por evento, e não sobre
sessões. Se você não tiver esse mecanismo, diga isso e devolva vale_a_pena
false: custo zero é melhor que um braço sem hipótese.`,
  },
]

const busca = await pipeline(
  CANDIDATOS,
  (c) => agent(`${contexto}\n\n${c.prompt}\n
NESTA ETAPA, ZERO CHAMADA DE LEITOR. Só cobertura, que é o pré-requisito do
acerto e custa uma fração. Devolva vale_a_pena=true apenas se bater 79% no
top-10 OU 88% no top-20 — o que o BM25 já entrega de graça.`,
    { label: `busca:${c.id}`, phase: 'Busca', schema: COBERTURA }),

  (cob, c) => {
    if (!cob || !cob.vale_a_pena) {
      log(`  ${c.id}: cobertura não bate o BM25 — morto sem gastar leitor`)
      return { nome: c.id, rodou: true, barra_passou: false,
               resumo: `cobertura insuficiente: top10=${cob ? cob.cobertura_top10 : '?'}`,
               morto_na_cobertura: true }
    }
    return agent(`${contexto}

A cobertura de "${c.id}" passou: ${JSON.stringify(cob)}

Agora meça o ACERTO. Registre a previsão e commite ANTES, como sempre. Use o
mesmo leitor e o mesmo orçamento de saída das células de texto cru já
publicadas, para que a única diferença seja de onde vêm as sessões, e declare
qualquer confundimento que sobrar.

Controle: texto cru do top-20 do BM25, 79/113. Teto do oráculo: 91/113.`,
      { label: `acerto:${c.id}`, phase: 'Busca', schema: MEDICAO })
  },
)

const buscaViva = busca.filter(Boolean).filter(r => r.barra_passou)
log(`Fase 1: ${buscaViva.length} de ${CANDIDATOS.length} candidatos passaram o portão de cobertura e de acerto.`)

// ===================================================================== FASE 2
phase('Despacho')
log('Fase 2 — despacho por forma de pergunta. É a conclusão de onze braços.')

const despacho = (await parallel([
  () => agent(`${contexto}

TAREFA 2.1 — O ROTEADOR.

Não existe representação única, e isso está medido nas duas direções. O que
existe é escolher por pergunta. Já funciona em miniatura: o enumerar é ligado
por um regex de "how many" e rende +3 atribuíveis com o gatilho em código.

Construa o roteador: forma da pergunta → (representação, leitor, orçamento).
As rotas que já têm número:
  - contagem  → texto cru do top-20 + enumerar v2 ......... 70% contra 59%
  - temporal  → data da sessão no render + extrator datado . 71% contra 41%
  - as outras → o tronco em k=5/600 ....................... 86%, 89%, 17%
${buscaViva.length ? `  - e o que a Fase 1 aprovou: ${buscaViva.map(r => r.nome).join(', ')}` : ''}

Meça nas 422 inteiras. O gatilho tem de ser CÓDIGO e não uma instrução no
prompt: o efeito atribuível só existe quando dá para dizer quais perguntas
foram roteadas.`,
    { label: 'despacho:roteador', phase: 'Despacho', schema: MEDICAO }),

  () => agent(`${contexto}

TAREFA 2.2 — O ERRO DO PRÓPRIO ROTEADOR.

Uma pergunta mal roteada é um modo de falha NOVO e não aparece na média — só no
corte por categoria e por rota. Custo zero: é o mesmo cache, cortado.

Meça: quantas perguntas cada regra captura, quantas captura por engano, e qual
teria sido o acerto delas na rota que não pegaram. O entregável é a tabela de
confusão do roteador, não uma média.`,
    { label: 'despacho:erro', phase: 'Despacho', schema: MEDICAO }),
])).filter(Boolean)

const roteador = despacho.find(r => /roteador/i.test(r.nome || ''))
if (roteador && !roteador.barra_passou) {
  log('PORTÃO FECHADO: o roteador perdeu mais de 2 em alguma categoria. ' +
      'É a lição do enumerar v1 se repetindo — a Fase 3 roda mesmo assim, ' +
      'mas o roteador não entra no placar final.')
}

// ===================================================================== FASE 3
phase('Leitura')
log('Fase 3 — leitura. A menor folga medida: com evidência perfeita, o raciocínio vale 2 perguntas em 113.')

const leitura = (await parallel([
  () => agent(`${contexto}

TAREFA 3.1 — AUTO-CONSISTÊNCIA NA CONTAGEM.

Três sorteios do leitor e voto, só nas 113 perguntas de contagem. O piso de
ruído é 1 pergunta em 122: uma variante que renda 2 não é conclusão.

Atenção ao cache: sorteios do MESMO pedido devolvem a MESMA resposta do cache.
Varie o pedido de forma declarada — diretório de cache por sorteio é o que os
braços anteriores usaram — e diga no resultado como variou.`,
    { label: 'leitura:consistencia', phase: 'Leitura', schema: MEDICAO }),

  () => agent(`${contexto}

TAREFA 3.2 — SUB-LISTAGEM OU ERRO DE SOMA?

61% dos erros de contagem são PARA BAIXO. Duas causas possíveis e elas pedem
consertos opostos: ou o leitor lista certo e soma errado, ou ele lista de menos
e soma certo. Somar por código só conserta a primeira.

Custo ZERO: o rascunho da lista já está no cache do enumerar, antes da linha
ANSWER. Recupere as listas, conte os itens por código, compare com o número que
o leitor deu e com o gabarito. Devolva a partição: quantos erram na lista,
quantos na soma, quantos nos dois.

Este é um DIAGNÓSTICO, não um tratamento. Não proponha conserto no mesmo braço.`,
    { label: 'leitura:contagem', phase: 'Leitura', schema: MEDICAO }),
])).filter(Boolean)

// ==================================================================== SÍNTESE
phase('Síntese')

const tudo = { regua, busca: busca.filter(Boolean), despacho, leitura }

const sintese = await agent(`${contexto}

Você é o último agente. Todos os resultados desta exploração:

${JSON.stringify(tudo, null, 2)}

ENTREGUE, em português, e escreva em ${DIR}/RELATORIO_ARQUITETURAS.md:

1. O PLACAR NOVO por categoria, com o teto de oráculo ao lado de cada número.
   Sem teto ao lado, o número não vai para a tabela.
2. QUANTO A RÉGUA MOVEU. Se a Fase 0 mudou números publicados, diga quais e
   quanto — isso reescreve a comparabilidade do repositório inteiro e é a
   informação mais importante do relatório.
3. O QUE MORREU nesta rodada, com a barra que cada um não passou. Braço
   falsificado é resultado, e a lista dos onze anteriores deve ser estendida,
   não substituída.
4. O QUE SOBROU DE FOLGA: para cada categoria, a distância até o teto e o
   endereço dela — busca, representação, leitura ou medidor.
5. UMA RECOMENDAÇÃO ÚNICA de próximo passo, com custo e barra de falsificação já
   escritas, no formato dos previsao_*.json.

REGRAS: nenhuma conclusão a partir de diferença de 1 ou 2 perguntas. Nenhum
número sem dizer de qual braço veio. Se um agente não rodou, diga isso em vez de
estimar o que ele teria dado. E se o total das 422 não subiu, escreva isso na
primeira linha — este repositório publica braço falsificado com o mesmo destaque
que braço que pagou.`,
  { label: 'sintese', phase: 'Síntese' })

return {
  fases: { regua, busca: busca.filter(Boolean), despacho, leitura },
  relatorio: `${DIR}/RELATORIO_ARQUITETURAS.md`,
  sintese,
}
