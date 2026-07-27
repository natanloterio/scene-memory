export const meta = {
  name: 'melhoria-leitor',
  description: 'Loop diagnóstico→hipótese→implementação→re-eval no dev conversacional (422): marco 1 = superar o leitor; meta final = teto auditado − margem, com aceite por bootstrap pareado CI90',
  whenToUse: 'Lançar só com decisão explícita: itera código em feat/melhoria-leitor e roda evals Ollama longos (horas). Ver docs/workflow-melhoria-leitor.md antes.',
  phases: [
    { title: 'Preparação', detail: 'branch de trabalho, baseline pareada das rows já salvas, subset rápido' },
    { title: 'Diagnóstico', detail: 'classificar falhas em write-side / resolução / artefato-de-label' },
    { title: 'Hipóteses', detail: '2-3 correções generalizáveis, ranqueadas por falhas explicadas' },
    { title: 'Implementação', detail: 'uma hipótese por ciclo, com testes, um commit' },
    { title: 'Avaliação', detail: 'subset primeiro; 422 completo só em candidato; aceite por CI90>0' },
  ],
}

// ---------------------------------------------------------------- constantes
const REPO = '/media/loterio/workspace/workspace/research/scene-memory'
const BRANCH = 'feat/melhoria-leitor'
const RESULTS_DIR = `${REPO}/results/melhoria`
const CYCLE_LOG = `${RESULTS_DIR}/ciclos.jsonl`
// SEM teto de ciclos (decisão de 26/07): o loop para por meta atingida,
// PATIENCE ciclos secos, ou orçamento. O runtime ainda impõe o backstop de
// 1000 agentes por workflow. Sem orçamento de turno definido ('+Nk'), as
// únicas paradas reais são meta e paciência.
const PATIENCE = 5             // ciclos seguidos sem aceite => parar (3 -> 5 em
                               // 27/07: com o portão recalibrado o loop passa a
                               // gastar ciclos em candidatos que antes morriam
                               // cedo, e o run completo caiu de ~1h para ~40s)
const MARGEM_META = 0.05       // meta final = teto auditado − esta margem
                               // (MDE do prereg-heldout: ~4-5 pontos com n=422)
const MIN_BUDGET_TOKENS = 60_000  // não iniciar ciclo sem esta folga

// Bancada de replay offline (27/07): reconstrói as cenas do cache e repete o
// seletor real, para MEDIR candidatos antes de propor. Vive em data/ (fora do
// git, como os outros caches) e persiste entre ciclos — reconstruir as 422
// cenas leva minutos e não muda dentro de um lote.
const BANCADA_DIR = `${REPO}/data/bancada`
const CONCORDANCIA_MINIMA_BANCADA = 0.95  // replay vs rows oficiais; abaixo disso a bancada não modela o pipeline
const NET_MINIMO_BANCADA = 5              // ganhos−perdas medidos; abaixo disso o CI90 do estágio 1 cruza zero
const SUBSET_MIN_RECOVERED = 4    // falhas recuperadas no subset p/ justificar run completo
// PORTÃO RECALIBRADO EM 27/07 (depois do l3c2). A regra antiga — reprovar com
// mais de 1 controle estável quebrado — era um proxy de risco desenhado para
// uma amostra pequena e enriquecida. Duas coisas a invalidaram: o --workers 6
// fez o "subset" virar 418 das 422 rows (a própria estatística de aceite já
// está disponível no estágio 1), e ela reprovou o l3c2 com razão 9:4 e CI90
// pareado estritamente positivo — candidato que o estágio 2 depois aceitou
// (delta +0.0166, CI90 [+0.0024, +0.0308], previsão 8/8). O portão passa a ser
// a própria estatística. O CRITÉRIO DE ACEITE do estágio 2 fica intocado: o que
// muda é só quem chega lá.

// ------------------------------------------------------------ lote 3 (27/07)
const TAG_LOTE = 'l3'
const VARIANCIA_FILE = `${RESULTS_DIR}/variancia_seletor_l3.json`
const BASELINE_LOTE_FILE = `${RESULTS_DIR}/l3_baseline_conv_rows.json`
// Teto e meta FIXADOS pela auditoria adversarial do lote 1 (não re-auditar):
const TETO_AUDITADO_LOTE1 = 0.943127962085308
const META_FINAL_LOTE1 = 0.893127962085308

