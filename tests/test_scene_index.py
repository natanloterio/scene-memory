"""Tests: índice by_subject da Scene + menu restrito (candidates) no select_slot_llm.

Run with `python3 tests/test_scene_index.py` or pytest.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.scene.query import select_slot_llm  # noqa: E402
from scene_memory.scene.scene import Scene  # noqa: E402
from scene_memory.types import MemoryUnit  # noqa: E402


def _units(*texts):
    return [MemoryUnit(id=f"u{i}", text=t, ts=i) for i, t in enumerate(texts)]


def _scene():
    units = _units("a", "b", "c", "d")
    triples = {
        "u0": ("Charles Dickens", "spouse", "Catherine Dickens"),
        "u1": ("Charles Dickens", "born in city", "Portsmouth"),
        "u2": ("Belgium", "capital", "Brussels"),
        "u3": ("charles dickens", "citizen", "United Kingdom"),  # grafia variada
    }
    return Scene.from_triples(units, triples)


# ---------- by_subject ----------

def test_by_subject_groups_canonical():
    scene = _scene()
    dickens = scene.by_subject.get("charles dickens", [])
    assert len(dickens) == 3            # spouse, born, citizen — grafia canonizada
    assert {s.relation for s in dickens} == {"spouse", "born in city", "citizen"}
    assert len(scene.by_subject.get("belgium", [])) == 1


def test_by_subject_missing_key_empty():
    scene = _scene()
    assert scene.by_subject.get("napoleon", []) == []


def test_by_subject_from_multi():
    units = _units("s1")
    scene = Scene.from_multi(units, {"u0": [("A", "r1", "x"), ("The B", "r2", "y")]})
    assert set(scene.by_subject) == {"a", "b"}   # artigo removido pelo canon


# ---------- select_slot_llm com candidates ----------

class _MenuClient:
    """Grava o menu recebido e devolve sempre '0'."""
    name = "menu-spy"

    def __init__(self):
        self.last_user = ""

    def complete(self, system, user):
        self.last_user = user
        return "0"


def test_select_slot_llm_default_unchanged():
    scene = _scene()
    client = _MenuClient()
    slot, explicit_none = select_slot_llm(scene, "who is the spouse?", client)
    assert slot is not None and explicit_none is False
    # menu default: TODOS os slots com current
    assert client.last_user.count("|") == 4


def test_select_slot_llm_restricted_menu():
    scene = _scene()
    client = _MenuClient()
    candidates = scene.by_subject["charles dickens"]
    slot, _ = select_slot_llm(scene, "who is the spouse?", client, candidates=candidates)
    assert slot in candidates
    assert client.last_user.count("|") == 3      # só os slots da entidade


def test_select_slot_llm_candidates_empty_abstains():
    scene = _scene()
    client = _MenuClient()
    slot, explicit_none = select_slot_llm(scene, "q?", client, candidates=[])
    assert slot is None and explicit_none is False
    assert client.last_user == ""                # nem chamou o modelo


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
