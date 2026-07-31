export const meta = {
  name: 'eficiencia-extrator',
  description: 'Loop de otimização do extrator na FRONTEIRA acurácia×tokens: cada ciclo propõe variantes de prompt, mede sobrevivência do gold e palavras/cena, e só aceita quem melhora sem comprar acurácia com tokens',
  whenToUse: 'Lançar só com decisão explícita. Roda evals Ollama locais (~11 min por variante nas 9 alvo, ~1h nas 65). Ver results/extractor_experiment/REPORT.md antes.',
  phases: [
    { title: 'Guardas', detail: 'verificar truncagem, cache isolado e baseline antes de medir qualquer coisa' },
    { title: 'Hipóteses', detail: '3 variantes de prompt por lentes distintas, com ids previstos registrados' },
    { title: 'Medição', detail: 'cada variante nas 9 alvo + controle de modelo; sem leitor, write-side puro' },
    { title: 'Veredito', detail: 'aceite só por Pareto: mais gold sem mais palavras' },
  ],
}

// ---------------------------------------------------------------- constantes
const REPO = '/media/loterio/workspace/workspace/research/scene-memory'
const PY = '/home/loterio/anaconda3/bin/python3'
const DIR = `${REPO}/results/extractor_experiment`
const CYCLE_LOG = `${DIR}/ciclos.jsonl`

// O modelo do pipeline congelado. É NELE que a melhoria tem valor prático:
// portar um prompt não exige treinar nada. O modelo maior serve de teto.
const MODELO_ALVO = 'ollama:gemma4:12b'
const MODELO_TETO = 'ollama:qwen3.5:27b'

// Fronteira medida em 2026-07-30 (REPORT.md). Um candidato precisa bater o
// melhor ponto da SUA coluna, não o melhor número absoluto de qualquer coluna.
// Re-medido 2026-07-30 com num_predict=16384, cut=0 nas quatro. Os números
// anteriores tinham truncagem e três conclusões tiradas deles foram retratadas.
const BASELINE = {
  'v4+a1 congelado':   { gold: 0, palavras: 1877, rejeicao: null },
  'gemma4 v1':         { gold: 5, palavras: 660,  rejeicao: 0.534 },   // <- ponto a bater
  'gemma4 v2':         { gold: 3, palavras: 780,  rejeicao: 0.176 },   // span mínimo: PIOROU
  'gemma4 v3':         { gold: 5, palavras: 656,  rejeicao: 0.370 },   // empata com v1
  'qwen3.5 (refer.)':  { gold: 8, palavras: 1708, rejeicao: 0.081 },   // NÃO é alvo: eficiência 0,52
}
const N_ALVO = 9                 // as 9 que o v4+a1 destrói. Escolhidas por terem
                                 // falhado: DIAGNÓSTICO, nunca estimativa.
const PACIENCIA = 3              // ciclos seguidos sem aceite => parar
const MIN_BUDGET_TOKENS = 40_000