const LICOES_ANTERIORES = `
LIÇÕES DOS LOTES 1-2 (registro completo em results/melhoria/ciclos.jsonl):
- LOTE 1 (3 rejeições): hipóteses selection-side (menu/preview/pick) apenas
  deslocam o ponto de operação da abstenção do seletor. CLASSE PROIBIDA:
  nada que altere o prompt do seletor, o menu, ou o pós-processamento do pick.
- LOTE 2 (3 aceites write-side, 15.2%→23.7%): composição por falante v4+a1
  (20f8722), coalescência co-temporal (179ff87), coalescência por disjunção
  lexical (d038746). Write-side confirmado como o espaço produtivo.
- FAMÍLIA MORTA: precedência/supressão de marcadores nulos — 3 falhas de
  previsão consecutivas (c2, c3, l2c4). Não propor de novo.
- l2c5 (eco do complemento preposicional, commit d670247 nos objetos git):
  mecanismo REAL (3/5 previstas) mas +3 hits sozinho fica abaixo do mínimo
  detectável. Só vale agregado a um candidato maior.
- l2c6 (salvage regex de spans nomeados, commit 2ea1c32 nos objetos git):
  a alavanca mais potente já medida — 38 recuperadas estáveis — mas
  indiscriminada: 13 quebradas, porque o salvage competia com slots bons.
CANDIDATO DIRIGIDO DO CICLO 1 DESTE LOTE (obrigatório como hipótese #1):
salvage de spans nomeados GATEADO — aplicar o salvage APENAS quando a cena
não tem slot compatível com o tipo do span (o mesmo padrão de portão que
funcionou no gate_assistant), para manter as ~38 recuperações sem competir
com os slots que já acertam. Recupere o código de 2ea1c32 via git show em
vez de reescrever; redesenhe só o portão. Opcional: agregar o eco
preposicional (d670247) no mesmo candidato se o portão ficar coerente.
Ciclos seguintes: exploração write-side normal guiada pelo diagnóstico.
Mudanças pós-extração preservam o cache; mudar o prompt de extração continua
a exigir justificativa forte (re-extração de horas).`

// Emergiu do resultado do l3c1 e por isso só entra a partir do ciclo 2: no
// ciclo 1 ela ainda não existia, e injetá-la lá mudaria um prompt já rodado.
const LICAO_POS_L3C1 = `
LIÇÃO DO CICLO 1 DESTE LOTE (l3c1, commit 9adce84, REJEITADO no gate do
estágio 1 — 5 recuperadas / 4 quebradas estáveis, conferência 4/17):
- O candidato dirigido do ciclo 1 (salvage gateado) JÁ FOI EXECUTADO e
  rejeitado. A instrução "obrigatório como hipótese #1" acima valia só para o
  ciclo 1 — ignore-a: repropor salvage de spans, gateado ou não, é ciclo seco.
- O portão de endereçamento entregou o que prometia na inflação (quebras
  13->4, abstain 0.280->0.263, ~1.5 slot/exemplo contra ~25), mas as
  recuperações caíram junto (38->5) e 4 controles estáveis ainda quebraram —
  um deles, gpt4_59149c78, era ganho do l2c3: o salvage DESFAZ aceite anterior.
- 13 das 17 previsões falharam com a mesma assinatura: o valor passou a
  existir na cena sob um rótulo novo e o seletor não migrou para ele. A lente
  de resolução deste mesmo ciclo mediu o outro lado da mesma moeda — nos casos
  selection-side o slot alvo estava no menu em 100% das vezes e o seletor
  nunca o escolheu.
FRONTEIRA REVISADA (use para ranquear, não como veto): a divisão produtiva
não parece ser write-side vs selection-side, e sim CORRIGIR O VALOR DENTRO DE
UM SLOT QUE O SELETOR JÁ ESCOLHE (as três coalescências aceitas do lote 2)
contra ADICIONAR SLOT NOVO esperando que o seletor migre (l2c6 e l3c1, as
duas rejeições). Prefira mecanismos que mudem valor ou forma de slots
existentes — merge, coalescência, normalização, dedup — a mecanismos que
aumentem a contagem de slots endereçáveis. Se propuser um que cria slots,
declare explicitamente por que o seletor migraria para eles e conte com o
custo em controles.
Isto é leitura de 2 rejeições mais 1 medição de menu, não lei medida: se o
diagnóstico deste ciclo contradisser a fronteira, diga isso e siga a
evidência.`

const GUARDRAILS = `
GUARDRAILS ANTI-OVERFIT (violação = hipótese rejeitada, sem exceção):
- PROIBIDO: regra, regex, alias ou constante calibrada em pergunta específica do
  dev set; expansão do alias map com frases das perguntas; tabela de keywords
  (a ablação do walk já mostrou overfit); qualquer mudança em matcher ou gold.
- PROIBIDO tocar: branch feat/multihop (freeze do prereg-mh), dataset
  mab_fact_mh_32k (held-out não gasto), docs/prereg-*.md.
- Toda mudança deve ser justificável SEM olhar para as perguntas: um mecanismo
  geral (normalização, merge, seleção de slot, resolução) que por acaso
  recupera falhas — não uma resposta decorada.
- Preferir mudanças pós-extração (struct_norm, merge, seleção, resolução):
  são determinísticas e não invalidam o cache. Mudar prompt/versão de extração
  invalida o cache das 422×top-5 sessões (re-extração de HORAS) — só com
  justificativa forte, e declarar o custo antes.
- Imutabilidade e clean code do projeto: nada de mutação in-place, nomes
  completos, funções <50 linhas.`

