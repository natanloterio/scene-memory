"""Tests: normalização estrutural write-side (struct_norm).

Cobre as regras determinísticas sobre as triplas do extrator: relação absorvida
no sujeito ('the R of X'|'is'), padrões nomeados (educated/child/head of state),
strip de wrapper de objeto, e o contador de parse-rate com os irrecuperáveis
(f200 'the author') marcados para re-extração dirigida — nunca adivinhados.

Run with `python3 tests/test_struct_norm.py` or pytest.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.scene import canon, struct_norm as sn  # noqa: E402

_TRIPLES = Path(__file__).resolve().parents[1] / "data" / "triples" / \
    "sh_6k.qwen2.5-coder_14b.json"


# ---------- norm_triple: regras unitárias ----------

def test_norm_the_r_of_x():
    assert sn.norm_triple("the chairperson of fatah", "is", "mahmoud abbas") == \
        ("fatah", "chairperson", "mahmoud abbas")
    assert sn.norm_triple("the author of a wizard of earthsea", "is", "ursula k. le guin") == \
        ("a wizard of earthsea", "author", "ursula k. le guin")


def test_norm_univeristy_typo():
    assert sn.norm_triple("the univeristy where bob dylan was educated", "is",
                          "university of minnesota") == \
        ("bob dylan", "educated at", "university of minnesota")


def test_norm_possessive_child():
    assert sn.norm_triple("walter chrysler's child", "is", "walter percy chrysler jr.") == \
        ("walter chrysler", "child", "walter percy chrysler jr.")


def test_norm_head_of_state():
    assert sn.norm_triple("current head of state in united kingdom", "name",
                          "emmerson mnangagwa") == \
        ("united kingdom", "head of state", "emmerson mnangagwa")


def test_norm_head_of_government():
    assert sn.norm_triple("the current head of the italy government", "is",
                          "giuseppe conte") == \
        ("italy", "head of government", "giuseppe conte")


def test_norm_object_wrapper_stripped():
    assert sn.norm_triple("thomas kyd", "was born in", "the city of london") == \
        ("thomas kyd", "was born in", "london")


def test_norm_healthy_triple_untouched():
    healthy = ("amy winehouse", "died in", "camden town")
    assert sn.norm_triple(*healthy) == healthy


def test_norm_unfixable_returns_none():
    # sujeito sem entidade: não adivinhar — marcar para re-extração dirigida
    assert sn.norm_triple("the author", "is", "aristotle") is None


# ---------- normalize_triples: cascata + parse-rate ----------

def test_normalize_triples_stats_and_passthrough():
    triples = {
        "f0": ("the capital of hungary", "is", "budapest"),
        "f1": ("amy winehouse", "died in", "the city of camden town"),
        "f2": ("the author", "is", "aristotle"),          # irrecuperável
        "f3": ("ok subject", "ok relation", "ok object"),
    }
    normalized, stats = sn.normalize_triples(triples)
    assert normalized["f0"] == ("hungary", "capital", "budapest")
    assert normalized["f1"] == ("amy winehouse", "died in", "camden town")
    assert normalized["f2"] == ("the author", "is", "aristotle")   # preservada como veio
    assert normalized["f3"] == ("ok subject", "ok relation", "ok object")
    assert stats["total"] == 4
    assert stats["subject_fixed"] == 1
    assert stats["object_stripped"] == 1
    assert stats["needs_reextraction"] == ["f2"]


# ---------- dado real (skip offline) ----------

def test_real_absorbed_relations_recovered():
    if not _TRIPLES.exists():
        print("  (skip: sem cache de triplas 14B)")
        return
    triples = {k: tuple(v) for k, v in json.loads(_TRIPLES.read_text()).items()}
    before = sum(1 for s, r, o in triples.values() if not canon.canon_relation(r))
    normalized, stats = sn.normalize_triples(triples)
    after = sum(1 for s, r, o in normalized.values() if not canon.canon_relation(r))
    assert before == 52, before
    # tudo recuperado exceto os irrecuperáveis declarados
    assert after == len(stats["needs_reextraction"]), (after, stats["needs_reextraction"])
    assert after <= 3, f"irrecuperáveis demais: {stats['needs_reextraction']}"
    assert "f200" in stats["needs_reextraction"]
    assert stats["object_stripped"] >= 9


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