// ------------------------------------------------------- lições que custaram
// Cada uma destas foi paga com uma medição errada hoje. Vão em todo prompt de
// agente porque são exatamente os erros que um agente novo repetiria.
const LICOES = `
LIÇÕES JÁ PAGAS NESTE EXPERIMENTO — não as repita:

1. TAXA DE REJEIÇÃO É GUARDA, NÃO ALVO. O prompt v2 baixou a rejeição de 53,4%
   para 17,6% (3,0x melhor, a MELHOR da tabela) e PIOROU o resultado de 5/9 para
   3/9. Ela mede alucinação, não utilidade. Rejeição alta condena um candidato;
   rejeição baixa não o promove.
   Nunca proponha uma variante cuja justificativa seja "reduz rejeição".

2. TRUNCAGEM SILENCIOSA DESTRUIU TRÊS MEDIÇÕES. UNIT_CHARS cortava 89% das
   unidades; num_predict cortava o JSON e o parser devolvia [] calado (4 de 5
   unidades davam ZERO fatos); cache compartilhado faria o controle reler o
   tratamento. Antes de acreditar em qualquer número, confirme cut=0 e que o
   cache é isolado por (prompt, modelo).

3. A FRONTEIRA DO SPAN JÁ FOI EXPLORADA E EMPATOU NO TOTAL. Trecho longo (v1) e
   a oração (v3) dão 5/9 com ~658 palavras, eficiência 0,84 e 0,85. O trecho
   mínimo (v2) piorou para 3/9. Uma variante nova que só mexa em onde o span
   começa e termina provavelmente empata de novo — proponha isso apenas com um
   mecanismo que explique por que seria diferente das três já medidas.

4. O ALVO É O gemma4:12b. O qwen3.5:27b chega a 8/9 mas gasta 2,6x os tokens:
   eficiência 0,52 contra 0,84 — pior no que é o objetivo. Ele é referência de
   teto, nunca alvo. Nenhuma variante roda nele.
   A MÉTRICA É (gold/9) ÷ MIL PALAVRAS de cena. Um "gold/1k" com numerador total
   e denominador médio já foi publicado aqui e não era citável.

5. EMPATE NO AGREGADO NÃO É EXTRAÇÃO IGUAL. v1 e v3 empatam em 5/9 e trocam uma
   pergunta: só a v3 resolve 5809eb10, só a v1 resolve 8752c811. Um candidato
   NÃO precisa vencer nos mesmos ids — precisa vencer na fronteira.
   Compare SEMPRE id por id, nunca pelo total. Rode:
     /home/loterio/anaconda3/bin/python3 results/extractor_experiment/comparar.py
   Ele imprime a matriz por id, as diferenças par a par e a truncagem por arm.

6. QUATRO AFIRMAÇÕES MINHAS FORAM RETRATADAS, todas por comparar dois arms sem
   olhar os ids ou sem conferir a truncagem nos dois. Antes de escrever qualquer
   conclusão: cut=0 nos DOIS arms, e a diferença conferida id a id.

7. NÃO EXISTE PERGUNTA QUE NENHUM ARM RESOLVA. Todas as 9 são resolvidas por
   algum arm limpo; o que falta é um arm só que resolva todas.
   A ex-lição "gold longo em 8752c811 é exigência do matcher, não perda de
   extração" ESTAVA ERRADA e foi retratada: v1 e v2 resolvem essa pergunta, v3 e
   qwen não. É perda real do extrator. Não classifique uma falha como artefato do
   matcher sem antes checar se outro arm a resolve — comparar.py responde isso.
`

const GUARDRAILS = `
PROIBIDO:
- Regra calibrada numa pergunta específica do conjunto-alvo, ou qualquer texto
  de prompt que cite um id, um gold ou um assunto das 9. É overfit imediato.
- Otimizar contra a taxa de rejeição (ver lição 1).
- Alterar o matcher, o gold, o retriever ou o k. A comparação morre.
- Mudar mais de uma coisa por variante sem dizer qual das duas explica o ganho.

OBRIGATÓRIO:
- Toda variante é UM arquivo results/extractor_experiment/extract_<tag>.py, com
  apenas a constante SYSTEM diferente do extract_qwen.py. Nada mais muda.
- Registrar os ids previstos ANTES de rodar. Previsão errada é evidência de
  overfit e vale mais registrada que escondida.
`

// ------------------------------------------------------------------ schemas
const GUARD_SCHEMA = {
  type: 'object',
  required: ['ok', 'cut_total', 'cache_isolado', 'baseline_confere', 'notas'],
  properties: {
    ok: { type: 'boolean' },
    cut_total: { type: 'integer', description: 'unidades truncadas somadas; precisa ser 0' },
    cache_isolado: { type: 'boolean' },
    baseline_confere: { type: 'boolean', description: 'results-*.json batem com REPORT.md' },
    notas: { type: 'string' },
  },
}

const HIPOTESE_SCHEMA = {
  type: 'object',
  required: ['tag', 'lente', 'mudanca', 'porque', 'ids_previstos', 'risco'],
  properties: {
    tag: { type: 'string', description: 'sufixo do arquivo, ex. v4span' },
    lente: { type: 'string' },
    mudanca: { type: 'string', description: 'o que muda no SYSTEM, em uma frase' },
    porque: { type: 'string', description: 'qual falha medida isto ataca' },
    ids_previstos: { type: 'array', items: { type: 'string' },
                     description: 'ids que passariam a ter gold sobrevivente' },
    risco: { type: 'string', description: 'o que esta mudança pode piorar' },
  },
}