// ---------------------------------------------------------------- schemas
const BASELINE_SCHEMA = {
  type: 'object',
  required: ['obj_acc_estrutural', 'acc_leitor', 'gap', 'n', 'falhas_estruturais', 'commit_base'],
  properties: {
    obj_acc_estrutural: { type: 'number' },
    acc_leitor: { type: 'number' },
    gap: { type: 'number' },
    n: { type: 'integer' },
    falhas_estruturais: { type: 'integer' },
    commit_base: { type: 'string' },
  },
}

const DIAG_SCHEMA = {
  type: 'object',
  required: ['modo', 'total_analisado', 'atribuidas', 'exemplares', 'evidencia'],
  properties: {
    modo: { type: 'string' },
    total_analisado: { type: 'integer' },
    atribuidas: { type: 'integer', description: 'falhas atribuídas a este modo' },
    exemplares: { type: 'array', items: { type: 'string' }, description: 'até 8 ids' },
    evidencia: { type: 'string', description: 'padrão concreto observado, com 2 exemplos citados' },
  },
}

const HYPOTHESES_SCHEMA = {
  type: 'object',
  required: ['hipoteses'],
  properties: {
    hipoteses: {
      type: 'array',
      maxItems: 3,
      items: {
        type: 'object',
        required: ['titulo', 'mecanismo', 'arquivos', 'falhas_previstas', 'invalida_cache_extracao', 'risco_overfit', 'medicao'],
        properties: {
          titulo: { type: 'string' },
          mecanismo: { type: 'string', description: 'a mudança geral, justificada sem citar perguntas' },
          arquivos: { type: 'array', items: { type: 'string' } },
          falhas_previstas: { type: 'array', items: { type: 'string' }, description: 'ids que a BANCADA mediu como ganho — não os que você acha que deveriam ganhar' },
          invalida_cache_extracao: { type: 'boolean' },
          risco_overfit: { type: 'string', enum: ['baixo', 'medio', 'alto'] },
          medicao: {
            type: 'object',
            description: 'resultado do replay offline contra o seletor real; sem isto a hipótese não é considerada',
            required: ['sementes', 'concordancia_bancada', 'ganhos', 'perdas', 'net_medido', 'variantes_descartadas', 'origem_das_perdas'],
            properties: {
              sementes: { type: 'array', items: { type: 'integer' }, description: 'sementes do replay (mínimo 2)' },
              concordancia_bancada: { type: 'number', description: 'fração de ids em que o replay reproduz as rows oficiais da baseline' },
              ganhos: { type: 'array', items: { type: 'string' }, description: 'ids que passaram a acertar em TODAS as sementes' },
              perdas: { type: 'array', items: { type: 'string' }, description: 'ids que deixaram de acertar em ALGUMA semente (pior caso)' },
              net_medido: { type: 'integer', description: 'ganhos − perdas no pior caso entre as sementes' },
              variantes_descartadas: { type: 'string', description: 'as outras variantes do mesmo mecanismo que você mediu e por que perderam' },
              origem_das_perdas: { type: 'string', description: 'por id: regressão real vs perda de crédito indevido da cláusula pred⊆gold do obj_match' },
            },
          },
        },
      },
    },
  },
}

const IMPL_SCHEMA = {
  type: 'object',
  required: ['implementada', 'commit', 'testes_ok', 'notas'],
  properties: {
    implementada: { type: 'boolean' },
    commit: { type: 'string' },
    testes_ok: { type: 'boolean' },
    notas: { type: 'string' },
  },
}

const REANCORA_SCHEMA = {
  type: 'object',
  required: ['obj_acc_abs', 'n', 'divergencias_vs_l2c3', 'drift_sistematico'],
  properties: {
    obj_acc_abs: { type: 'number' },
    n: { type: 'integer' },
    divergencias_vs_l2c3: { type: 'integer', description: 'ids cujo resultado difere das rows do l2c3' },
    drift_sistematico: { type: 'boolean', description: 'true se as divergências têm direção dominante (não parecem ruído)' },
  },
}

const VARIANCIA_SCHEMA = {
  type: 'object',
  required: ['ids_instaveis', 'flip_rate', 'n_subset'],
  properties: {
    ids_instaveis: { type: 'array', items: { type: 'string' }, description: 'ids do subset cujo resultado flipou com código idêntico' },
    flip_rate: { type: 'number' },
    n_subset: { type: 'integer' },
  },
}

const AUDIT_SCHEMA = {
  type: 'object',
  required: ['ids_confirmados', 'ids_rejeitados', 'justificativa'],
  properties: {
    ids_confirmados: { type: 'array', items: { type: 'string' }, description: 'falhas confirmadas como IRRECUPERÁVEIS após tentativa ativa de refutação' },
    ids_rejeitados: { type: 'array', items: { type: 'string' }, description: 'falhas que o auditor mostrou serem recuperáveis (voltam ao alvo)' },
    justificativa: { type: 'string' },
  },
}

