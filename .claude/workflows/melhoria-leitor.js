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
const PATIENCE = 3             // ciclos seguidos sem aceite => parar
const MARGEM_META = 0.05       // meta final = teto auditado − esta margem
                               // (MDE do prereg-heldout: ~4-5 pontos com n=422)
const MIN_BUDGET_TOKENS = 60_000  // não iniciar ciclo sem esta folga
const SUBSET_MIN_RECOVERED = 4    // falhas recuperadas no subset p/ justificar run completo
const SUBSET_MAX_BROKEN = 1       // controles ESTÁVEIS quebrados tolerados no subset

// ------------------------------------------------------------ lote 2 (27/07)
const TAG_LOTE = 'l2'
const VARIANCIA_FILE = `${RESULTS_DIR}/variancia_seletor.json`
// Teto e meta FIXADOS pela auditoria adversarial do lote 1 (não re-auditar):
const TETO_AUDITADO_LOTE1 = 0.943127962085308
const META_FINAL_LOTE1 = 0.893127962085308

const LOTE1_LICOES = `
LIÇÕES DO LOTE 1 (3 ciclos, 3 rejeições — NÃO repetir a classe inteira):
- Rejeitadas: preview do objeto no menu do seletor; supressão de objetos
  nulos na ingestão; precedência do pick pós-seleção.
- Assinatura comum: toda mudança em volta do seletor LLM deslocou o ponto de
  operação da abstenção (0.315→0.483 / →0.211 / →0.323) em vez de melhorar a
  seleção; "ganhos" vieram de perguntas _abs creditadas por abstenção extra.
- Conferência mecanística: 0/18 e 0/13 dos ids previstos pelas hipóteses
  viraram acerto — as histórias causais selection-side estavam erradas.
POR ISSO, NESTE LOTE: hipóteses selection-side estão PROIBIDAS — nada que
altere o prompt do seletor, o menu apresentado a ele, ou o pós-processamento
do pick. Foco obrigatório em WRITE-SIDE: o conteúdo da cena que chega ao
seletor (normalização determinística dos fatos cacheados à la struct_norm,
slot_key/canon, merge de irmãos, deduplicação) — mudanças que fazem o slot
certo EXISTIR bem-formado, não que ensinam o seletor a escolhê-lo. Mudanças
pós-extração preservam o cache; mudar o prompt de extração continua a exigir
justificativa forte (re-extração de horas).`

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
        required: ['titulo', 'mecanismo', 'arquivos', 'falhas_previstas', 'invalida_cache_extracao', 'risco_overfit'],
        properties: {
          titulo: { type: 'string' },
          mecanismo: { type: 'string', description: 'a mudança geral, justificada sem citar perguntas' },
          arquivos: { type: 'array', items: { type: 'string' } },
          falhas_previstas: { type: 'array', items: { type: 'string' }, description: 'ids que deveriam passar a acertar (previsão registrada ANTES do run)' },
          invalida_cache_extracao: { type: 'boolean' },
          risco_overfit: { type: 'string', enum: ['baixo', 'medio', 'alto'] },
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
1. git checkout ${BRANCH} (já existe do lote 1; working tree deve estar limpo
   no commit base do lote 1 — confirme e reporte o hash).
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

log('Medindo a banda de variância do seletor (subset com código idêntico)')
const variancia = await agent(`
Repo: ${REPO}, branch ${BRANCH}, commit base ${baseline.commit_base} — código
INALTERADO (verifique working tree limpo; NÃO mude nada).
Correção do lote 1: dois controles quebraram em ciclos diferentes com
mudanças não relacionadas — suspeita de variância do próprio seletor LLM.
Meça-a: re-rode o eval estrutural scene-query-conv nos ids de
${RESULTS_DIR}/subset_ids.json com o protocolo congelado EXATO
(lme_heldout_s, bm25 k=5, --resolver-model ollama:gemma4:12b --select-model
ollama:gemma4:12b --version v4 --extract-passes 2 --prev-aware
--strict-select; use run_in_background para o comando longo). Compare
pareado, por id, com as rows da baseline: liste TODOS os ids cujo
acerto/erro/abstenção flipou sem nenhuma mudança de código.
Salve em ${VARIANCIA_FILE}: {"ids_instaveis": [...], "flip_rate": x,
"n_subset": n} e salve as rows em ${RESULTS_DIR}/${TAG_LOTE}_variancia_rows.json.`,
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
${LOTE1_LICOES}
${GUARDRAILS}
Proponha até 3 hipóteses de correção GENERALIZÁVEIS, ranqueadas por
(falhas explicadas ÷ risco). Para cada uma registre a previsão de quais ids
passariam a acertar — essa previsão será conferida após o run.
Falhas do modo 'artefato' são teto, não alvo: ignore-as.`,
    { label: `hipoteses:${tagCiclo}`, phase: 'Hipóteses', schema: HYPOTHESES_SCHEMA, effort: 'high' })

  if (!hipoteses || hipoteses.hipoteses.length === 0) {
    log(`Ciclo ${ciclo}: nenhuma hipótese viável; contando como ciclo seco.`)
    ciclosSemAceite += 1
    if (ciclosSemAceite >= PATIENCE) break
    continue
  }
  const escolhida = hipoteses.hipoteses[0]
  log(`Hipótese do ciclo ${ciclo}: ${escolhida.titulo} (${escolhida.falhas_previstas.length} falhas previstas, cache ${escolhida.invalida_cache_extracao ? 'INVALIDADO — caro' : 'preservado'})`)

  const implementacao = await agent(`
Repo: ${REPO}, branch ${BRANCH}. Implemente APENAS esta hipótese:
${JSON.stringify(escolhida, null, 2)}
ANTES de qualquer código: salve o JSON completo da hipótese acima (incluindo
falhas_previstas) em ${RESULTS_DIR}/${tagCiclo}_hipotese.json — o avaliador
vai conferir a previsão contra esse arquivo (correção do lote 1, onde a
previsão se perdeu e a conferência ficou impossível).
${GUARDRAILS}
TDD: teste primeiro (RED), implementação mínima (GREEN), rode
python3 -m pytest tests/ -x -q. Um único commit convencional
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

ESTÁGIO 1 — subset (${RESULTS_DIR}/subset_ids.json): rode o eval estrutural
scene-query-conv SÓ nesses ids (dataset lme_heldout_s, mesmos flags do
protocolo congelado: --resolver-model ollama:gemma4:12b --select-model
ollama:gemma4:12b --version v4 --extract-passes 2 --prev-aware
--strict-select; use run_in_background para comandos longos). Compare pareado
com a baseline. GATE CALIBRADO POR VARIÂNCIA (correção do lote 1): leia
${VARIANCIA_FILE} e conte recuperadas e quebradas APENAS sobre ids ESTÁVEIS
(fora de ids_instaveis); flips em ids instáveis são ruído do seletor e não
contam nem a favor nem contra. Reporte os dois números brutos e os filtrados.
Se recuperadas(estáveis) < ${SUBSET_MIN_RECOVERED} ou quebradas(estáveis) >
${SUBSET_MAX_BROKEN}: PARE, rodou_completo=false, aceite=false.

ESTÁGIO 2 — completo: rode as 422, salve rows em
${RESULTS_DIR}/${tagCiclo}_conv_rows.json. Bootstrap pareado 10k CI90
(reutilize paired_bootstrap de eval/analise_prereg_heldout.py) do
Δ(obj_acc novo − obj_acc do último aceito). aceite=true SÓ se ci90_low > 0.
Confira a previsão da hipótese: quantos dos ids previstos de fato viraram
acerto (registre no resumo).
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