const MEDICAO_SCHEMA = {
  type: 'object',
  required: ['tag', 'gold', 'palavras', 'rejeicao', 'cut', 'ids_recuperados', 'previsao_conferida'],
  properties: {
    tag: { type: 'string' },
    gold: { type: 'integer' },
    palavras: { type: 'number' },
    rejeicao: { type: 'number' },
    cut: { type: 'integer' },
    ids_recuperados: { type: 'array', items: { type: 'string' } },
    previsao_conferida: { type: 'string', description: 'previstos X, acertou Y, quais erraram' },
  },
}

const VEREDITO_SCHEMA = {
  type: 'object',
  required: ['aceito', 'tag', 'razao', 'pareto'],
  properties: {
    aceito: { type: 'boolean' },
    tag: { type: 'string' },
    razao: { type: 'string' },
    pareto: { type: 'string', description: 'ganho de gold e custo em palavras vs o melhor ponto anterior do MESMO modelo' },
  },
}

// -------------------------------------------------------------------- corpo
phase('Guardas')

const guarda = await agent(`Verifique as guardas do experimento em ${REPO} ANTES de qualquer medição.

Use ${PY} (um python3 pelado cai num venv sem numpy).

1. Rode ${PY} ${DIR}/comparar.py — ele DERIVA a verdade dos results-*.json:
   matriz por id, diferenças par a par, truncagem e eficiência por arm.
   Depois leia ${DIR}/REPORT.md e confira TODA afirmação numérica contra essa
   saída, PROSA INCLUSIVE — não só as tabelas. Já aconteceu de a tabela ser
   corrigida e nove frases ao redor dela continuarem com os números antigos.
   Esta instrução não traz valores de referência de propósito: a versão anterior
   trazia, envelheceu, e o guarda passou a acusar o relatório certo de errado.
2. Some units_truncated em todos os results-*.json. Precisa ser 0. Se não for,
   qualquer comparação está contaminada — reporte ok=false.
3. Confirme que existe um diretório cache-<prompt>-<modelo> separado por
   combinação. Um cache compartilhado faria uma variante reler outra.
4. Confirme que ${DIR}/run.py aceita --prompt e --model e que o cache path
   inclui os dois.

${LICOES}

Não corrija nada. Só reporte.`, { schema: GUARD_SCHEMA, phase: 'Guardas', label: 'guardas' })

if (!guarda.ok) {
  log(`GUARDA FALHOU: ${guarda.notas}`)
  return { parado: 'guardas', guarda }
}
log(`guardas ok — cut=${guarda.cut_total}, baseline confere`)

let melhor = { gold: 5, palavras: 656, tag: 'v3' }   // v1 e v3 empatam no TOTAL (efic. 0,84/0,85)
                                                     // mas trocam ids: ver lição 5
let secos = 0
const aceitos = []