const EVAL_SCHEMA = {
  type: 'object',
  required: ['rodou_completo', 'subset_recuperadas', 'subset_quebradas', 'aceite', 'goal_atingido', 'resumo'],
  properties: {
    rodou_completo: { type: 'boolean' },
    subset_recuperadas: { type: 'integer' },
    subset_quebradas: { type: 'integer' },
    obj_acc_novo: { type: ['number', 'null'] },
    delta_vs_anterior: { type: ['number', 'null'] },
    ci90_low: { type: ['number', 'null'] },
    aceite: { type: 'boolean' },
    goal_atingido: { type: 'boolean' },
    resumo: { type: 'string' },
  },
}

// ---------------------------------------------------------------- preparação
phase('Preparação')
log('Criando branch de trabalho e computando baseline pareada das rows salvas')

const baseline = await agent(`
Repo: ${REPO}. Prepare o lote ${TAG_LOTE} do loop de melhoria:
1. git checkout ${BRANCH} (já existe dos lotes anteriores; working tree deve
   estar limpo — confirme e reporte o hash do HEAD atual em commit_base).
2. Se ${RESULTS_DIR}/cycle0_baseline.json e subset_ids.json JÁ EXISTEM
   (lote 1), REUTILIZE-OS — apenas leia e retorne os números. Só recompute do
   zero (a partir de results/master_conv_rows.json e
   results/master_sceneread_rows.json, pareado por id) se estiverem ausentes.
NÃO mude nenhum mecanismo. Retorne os números.`,
  { label: 'baseline', phase: 'Preparação', schema: BASELINE_SCHEMA })

if (!baseline) {
  return { erro: 'preparação falhou; nada foi iterado' }
}
log(`Baseline: estrutural ${baseline.obj_acc_estrutural.toFixed(3)} vs leitor ${baseline.acc_leitor.toFixed(3)} (gap ${baseline.gap.toFixed(3)}, ${baseline.falhas_estruturais} falhas)`)

log('Re-ancorando a baseline do lote no HEAD atual (run completo das 422)')
const reancora = await agent(`
Repo: ${REPO}, branch ${BRANCH} — código INALTERADO no HEAD atual (verifique
working tree limpo; NÃO mude nada). As rows do último aceite (l2c3) foram
produzidas ANTES do merge assistant-facts (e565634) e do commit da API
(4277ebe) entrarem na branch, então a baseline pareada deste lote é uma
re-medição do HEAD nas 422 completas.
1. Se ${BASELINE_LOTE_FILE} JÁ EXISTE com 422 rows, REUTILIZE-O: a
   re-ancoragem já rodou (27/07, run paralelo). NÃO re-rode o eval — é uma
   hora de máquina e a comparação pareada deste lote é contra essas rows.
2. Só se estiver ausente ou incompleto: rode o eval estrutural
   scene-query-conv nas 422 COMPLETAS (lme_heldout_s, protocolo congelado:
   bm25 k=5, --resolver-model ollama:gemma4:12b --select-model
   ollama:gemma4:12b --version v4 --extract-passes 2 --prev-aware
   --strict-select) pelo caminho paralelo oficial: acrescente --workers 6
   --rows-out ${BASELINE_LOTE_FILE} (o comando grava as rows por id direto —
   NÃO escreva driver próprio; use run_in_background).
Em qualquer dos casos, compare por id com
results/melhoria/l2c3_conv_rows.json: conte divergências de crédito
(obj_hit ou abstenção creditada) e diga se têm direção dominante (drift
sistemático — os merges e o enabler paralelo deveriam ser neutros ao
estrutural; se não forem, isso é um ACHADO a reportar, não a esconder).
Esperado: obj_acc_abs ≈ 0.239, ~5 divergências sem direção dominante.`,
  { label: 'reancora-baseline', phase: 'Preparação', schema: REANCORA_SCHEMA, effort: 'high' })

if (!reancora) {
  return { erro: 're-ancoragem falhou; lote não iniciado' }
}
log(`Baseline do lote re-ancorada: obj_acc_abs ${reancora.obj_acc_abs.toFixed(4)} (${reancora.divergencias_vs_l2c3} divergências vs l2c3${reancora.drift_sistematico ? ' — DRIFT SISTEMÁTICO, investigar' : ', sem drift'})`)

