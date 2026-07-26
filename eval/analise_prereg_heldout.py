"""Análise pré-registrada do held-out (docs/prereg-heldout.md, commit f534352).

Bootstrap pareado 10k, CI90, correção de Holm sobre H1-H4, α=0.10.
Nada aqui escolhe hipótese ou margem: tudo veio congelado do pré-registro.
"""
import json
import random

RESULTS = ("/media/loterio/workspace/workspace/research/scene-memory/"
           ".claude/worktrees/frozen-prereg/results")
BOOTSTRAP_SAMPLES = 10_000
CI_LOW_PERCENTILE, CI_HIGH_PERCENTILE = 5, 95     # CI90
NON_INFERIORITY_MARGIN = -0.03                     # H1 e H4
ALPHA = 0.10
random.seed(20260726)


def load(name: str) -> dict:
    with open(f"{RESULTS}/{name}.json", encoding="utf-8") as handle:
        return json.load(handle)


scene_read = load("frozen_sceneread_rows")
conv = load("frozen_conv_rows")
topk = load("frozen_e2e_topk_rows")
topk_rec = load("frozen_e2e_topk_rec_rows")

read_by_id = {row["id"]: row for row in scene_read["rows"]}
conv_by_id = {row["id"]: row for row in conv["rows"]}
topk_by_id = {row["id"]: row for row in topk["rows"]}
topk_rec_by_id = {row["id"]: row for row in topk_rec["rows"]}
question_ids = [row["id"] for row in scene_read["rows"]]


def paired_bootstrap(pairs: list[tuple[bool, bool]]) -> tuple[float, float, float]:
    """(delta observado, limite inferior CI90, limite superior CI90) de a - b."""
    observed = sum(a - b for a, b in pairs) / len(pairs)
    deltas = []
    size = len(pairs)
    for _ in range(BOOTSTRAP_SAMPLES):
        resample = [pairs[random.randrange(size)] for _ in range(size)]
        deltas.append(sum(a - b for a, b in resample) / size)
    deltas.sort()
    low = deltas[int(BOOTSTRAP_SAMPLES * CI_LOW_PERCENTILE / 100)]
    high = deltas[int(BOOTSTRAP_SAMPLES * CI_HIGH_PERCENTILE / 100)]
    return observed, low, high


def bootstrap_p_value(pairs: list[tuple[bool, bool]], margin: float) -> float:
    """p unilateral para H0: delta <= margin (não-inferioridade)."""
    size = len(pairs)
    observed = sum(a - b for a, b in pairs) / size
    centered = []
    for _ in range(BOOTSTRAP_SAMPLES):
        resample = [pairs[random.randrange(size)] for _ in range(size)]
        centered.append(sum(a - b for a, b in resample) / size - observed + margin)
    return sum(1 for value in centered if value >= observed) / BOOTSTRAP_SAMPLES


print("=" * 74)
print("ANÁLISE PRÉ-REGISTRADA — held-out LongMemEval-S (n=422, nunca inspecionado)")
print("=" * 74)

# ---------------------------------------------------------------- H1
print("\n### H1 — compressão (tese central), não-inferioridade")
print("scene-reader (~597 palavras/cena) >= leitor cru topk (~9000 palavras) - 0.03")
h1_pairs = [(read_by_id[qid]["hit"], topk_by_id[qid]["hit"]) for qid in question_ids]
h1_delta, h1_low, h1_high = paired_bootstrap(h1_pairs)
h1_p = bootstrap_p_value(h1_pairs, NON_INFERIORITY_MARGIN)
scene_acc = sum(a for a, _ in h1_pairs) / len(h1_pairs)
topk_acc = sum(b for _, b in h1_pairs) / len(h1_pairs)
print(f"  scene-reader={scene_acc:.3f}  topk={topk_acc:.3f}  Δ={h1_delta:+.3f}"
      f"  CI90[{h1_low:+.3f},{h1_high:+.3f}]  p={h1_p:.4f}")
print(f"  critério: limite inferior CI90 > {NON_INFERIORITY_MARGIN:+.3f}"
      f"  ->  {'PASSA' if h1_low > NON_INFERIORITY_MARGIN else 'FALHA'}")

# comparação secundária registrada: topk_rec (leitor cru + ordem cronológica)
rec_pairs = [(read_by_id[qid]["hit"], topk_rec_by_id[qid]["hit"]) for qid in question_ids]
rec_delta, rec_low, rec_high = paired_bootstrap(rec_pairs)
print(f"  [secundário] vs topk_rec={sum(b for _, b in rec_pairs)/len(rec_pairs):.3f}: "
      f"Δ={rec_delta:+.3f} CI90[{rec_low:+.3f},{rec_high:+.3f}]")

# ---------------------------------------------------------------- H3
print("\n### H3 — abstenção calibrada (24 perguntas `_abs` do held-out)")
abs_ids = [qid for qid in question_ids if qid.endswith("_abs")]
abstained = [conv_by_id[qid]["abstained"] for qid in abs_ids if qid in conv_by_id]
abstain_rate = sum(abstained) / len(abstained) if abstained else 0.0
non_abs_ids = [qid for qid in question_ids if not qid.endswith("_abs")]
base_rate = (sum(conv_by_id[qid]["abstained"] for qid in non_abs_ids if qid in conv_by_id)
             / max(1, len(non_abs_ids)))
print(f"  n_abs={len(abstained)}  abstenção correta={sum(abstained)}/{len(abstained)}"
      f" = {abstain_rate:.3f}   (taxa base nas não-_abs: {base_rate:.3f})")
print(f"  critério: > 1/3  ->  {'PASSA' if abstain_rate > 1/3 else 'FALHA'}")

