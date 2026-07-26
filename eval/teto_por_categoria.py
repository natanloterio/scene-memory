"""Onde está o teto de cada categoria do held-out? (CPU, cache, zero LLM)

Decompõe o erro em três camadas, por categoria:
  1. recuperação — o gold aparece em alguma das top-5 sessões?
  2. representação — o gold sobrevive na CENA renderizada (~597 palavras)?
  3. leitura — a cena carrega o gold e o leitor ainda assim errou?

A camada 3 sai cruzando com as linhas por pergunta já medidas (master).
Assim separamos "impossível" de "recuperável" e ordenamos as alavancas.
"""
import json
import sys
from collections import defaultdict

REPO = "/media/loterio/workspace/workspace/research/scene-memory"
sys.path.insert(0, REPO)

from scene_memory import datasets
from scene_memory.eval.e2e import substring_match_relaxed
from scene_memory.retrieve.base import make as make_retriever
from scene_memory.scene.answer import render_scene
from scene_memory.scene.scene import Scene
from scene_memory.scene.session_facts import extract_session_facts

TOP_K = 5


class CachedOnlyClient:
    model = "gemma4:12b"
    seed = 42

    def complete(self, system_prompt: str, prompt: str) -> str:
        raise RuntimeError("diagnóstico deve ler só o cache")


with open(f"{REPO}/results/master_sceneread_rows.json", encoding="utf-8") as handle:
    read_rows = {row["id"]: row for row in json.load(handle)["rows"]}
with open(f"{REPO}/.claude/worktrees/frozen-prereg/results/frozen_e2e_topk_rows.json",
          encoding="utf-8") as handle:
    topk_rows = {row["id"]: row for row in json.load(handle)["rows"]}

examples = datasets.load("lme_heldout_s")
retriever = make_retriever("bm25")
client = CachedOnlyClient()

counters = defaultdict(lambda: defaultdict(int))
for example in examples:
    gold = example.gold_answer or ""
    category = example.category
    counters[category]["n"] += 1

    ranked = retriever.retrieve(example.units, example.query, TOP_K)
    by_id = {unit.id: unit for unit in example.units}
    top = [by_id[result.unit_id] for result in ranked]
    facts = extract_session_facts(top, client, cache_key=example.id,
                                  version="v4", passes=2, progress=False)
    scene_text = render_scene(Scene.from_multi(top, facts))

    gold_retrieved = any(substring_match_relaxed(unit.text, gold) for unit in top)
    gold_in_scene = substring_match_relaxed(scene_text, gold)
    scene_hit = read_rows[example.id]["hit"]
    topk_hit = topk_rows[example.id]["hit"]

    counters[category]["recuperado"] += gold_retrieved
    counters[category]["na_cena"] += gold_in_scene
    counters[category]["cena_acertou"] += scene_hit
    counters[category]["topk_acertou"] += topk_hit
    # perdido na extração: estava nas sessões, não sobreviveu na cena
    counters[category]["perdido_extracao"] += gold_retrieved and not gold_in_scene
    # perdido na leitura: estava na cena e o leitor errou
    counters[category]["perdido_leitura"] += gold_in_scene and not scene_hit

print(f"{'categoria':<27} {'n':>4} {'recup':>6} {'cena':>6} {'lê':>6} {'topk':>6}"
      f" | {'perde extr':>10} {'perde leit':>10}")
totals = defaultdict(int)
for category in sorted(counters):
    row = counters[category]
    size = row["n"]
    for key, value in row.items():
        totals[key] += value
    print(f"{category:<27} {size:>4} {row['recuperado']/size:>6.3f} "
          f"{row['na_cena']/size:>6.3f} {row['cena_acertou']/size:>6.3f} "
          f"{row['topk_acertou']/size:>6.3f} | "
          f"{row['perdido_extracao']:>10} {row['perdido_leitura']:>10}")

size = totals["n"]
print(f"{'TOTAL':<27} {size:>4} {totals['recuperado']/size:>6.3f} "
      f"{totals['na_cena']/size:>6.3f} {totals['cena_acertou']/size:>6.3f} "
      f"{totals['topk_acertou']/size:>6.3f} | "
      f"{totals['perdido_extracao']:>10} {totals['perdido_leitura']:>10}")

print("\nAlavancas ordenadas por ganho máximo no agregado das 422:")
levers = []
for category in counters:
    row = counters[category]
    # teto se a extração parasse de perder o que a recuperação entrega
    gain_extraction = row["perdido_extracao"] / size
    gain_reading = row["perdido_leitura"] / size
    levers.append((gain_extraction, f"extração em {category}",
                   f"{row['perdido_extracao']} perguntas"))
    levers.append((gain_reading, f"leitura em {category}",
                   f"{row['perdido_leitura']} perguntas"))
for gain, name, detail in sorted(levers, reverse=True)[:8]:
    print(f"  +{gain:.3f}  {name:<45} ({detail})")
print(f"\nreferência: cena hoje {totals['cena_acertou']/size:.3f}, "
      f"leitor cru {totals['topk_acertou']/size:.3f}, "
      f"teto da recuperação {totals['recuperado']/size:.3f}")