log('Medindo a banda de variância do seletor no estado atual')
const variancia = await agent(`
Repo: ${REPO}, branch ${BRANCH} — código INALTERADO no HEAD atual (working
tree limpo; NÃO mude nada). A variância do seletor do lote 2 foi medida num
estado de código 3 mecanismos atrás, então este lote tem a sua própria.
1. Se ${VARIANCIA_FILE} JÁ EXISTE, REUTILIZE-O: a medição já rodou (27/07,
   sobre ${BASELINE_LOTE_FILE}). Leia e retorne os números — NÃO re-rode.
2. Só se estiver ausente: re-rode o eval estrutural scene-query-conv no
   subset — escreva a união falhas+controles de ${RESULTS_DIR}/subset_ids.json
   como lista JSON plana em ${RESULTS_DIR}/subset_ids_flat.json e rode com
   --ids-file ${RESULTS_DIR}/subset_ids_flat.json --workers 6 --rows-out
   ${RESULTS_DIR}/${TAG_LOTE}_variancia_rows.json (mesmos flags de protocolo
   da re-ancoragem; use run_in_background). Compare pareado, por id, com o
   RECORTE desses ids nas rows de ${BASELINE_LOTE_FILE}: liste TODOS os ids
   cujo acerto/erro/abstenção flipou sem nenhuma mudança de código e salve
   em ${VARIANCIA_FILE}: {"ids_instaveis": [...], "flip_rate": x,
   "n_subset": n}.`,
  { label: 'variancia-seletor', phase: 'Preparação', schema: VARIANCIA_SCHEMA })

const idsInstaveis = variancia ? variancia.ids_instaveis : []
if (variancia) {
  log(`Variância do seletor: ${idsInstaveis.length} ids instáveis (flip rate ${variancia.flip_rate.toFixed(3)}). O gate do subset passa a contar só ids estáveis.`)
} else {
  log('AVISO: medição de variância falhou; gate segue sem lista de instáveis.')
}

// ---------------------------------------------------------------- loop
const DIAG_LENSES = [
  { modo: 'write-side', foco: 'o fato não está na cena ou está partido em slots errados (extração/normalização/merge). Use scene_memory/scene/ e o cache em data/session_facts para verificar cenas reais das falhas.' },
  { modo: 'resolucao', foco: 'o fato ESTÁ na cena mas a seleção de slot ou a resolução escolheu errado (seleção LLM, heurística, prev-aware, abstenção indevida). Reproduza a resolução em falhas concretas.' },
  { modo: 'artefato', foco: 'gold ambíguo/errado ou artefato do matcher obj_match — falhas IRRECUPERÁVEIS que definem o teto real. ATENÇÃO: este teto vai fixar a meta do loop e cada id que você declarar aqui será auditado adversarialmente; só classifique com evidência citável (o gold, a resposta correta possível, e por que NENHUM mecanismo geral resolveria).' },
]

const historico = []
let goalAtingido = false
let ciclosSemAceite = 0
// Meta em dois níveis: marco 1 = superar o leitor; meta final = teto auditado
// − MARGEM_META. No lote 2 o teto vem FIXADO da auditoria adversarial do
// lote 1 (não se re-audita: re-medir o teto a cada lote convidaria a
// afrouxá-lo). O bloco de auditoria abaixo só roda se o teto for null.
let tetoAuditado = TETO_AUDITADO_LOTE1
let metaFinal = Math.max(baseline.acc_leitor, META_FINAL_LOTE1)

