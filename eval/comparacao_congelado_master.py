"""Comparação congelado vs master das hipóteses do held-out (EXPLORATÓRIO).

Reusa exatamente os critérios pré-registrados; só a fonte das linhas muda.
Os baselines de leitor cru são os mesmos (caminho e2e não tocado).
"""
import json
import random

REPO = "/media/loterio/workspace/workspace/research/scene-memory"
FROZEN_RESULTS = f"{REPO}/.claude/worktrees/frozen-prereg/results"
MASTER_RESULTS = f"{REPO}/results"
BOOTSTRAP_SAMPLES = 10_000
NON_INFERIORITY_MARGIN = -0.03
random.seed(20260726)


def load(directory: str, name: str) -> dict:
    with open(f"{directory}/{name}.json", encoding="utf-8") as handle:
        return json.load(handle)


def rows_by_id(payload: dict) -> dict:
    return {row["id"]: row for row in payload["rows"]}


topk = rows_by_id(load(FROZEN_RESULTS, "frozen_e2e_topk_rows"))
frozen_read = rows_by_id(load(FROZEN_RESULTS, "frozen_sceneread_rows"))
frozen_conv = rows_by_id(load(FROZEN_RESULTS, "frozen_conv_rows"))
master_read = rows_by_id(load(MASTER_RESULTS, "master_sceneread_rows"))
master_conv = rows_by_id(load(MASTER_RESULTS, "master_conv_rows"))
question_ids = list(frozen_read)


def paired_bootstrap(pairs: list[tuple[bool, bool]]) -> tuple[float, float, float]:
    observed = sum(a - b for a, b in pairs) / len(pairs)
    size = len(pairs)
    deltas = sorted(
        sum(a - b for a, b in (pairs[random.randrange(size)] for _ in range(size))) / size
        for _ in range(BOOTSTRAP_SAMPLES))
    return (observed, deltas[int(0.05 * BOOTSTRAP_SAMPLES)],
            deltas[int(0.95 * BOOTSTRAP_SAMPLES)])


print("=" * 76)
print("CONGELADO vs MASTER — hipóteses do held-out (EXPLORATÓRIO, prereg gasto)")
print("=" * 76)

print("\n### H1 — scene-reader vs leitor cru topk (margem -0.03)")
for label, read_rows in (("congelado", frozen_read), ("master", master_read)):
    pairs = [(read_rows[qid]["hit"], topk[qid]["hit"]) for qid in question_ids]
    delta, low, high = paired_bootstrap(pairs)
    scene_acc = sum(a for a, _ in pairs) / len(pairs)
    print(f"  {label:<10} scene={scene_acc:.3f} topk={sum(b for _, b in pairs)/len(pairs):.3f}"
          f"  Δ={delta:+.3f} CI90[{low:+.3f},{high:+.3f}]  "
          f"{'PASSA' if low > NON_INFERIORITY_MARGIN else 'FALHA'}")

print("\n### H3 — abstenção nas 24 `_abs`")
for label, conv_rows in (("congelado", frozen_conv), ("master", master_conv)):
    abs_ids = [qid for qid in question_ids if qid.endswith("_abs") and qid in conv_rows]
    other_ids = [qid for qid in question_ids
                 if not qid.endswith("_abs") and qid in conv_rows]
    correct = sum(conv_rows[qid]["abstained"] for qid in abs_ids)
    base = sum(conv_rows[qid]["abstained"] for qid in other_ids) / len(other_ids)
    rate = correct / len(abs_ids)
    print(f"  {label:<10} {correct}/{len(abs_ids)} = {rate:.3f}  (base {base:.3f})  "
          f"{'PASSA' if rate > 1/3 else 'FALHA'}")

print("\n### H4 — estrutural vs scene-reader no subconjunto count (margem -0.03)")
for label, conv_rows, read_rows in (("congelado", frozen_conv, frozen_read),
                                    ("master", master_conv, master_read)):
    count_ids = [qid for qid in question_ids
                 if qid in conv_rows and conv_rows[qid]["kind"] == "count"]
    pairs = [(conv_rows[qid]["obj_hit"], read_rows[qid]["hit"]) for qid in count_ids]
    delta, low, high = paired_bootstrap(pairs)
    print(f"  {label:<10} n={len(pairs)} estrutural={sum(a for a, _ in pairs)/len(pairs):.3f}"
          f" scene-reader={sum(b for _, b in pairs)/len(pairs):.3f}"
          f"  Δ={delta:+.3f} CI90[{low:+.3f},{high:+.3f}]  "
          f"{'PASSA' if low > NON_INFERIORITY_MARGIN else 'FALHA'}")

print("\n### Categorias — scene-reader, congelado vs master")
categories = sorted({row["category"] for row in frozen_read.values()})
print(f"  {'categoria':<28} {'n':>4} {'congelado':>10} {'master':>8} {'topk':>7}")
for category in categories:
    ids = [qid for qid in question_ids if frozen_read[qid]["category"] == category]
    print(f"  {category:<28} {len(ids):>4} "
          f"{sum(frozen_read[qid]['hit'] for qid in ids)/len(ids):>10.3f} "
          f"{sum(master_read[qid]['hit'] for qid in ids)/len(ids):>8.3f} "
          f"{sum(topk[qid]['hit'] for qid in ids)/len(ids):>7.3f}")

print("\n### Exploratório — excluindo single-session-assistant")
for label, read_rows in (("congelado", frozen_read), ("master", master_read)):
    kept = [qid for qid in question_ids
            if read_rows[qid]["category"] != "single-session-assistant"]
    pairs = [(read_rows[qid]["hit"], topk[qid]["hit"]) for qid in kept]
    delta, low, high = paired_bootstrap(pairs)
    print(f"  {label:<10} n={len(pairs)} scene={sum(a for a, _ in pairs)/len(pairs):.3f}"
          f" topk={sum(b for _, b in pairs)/len(pairs):.3f}"
          f"  Δ={delta:+.3f} CI90[{low:+.3f},{high:+.3f}]"
          f"  superioridade: {'sim' if low > 0 else 'não'}")

# quantas perguntas mudaram de resultado entre os dois códigos
flipped_read = sum(frozen_read[qid]["hit"] != master_read[qid]["hit"]
                   for qid in question_ids)
flipped_conv = sum(frozen_conv[qid]["obj_hit"] != master_conv[qid]["obj_hit"]
                   for qid in question_ids if qid in frozen_conv and qid in master_conv)
print(f"\n### Estabilidade: scene-read mudou em {flipped_read}/{len(question_ids)} perguntas; "
      f"conv estrutural em {flipped_conv}")
