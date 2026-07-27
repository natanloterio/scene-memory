"""Inspeção dos exemplares de padrão 2/3 no pool do slot REALMENTE escolhido."""
import sys
from pathlib import Path

sys.path.insert(0, "/tmp/claude-1000/-media-loterio-workspace-workspace-research/526f1153-7f7f-4165-a156-0f8a5de9dd53/scratchpad")
from c6h_base import carrega_cenas, carrega_escolhas, MERGE_SIM  # noqa: E402
from scene_memory.scene.query import merged_pool                 # noqa: E402

ALVOS = sys.argv[1:] or ["099778bb", "gpt4_f420262d", "b759caee", "778164c6",
                         "fca762bc", "1e043500", "71017277", "a96c20ee"]

cenas = carrega_cenas()
escolhas = carrega_escolhas()
por_id = {exemplo.id: (exemplo, scene) for exemplo, scene in cenas}

for alvo in ALVOS:
    exemplo, scene = por_id[alvo]
    escolha = escolhas[alvo]
    print("=" * 100)
    print(f"[{alvo}] Q: {exemplo.query}")
    print(f"  GOLD: {exemplo.gold_answer!r}")
    print(f"  escolha: {escolha.slot_key!r} none={escolha.none_explicito} n_slots={escolha.n_slots}")
    if escolha.slot_key is None:
        continue
    slot = scene.slots[escolha.slot_key]
    print(f"  slot.subject={slot.subject!r} slot.relation={slot.relation!r}")
    print("  VALORES CRUS do slot escolhido:")
    for valor in sorted(slot.values, key=lambda v: v.unit.ts):
        print(f"    ts={valor.unit.ts} obj={valor.obj[:260]!r}")
    print("  POOL resolvido (merged_pool):")
    for valor in merged_pool(scene, slot, MERGE_SIM):
        print(f"    ts={valor.unit.ts} obj={valor.obj[:260]!r}")