for (let ciclo = 1; ; ciclo += 1) {
  if (budget.total && budget.remaining() < MIN_BUDGET_TOKENS) {
    log(`Orçamento insuficiente para o ciclo ${ciclo}; parando.`)
    break
  }
  const tagCiclo = `${TAG_LOTE}c${ciclo}`
  log(`— Ciclo ${ciclo} —`)

  const diagnosticos = (await parallel(DIAG_LENSES.map(lens => () =>
    agent(`
Repo: ${REPO}, branch ${BRANCH}. Ciclo ${ciclo} do loop de melhoria.
Leia ${RESULTS_DIR}/cycle0_baseline.json e, se existir, o resultado mais
recente em ${RESULTS_DIR}/ (rows do último ciclo aceito). Analise as falhas
ESTRUTURAIS atuais pela lente: ${lens.modo} — ${lens.foco}
Ferramentas já existentes que pode reutilizar: eval/classifica_falhas_leitor.py
(padrão de auditoria), scene_memory/eval/sq_shared.py (_retrieve_scene).
Classifique quantas falhas pertencem a este modo, com evidência concreta
(cite ids e o que viu na cena/slot). Não proponha correções ainda.`,
      { label: `diag:${lens.modo}:${tagCiclo}`, phase: 'Diagnóstico', schema: DIAG_SCHEMA })
  ))).filter(Boolean)

  if (ciclo === 1 && tetoAuditado === null) {
    const diagArtefato = diagnosticos.find(diag => diag.modo === 'artefato')
    const auditoria = diagArtefato && diagArtefato.atribuidas > 0
      ? await agent(`
Repo: ${REPO}, branch ${BRANCH}. Você é o AUDITOR ADVERSARIAL do teto.
O diagnóstico classificou estas falhas como irrecuperáveis (gold/matcher):
${JSON.stringify(diagArtefato, null, 2)}
A lista completa de ids atribuídos ao modo artefato está no relatório do
diagnóstico; se só houver exemplares, audite os exemplares e extrapole NADA —
confirme apenas o que verificar id a id.
Seu papel: tentar REFUTAR cada classificação. Para cada id, procure ativamente
um mecanismo GERAL (normalização, merge, resolução — nunca regra por-pergunta)
que produziria uma resposta que o matcher congelado aceitaria. Se encontrar,
o id é RECUPERÁVEL (rejeite a classificação). Em dúvida, rejeite: teto
superestimado é pior que meta apertada. Confirme só com evidência citável
(gold, cena real, por que nenhum mecanismo geral chega lá).
Salve o veredito em ${RESULTS_DIR}/teto_auditado.json.`,
        { label: 'auditoria:teto', phase: 'Diagnóstico', schema: AUDIT_SCHEMA, effort: 'high' })
      : null
    const irrecuperaveis = auditoria ? auditoria.ids_confirmados.length : 0
    tetoAuditado = (baseline.n - irrecuperaveis) / baseline.n
    metaFinal = Math.max(baseline.acc_leitor, tetoAuditado - MARGEM_META)
    log(`Teto auditado: ${tetoAuditado.toFixed(3)} (${irrecuperaveis} irrecuperáveis confirmadas de ${diagArtefato ? diagArtefato.atribuidas : 0} alegadas). Meta final: ${metaFinal.toFixed(3)}; marco 1 (leitor): ${baseline.acc_leitor.toFixed(3)}.`)
  }

  const hipoteses = await agent(`
Repo: ${REPO}, branch ${BRANCH}. Diagnósticos do ciclo ${ciclo}:
${JSON.stringify(diagnosticos, null, 2)}
Histórico de ciclos anteriores (hipóteses já tentadas — NÃO repita rejeitadas):
${JSON.stringify(historico, null, 2)}
${ciclo === 1 ? LICOES_ANTERIORES : `${LICOES_ANTERIORES}\n${LICAO_POS_L3C1}`}
${GUARDRAILS}
BANCADA DE REPLAY — OBRIGATÓRIA. Nenhuma hipótese sai desta fase sem medição.
O que separou o único aceite do lote 3 (previsão 8/8) das quatro rejeições
(4/17, 0/18, 0/13) não foi ler melhor o diagnóstico: foi MEDIR antes de propor.
Antes de escrever qualquer hipótese:
1. Reconstrua as 422 cenas a partir do CACHE (bm25 k=5, v4, 2 passadas, a1) —
   100% cache, zero chamada de extração. Persista a bancada em ${BANCADA_DIR}
   e REUTILIZE se já existir: ela não muda dentro de um lote e reconstruir
   custa minutos por ciclo.
2. Replay do seletor REAL (ollama:gemma4:12b, strict-select) sobre as 422, em
   pelo menos DUAS sementes; persista as escolhas por semente.
3. VALIDE a bancada antes de confiar nela: reproduza a baseline e reporte a
   concordância id a id com ${BASELINE_LOTE_FILE}. Abaixo de
   ${CONCORDANCIA_MINIMA_BANCADA} a bancada não modela o pipeline — diga isso
   e NÃO apresente as medições como evidência.
4. Rode cada candidato ponta a ponta na bancada: ganhos e perdas com os ids
   nomeados, por semente. Só proponha o que for estável nas DUAS sementes.

PROIBIDO COMO EVIDÊNCIA: "o gold passou a existir em algum valor da cena".
Isso é a lente de PORTADOR — necessária e muito longe de suficiente, porque não
modela se o seletor vai endereçar aquele slot. O histórico é inequívoco: o l3c1
previu 17 portadores e recuperou 4; e um candidato medido no l3c2 dava +12 por
portador e −4 (NEGATIVO) contra o seletor real. Portador não é previsão.

MEÇA A FAMÍLIA, NÃO O PALPITE: teste pelo menos 3 variantes do mesmo mecanismo
(com portão / sem portão, limiar apertado / frouxo, escopo estreito / largo) e
proponha a melhor MEDIDA, relatando as descartadas e por quê.

MÍNIMO DETECTÁVEL: net medido abaixo de ${NET_MINIMO_BANCADA} é ciclo gasto —
o CI90 pareado cruza zero (referência: net de 7 em 422 deu CI90 low +0.0024, no
limite). Se o mecanismo for real mas pequeno, AGREGUE mecanismos correlatos no
mesmo candidato em vez de gastar um ciclo com ele sozinho — foi exatamente o
que faltou ao l2c5, real e pequeno demais isolado.

CUSTO EM CONTROLES: enumere as perdas medidas e classifique a origem de cada
uma — regressão real, ou perda de crédito indevido da cláusula pred⊆gold do
obj_match (ex.: '$75' creditado contra gold '$0.75'). As duas contam no delta;
só a primeira é motivo para redesenhar o mecanismo.

Proponha até 3 hipóteses de correção GENERALIZÁVEIS. 'falhas_previstas' são os
ids que a bancada MEDIU como ganho, não os que você acha que deveriam ganhar.
Falhas do modo 'artefato' são teto, não alvo: ignore-as.
Se a bancada não sustentar nenhum candidato acima do mínimo, devolva lista
vazia — ciclo seco honesto vale mais que hipótese não medida.`,
    { label: `hipoteses:${tagCiclo}`, phase: 'Hipóteses', schema: HYPOTHESES_SCHEMA, effort: 'high' })

  // A escolha sai da MEDIÇÃO, não da ordem em que o agente escreveu as
  // hipóteses: descarta bancada que não reproduz o pipeline e candidato abaixo
  // do mínimo detectável, e ranqueia o resto por net medido.
  const propostas = hipoteses ? hipoteses.hipoteses : []
  const medicaoUtil = proposta => {
    const medicao = proposta.medicao
    if (!medicao) return null
    if (medicao.concordancia_bancada < CONCORDANCIA_MINIMA_BANCADA) return null
    if (medicao.net_medido < NET_MINIMO_BANCADA) return null
    return medicao
  }
  for (const proposta of propostas.filter(candidata => !medicaoUtil(candidata))) {
    const medicao = proposta.medicao
    log(`Ciclo ${ciclo}: descartada "${proposta.titulo}" — ${medicao
      ? `concordância da bancada ${medicao.concordancia_bancada}, net medido ${medicao.net_medido}`
      : 'sem medição de bancada'}.`)
  }
  const viaveis = propostas
    .filter(proposta => medicaoUtil(proposta))
    .sort((primeira, segunda) => segunda.medicao.net_medido - primeira.medicao.net_medido)

  if (viaveis.length === 0) {
    log(`Ciclo ${ciclo}: nenhuma hipótese medida acima do mínimo; contando como ciclo seco.`)
    ciclosSemAceite += 1
    if (ciclosSemAceite >= PATIENCE) break
    continue
  }
  const escolhida = viaveis[0]
  log(`Hipótese do ciclo ${ciclo}: ${escolhida.titulo} (net medido ${escolhida.medicao.net_medido} em ${escolhida.medicao.sementes.length} sementes, ${escolhida.falhas_previstas.length} ids previstos, cache ${escolhida.invalida_cache_extracao ? 'INVALIDADO — caro' : 'preservado'})`)

  const implementacao = await agent(`
Repo: ${REPO}, branch ${BRANCH}. Implemente APENAS esta hipótese:
${JSON.stringify(escolhida, null, 2)}
ANTES de qualquer código: salve o JSON completo da hipótese acima (incluindo
falhas_previstas e medicao) em ${RESULTS_DIR}/${tagCiclo}_hipotese.json — o
avaliador vai conferir a previsão contra esse arquivo (correção do lote 1, onde
a previsão se perdeu e a conferência ficou impossível).
IMPLEMENTE A VARIANTE MEDIDA, não uma versão melhorada dela. O campo 'medicao'
traz o resultado do replay de uma variante específica (portão, limiar, escopo);
uma "limpeza" que mude qualquer um desses parâmetros invalida a previsão e
transforma o ciclo em palpite. Se ao concretizar você achar que outra variante
é melhor, reporte isso em notas — não a substitua por conta própria. Os scripts
da bancada ficam em ${BANCADA_DIR}: reuse-os para conferir que o código commitado
reproduz o net medido antes de fechar o commit.
${GUARDRAILS}
TDD: teste primeiro (RED), implementação mínima (GREEN), rode
${REPO}/.venv/bin/python3 -m pytest tests/ -x -q. Use ESSE interpretador: o
python3 do PATH é o venv do diretório-pai e não tem pytest instalado, então
'python3 -m pytest' falha com ModuleNotFoundError e você concluiria que os
testes quebraram sem ter rodado nenhum. Um único commit convencional
(feat:/fix:) descrevendo o mecanismo. Se os testes não passarem ou a hipótese
violar um guardrail ao concretizar, NÃO commite: git checkout . e reporte
implementada=false com o motivo em notas.`,
    { label: `impl:${tagCiclo}`, phase: 'Implementação', schema: IMPL_SCHEMA })

  if (!implementacao || !implementacao.implementada || !implementacao.testes_ok) {
    log(`Ciclo ${ciclo}: implementação falhou (${implementacao ? implementacao.notas : 'agente morreu'}); ciclo seco.`)
    historico.push({ ciclo, hipotese: escolhida.titulo, resultado: 'implementacao_falhou' })
    ciclosSemAceite += 1
    if (ciclosSemAceite >= PATIENCE) break
    continue
  }

  const avaliacao = await agent(`
Repo: ${REPO}, branch ${BRANCH}, commit candidato ${implementacao.commit}.
Avalie esta hipótese em DOIS estágios (JSON completo, com a previsão; o mesmo
está persistido em ${RESULTS_DIR}/${tagCiclo}_hipotese.json):
${JSON.stringify(escolhida, null, 2)}

ESTÁGIO 1 — subset: rode o eval estrutural scene-query-conv com
--ids-file ${RESULTS_DIR}/subset_ids_flat.json --workers 6 --rows-out
(dataset lme_heldout_s, flags do protocolo congelado: --resolver-model
ollama:gemma4:12b --select-model ollama:gemma4:12b --version v4
--extract-passes 2 --prev-aware --strict-select; o comando grava rows por
id direto, NÃO escreva driver próprio; use run_in_background). Compare pareado
com o último estado ACEITO deste lote — no ciclo 1 é ${BASELINE_LOTE_FILE}
(a re-ancoragem), depois as rows do último ciclo aceito.
LEITURA MECANÍSTICA (correção do lote 1): leia ${VARIANCIA_FILE} e conte
recuperadas e quebradas também APENAS sobre ids ESTÁVEIS (fora de
ids_instaveis); flips em ids instáveis são ruído do seletor. Reporte SEMPRE os
três: brutos, filtrados por estabilidade, e delta + CI90 do subset.
PORTÃO (recalibrado em 27/07, depois do l3c2 — leia o comentário de
SUBSET_MIN_RECOVERED no script): rode o bootstrap pareado 10k CI90 já aqui,
sobre TODAS as rows do subset (a mesma conta do estágio 2, não só as estáveis:
a instabilidade é ruído simétrico e o bootstrap já a absorve). PARE com
rodou_completo=false e aceite=false se recuperadas(estáveis) <
${SUBSET_MIN_RECOVERED} OU se o CI90 do subset cruzar zero.
A contagem absoluta de controles quebrados NÃO é mais critério de reprovação —
é diagnóstico. Se quebras aparecerem, investigue a origem antes de julgar:
parte delas é perda de crédito indevido da cláusula pred⊆gold do obj_match
(ex.: '$75' creditado contra gold '$0.75'), não regressão real. Registre o que
achar; o matcher continua congelado e a quebra continua contando no delta.

ESTÁGIO 2 — completo: rode as 422 com --workers 6 --rows-out
${RESULTS_DIR}/${tagCiclo}_conv_rows.json. Bootstrap pareado 10k CI90
(reutilize paired_bootstrap de eval/analise_prereg_heldout.py) do
Δ(obj_acc novo − obj_acc do último aceito DESTE lote; ciclo 1 compara com
${BASELINE_LOTE_FILE}). aceite=true SÓ se ci90_low > 0.
Confira a previsão da hipótese: quantos dos ids previstos de fato viraram
acerto (registre no resumo).
CALIBRAÇÃO DA BANCADA (registre sempre, aceite ou rejeite): compare o net
MEDIDO no replay offline (campo 'medicao' da hipótese) com o net REAL deste
run, e liste os ids em que os dois discordaram. É esse número que diz se a
bancada está modelando o pipeline ou nos enganando — sem ele o ciclo seguinte
volta a propor no escuro.
goal_atingido=true se obj_acc_novo >= ${metaFinal.toFixed(4)} (meta = teto
auditado − margem). Se obj_acc_novo cruzar ${baseline.acc_leitor.toFixed(4)}
(acc do leitor), registre o marco no resumo — é o primeiro marco, não o goal.

DECISÃO: se aceite=false, git reset --hard para o commit anterior a
${implementacao.commit} (o código rejeitado sai da branch; as rows ficam).
Sempre acrescente uma linha JSON em ${CYCLE_LOG} com: ciclo, hipótese,
previsão, recuperadas/quebradas do subset, delta, ci90, aceite — inclusive
nas rejeições.`,
    { label: `eval:${tagCiclo}`, phase: 'Avaliação', schema: EVAL_SCHEMA, effort: 'high' })

  const registro = {
    ciclo,
    hipotese: escolhida.titulo,
    resultado: avaliacao ? (avaliacao.aceite ? 'aceita' : 'rejeitada') : 'eval_falhou',
    detalhe: avaliacao ? avaliacao.resumo : null,
  }
  historico.push(registro)
  log(`Ciclo ${ciclo}: ${registro.resultado}${avaliacao && avaliacao.delta_vs_anterior != null ? ` (Δ ${avaliacao.delta_vs_anterior.toFixed(3)}, CI90low ${avaliacao.ci90_low.toFixed(3)})` : ''}`)

  if (avaliacao && avaliacao.aceite) {
    ciclosSemAceite = 0
  } else {
    ciclosSemAceite += 1
  }
  if (avaliacao && avaliacao.goal_atingido) {
    goalAtingido = true
    break
  }
  if (ciclosSemAceite >= PATIENCE) {
    log(`${PATIENCE} ciclos sem aceite; parando por paciência esgotada.`)
    break
  }
}

return {
  goal_atingido: goalAtingido,
  meta_final: metaFinal,
  teto_auditado: tetoAuditado,
  variancia_seletor: variancia,
  baseline,
  historico,
  proximo_passo: goalAtingido
    ? 'Declarar confirmação (LME-M ou novo benchmark) ANTES de qualquer claim — ver docs/workflow-melhoria-leitor.md §Confirmação'
    : 'Rever historico e ciclos.jsonl; decidir se vale novo lote de ciclos ou mudança de método',
}