# ---------------------------------------------------------------- H4
print("\n### H4 — contagem: estrutural >= scene-reader - 0.03 (subconjunto count)")
count_ids = [qid for qid in question_ids
             if qid in conv_by_id and conv_by_id[qid]["kind"] == "count"]
h4_pairs = [(conv_by_id[qid]["obj_hit"], read_by_id[qid]["hit"]) for qid in count_ids]
h4_delta, h4_low, h4_high = paired_bootstrap(h4_pairs)
h4_p = bootstrap_p_value(h4_pairs, NON_INFERIORITY_MARGIN)
print(f"  n={len(h4_pairs)}  estrutural={sum(a for a, _ in h4_pairs)/len(h4_pairs):.3f}"
      f"  scene-reader={sum(b for _, b in h4_pairs)/len(h4_pairs):.3f}"
      f"  Δ={h4_delta:+.3f}  CI90[{h4_low:+.3f},{h4_high:+.3f}]  p={h4_p:.4f}")
print(f"  critério: limite inferior CI90 > {NON_INFERIORITY_MARGIN:+.3f}"
      f"  ->  {'PASSA' if h4_low > NON_INFERIORITY_MARGIN else 'FALHA'}")

# ---------------------------------------------------------------- Holm
print("\n### Correção de Holm (α=0.10, H1-H4)")
print("  H2 (escala MAB 262k) já fechou como FALHA por critério direto")
print("  (Δ=+0.064 < +0.119 exigido e CI90[-0.051,+0.179] cruza zero).")
hypotheses = [("H1", h1_p), ("H3", None), ("H4", h4_p)]
testable = sorted([(name, p) for name, p in hypotheses if p is not None],
                  key=lambda item: item[1])
for rank, (name, p_value) in enumerate(testable):
    holm_threshold = ALPHA / (len(testable) - rank)
    print(f"  {name}: p={p_value:.4f} vs α/{len(testable)-rank}={holm_threshold:.4f}"
          f"  ->  {'rejeita H0 (PASSA)' if p_value < holm_threshold else 'não rejeita (FALHA)'}")
print(f"  H3 é critério direto (taxa > 1/3), sem teste -> "
      f"{'PASSA' if abstain_rate > 1/3 else 'FALHA'}")

# ---------------------------------------------------------------- categorias
print("\n### Quebra por categoria (previsões registradas no pré-registro)")
categories = sorted({row["category"] for row in scene_read["rows"]})
print(f"  {'categoria':<28} {'n':>4} {'scene-read':>11} {'topk':>7} {'Δ':>7} {'estrut':>7}")
for category in categories:
    ids = [qid for qid in question_ids if read_by_id[qid]["category"] == category]
    scene = sum(read_by_id[qid]["hit"] for qid in ids) / len(ids)
    raw = sum(topk_by_id[qid]["hit"] for qid in ids) / len(ids)
    structural = (sum(conv_by_id[qid]["obj_hit"] for qid in ids if qid in conv_by_id)
                  / max(1, len([qid for qid in ids if qid in conv_by_id])))
    print(f"  {category:<28} {len(ids):>4} {scene:>11.3f} {raw:>7.3f} "
          f"{scene - raw:>+7.3f} {structural:>7.3f}")

# ---------------------------------------------------------------- fronteira
print("\n### Fronteira custo-acurácia (métrica-resultado do pré-registro)")
print(f"  {'condição':<26} {'palavras/pergunta':>18} {'acurácia':>9}")
print(f"  {'estrutural (zero leitor)':<26} {0:>18} "
      f"{sum(conv_by_id[qid]['obj_hit'] for qid in question_ids if qid in conv_by_id)/len(question_ids):>9.3f}")
print(f"  {'scene-reader':<26} {scene_read['avg_words']:>18.0f} {scene_acc:>9.3f}")
print(f"  {'leitor cru topk':<26} {'~9000':>18} {topk_acc:>9.3f}")
print(f"  {'leitor cru topk_rec':<26} {'~9000':>18} "
      f"{sum(b for _, b in rec_pairs)/len(rec_pairs):>9.3f}")
print("\nNota: as linhas do conv vêm de uma re-execução instrumentada cuja")
print("seleção de slot realizou obj=0.145 (run limpo pré-registrado: 0.137) —")
print("variância de re-seleção do LLM, reportada como banda.")

# --------------------------------------------- suplementar (EXPLORATÓRIO)
print("\n### Suplementar EXPLORATÓRIO — excluindo single-session-assistant")
print("A fraqueza foi PREVISTA por escrito no pré-registro (o extrator mira")
print("fatos do USUÁRIO por design), mas a exclusão NÃO é hipótese testada.")
kept = [qid for qid in question_ids
        if read_by_id[qid]["category"] != "single-session-assistant"]
sub_pairs = [(read_by_id[qid]["hit"], topk_by_id[qid]["hit"]) for qid in kept]
sub_delta, sub_low, sub_high = paired_bootstrap(sub_pairs)
print(f"  n={len(sub_pairs)}  scene-reader={sum(a for a,_ in sub_pairs)/len(sub_pairs):.3f}"
      f"  topk={sum(b for _,b in sub_pairs)/len(sub_pairs):.3f}"
      f"  Δ={sub_delta:+.3f}  CI90[{sub_low:+.3f},{sub_high:+.3f}]")
print(f"  não-inferioridade (limite > -0.030): "
      f"{'passaria' if sub_low > NON_INFERIORITY_MARGIN else 'não passaria'}"
      f" | superioridade (limite > 0): {'sim' if sub_low > 0 else 'não'}")