for (let ciclo = 1; budget.total ? budget.remaining() > MIN_BUDGET_TOKENS : ciclo <= 3; ciclo++) {
  if (secos >= PACIENCIA) { log(`paciência: ${PACIENCIA} ciclos sem aceite, parando`); break }

  phase('Hipóteses')
  const lentes = [
    'FRONTEIRA DO SPAN: onde começa e termina o trecho citado. A oração venceu o fragmento e o parágrafo — existe algo melhor que "a oração"? Considere oração + a anterior, que é o que value_repair.py faz.',
    'FORMA DO OBJECT: o que conta como o valor asserido. O erro medido é o modelo pôr o tópico ("dark circles") no lugar do valor, e inferir contagens que não estão no texto.',
    'COBERTURA POR FALANTE: o extrator congelado só pega fatos do usuário. Fatos do assistente eram todo o déficit. O que no prompt aumenta cobertura do assistente sem inflar volume?',
  ]

  const hipoteses = (await parallel(lentes.map((lente, i) => () =>
    agent(`Ciclo ${ciclo}. Proponha UMA variante de prompt de extração pela lente abaixo.

LENTE: ${lente}

Contexto medido (results/extractor_experiment/REPORT.md e results-*.json em ${REPO}):
${JSON.stringify(BASELINE, null, 2)}

O prompt base é a constante SYSTEM em ${DIR}/extract_qwen.py. As variantes já
testadas são extract_v2.py (span mínimo — PIOROU, matou os qualifiers) e
extract_v3.py (a oração — MELHOR ponto atual: mesma acurácia, 19% menos
palavras, mais qualifiers).
Leia as três antes de propor, e leia os rejeitados em cache-*/ para ver que
erro o modelo comete de verdade em vez de supor.

${LICOES}
${GUARDRAILS}

Sua variante roda em ${MODELO_ALVO}. Registre os ids que você espera recuperar
entre as 9 alvo — a conferência mecânica dessa previsão vale mais que o delta
agregado.`,
      { schema: HIPOTESE_SCHEMA, phase: 'Hipóteses', label: `hip:${i}` })))).filter(Boolean)

  log(`ciclo ${ciclo}: ${hipoteses.length} hipóteses — ${hipoteses.map(h => h.tag).join(', ')}`)

  phase('Medição')
  const medidas = (await pipeline(hipoteses,
    h => agent(`Implemente e meça a variante "${h.tag}".

MUDANÇA: ${h.mudanca}
PORQUÊ: ${h.porque}
IDS PREVISTOS: ${JSON.stringify(h.ids_previstos)}

1. Crie ${DIR}/extract_${h.tag}.py copiando extract_qwen.py e trocando SÓ a
   constante SYSTEM. Nada mais pode diferir — se diferir, a comparação não isola
   o prompt.
2. Rode: ${PY} ${DIR}/run.py --limit=${N_ALVO} --model=${MODELO_ALVO} --prompt=extract_${h.tag}
3. Leia results-extract_${h.tag}-*.json e reporte gold, palavras/cena médio,
   taxa de rejeição, soma de units_truncated, e quais ids recuperaram.
4. Confira a previsão id a id: quantos dos previstos recuperaram, e quais
   recuperaram sem terem sido previstos.

Se units_truncated > 0 a medição está contaminada — diga isso em vez de
reportar o número.

${LICOES}`, { schema: MEDICAO_SCHEMA, phase: 'Medição', label: `med:${h.tag}` })
  )).filter(Boolean)

  phase('Veredito')
  const veredito = await agent(`Julgue as variantes do ciclo ${ciclo} na FRONTEIRA acurácia×tokens.

MEDIDAS: ${JSON.stringify(medidas, null, 2)}
MELHOR PONTO ATUAL DO ${MODELO_ALVO}: ${JSON.stringify(melhor)}
FRONTEIRA COMPLETA: ${JSON.stringify(BASELINE, null, 2)}

REGRA DE ACEITE — Pareto, e só:
- ACEITA se gold > ${melhor.gold} E palavras <= ${Math.round(melhor.palavras * 1.10)}
  (10% de folga: acurácia comprada com tokens não é eficiência).
- ACEITA se gold == ${melhor.gold} E palavras < ${Math.round(melhor.palavras * 0.85)}
  (mesma acurácia bem mais barata também é ganho).
- REJEITA em qualquer outro caso, inclusive se a rejeição melhorou muito: o
  prompt v2 provou que isso não indica utilidade.

Com cut > 0 em qualquer variante, rejeite-a: a medição não vale.

Se nenhuma passar, diga isso claramente. Um ciclo seco é resultado, não falha —
o loop tem paciência ${PACIENCIA} e parar cedo é melhor que aceitar ruído.

${LICOES}`, { schema: VEREDITO_SCHEMA, phase: 'Veredito', label: `veredito:c${ciclo}` })

  const linha = { ciclo, tag: veredito.tag, aceito: veredito.aceito, razao: veredito.razao,
                  medidas: medidas.map(m => ({ tag: m.tag, gold: m.gold, palavras: m.palavras, rejeicao: m.rejeicao })) }
  await agent(`Anexe uma linha JSON a ${CYCLE_LOG} (crie o arquivo se não existir):
${JSON.stringify(linha)}
Só isso. Não rode mais nada.`, { phase: 'Veredito', label: `log:c${ciclo}`, effort: 'low' })

  if (veredito.aceito) {
    const ganhador = medidas.find(m => m.tag === veredito.tag)
    if (ganhador) melhor = { gold: ganhador.gold, palavras: ganhador.palavras, tag: ganhador.tag }
    aceitos.push(veredito)
    secos = 0
    log(`ciclo ${ciclo}: ACEITO ${veredito.tag} — ${veredito.pareto}`)
  } else {
    secos++
    log(`ciclo ${ciclo}: seco (${secos}/${PACIENCIA}) — ${veredito.razao}`)
  }
}

return {
  melhor,
  aceitos,
  ciclos_secos_no_fim: secos,
  nota: 'n=9 escolhidas por terem falhado: diagnóstico, não estimativa. ' +
        'Um ganho aqui precisa ser confirmado nas 53 SSA antes de virar conclusão.',
}
