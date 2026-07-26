"""Tests: walk.py — baseline zero-LLM por enumeração de caminhos current-only.

Run with `python3 tests/test_walk.py` or pytest.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.datasets import mh_templates as mt  # noqa: E402
from scene_memory.scene import walk as wk  # noqa: E402
from scene_memory.scene.scene import Scene  # noqa: E402
from scene_memory.types import MemoryUnit  # noqa: E402

_MH_PATH = Path(__file__).resolve().parents[1] / "data" / "mab_raw" / "conflict_mh_6k.json"


def _scene(triples):
    units = [MemoryUnit(id=fid, text=" ".join(t), ts=i)
             for i, (fid, t) in enumerate(sorted(triples.items()))]
    return Scene.from_triples(units, triples)


def test_walk_picks_covered_path():
    triples = {
        "f0": ("BookX", "author", "New Author"),
        "f1": ("New Author", "citizen", "Belgium"),
        "f2": ("New Author", "spouse", "Someone"),
    }
    scene = _scene(triples)
    result = wk.resolve_walk(scene, "What is the country of citizen of the author of BookX?")
    assert result.value == "Belgium"        # caminho author->citizen cobre mais tokens


def test_walk_tie_abstains():
    triples = {
        "f0": ("Entity", "head of state", "A"),
        "f1": ("Entity", "head of government", "B"),
    }
    scene = _scene(triples)
    result = wk.resolve_walk(scene, "Who is the head of Entity?")
    assert result.value is None
    assert result.abstained_at == "tie"


def test_walk_no_anchor_abstains():
    scene = _scene({"f0": ("A", "r", "b")})
    assert wk.resolve_walk(scene, "unrelated?").abstained_at == "anchor"


def test_real_walk_floor():
    if not _MH_PATH.exists():
        print("  (skip: sem conflict_mh_6k.json)")
        return
    raw = json.loads(_MH_PATH.read_text())
    facts = mt.parse_context(raw["context"])
    triples = {f"f{f.idx}": (f.subject, f.relation, f.obj) for f in facts if f.relation}
    units = [MemoryUnit(id=f"f{f.idx}", text=f.text, ts=f.idx) for f in facts if f.relation]
    scene = Scene.from_triples(units, triples)
    ok = abstain = wrong = 0
    for question, answers in zip(raw["questions"], raw["answers"]):
        if mt.derive_gold_chain(facts, question, answers[0] if answers else "") is None:
            continue
        result = wk.resolve_walk(scene, question)
        if result.value is None:
            abstain += 1
        elif result.value.lower() == answers[0].lower():
            ok += 1
        else:
            wrong += 1
    print(f"  (walk zero-LLM sobre templates: {ok}/96, {abstain} abstenções, {wrong} erros)")
    # baseline DEVE ficar abaixo do chain (95/96) — é o ponto: isola o valor
    # do maquinário de sinal/parada; piso frouxo só para pegar regressão grossa
    assert ok >= 55, f"walk caiu demais: {ok}/96"


def _run_all():
    passed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"  PASS {name}")
            passed += 1
    print(f"\n{passed} tests passed")


if __name__ == "__main__":
    _run_all()
