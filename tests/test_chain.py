"""Tests: chain.py — travessia multi-hop com regra de parada explícita.

A regra de parada é o furo de mecanismo que a cross-validação apontou; os casos
q22/q58/q62/q82 do mh_6k (parada com sinal, hops sem sinal lexical, label
corrompido, paráfrase de relação) são testados AQUI, antes de qualquer prereg.

Run with `python3 tests/test_chain.py` or pytest.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.datasets import mh_templates as mt  # noqa: E402
from scene_memory.scene import chain as ch  # noqa: E402
from scene_memory.scene.scene import Scene  # noqa: E402
from scene_memory.types import MemoryUnit  # noqa: E402

_MH_PATH = Path(__file__).resolve().parents[1] / "data" / "mab_raw" / "conflict_mh_6k.json"


def _scene(triples):
    units = [MemoryUnit(id=fid, text=" ".join(t), ts=i)
             for i, (fid, t) in enumerate(sorted(triples.items()))]
    return Scene.from_triples(units, triples)


_BASE = {
    "f0": ("BookX", "author", "Old Author"),
    "f1": ("BookX", "author", "New Author"),          # update: current
    "f2": ("New Author", "citizen", "Belgium"),
    "f3": ("Belgium", "capital", "Brussels"),
    "f4": ("Old Author", "citizen", "France"),
}


# ---------- âncora ----------

def test_anchor_longest_substring():
    scene = _scene(_BASE)
    assert ch.find_anchor(scene, "Who is the author of BookX?") == "bookx"
    assert ch.find_anchor(scene, "What is the capital of Belgium today?") == "belgium"
    assert ch.find_anchor(scene, "Nothing matches here") is None


# ---------- travessia com sinal ----------

def test_resolve_chain_depth2_uses_current():
    scene = _scene(_BASE)
    result = ch.resolve_chain(
        scene, "What is the country of citizenship of the author of BookX?")
    assert result.value == "Belgium"                 # via New Author (current), não France
    assert [h.relation for h in result.hops] == ["author", "citizen"]


def test_resolve_chain_depth3():
    scene = _scene(_BASE)
    result = ch.resolve_chain(
        scene, "What is the capital of the country of citizenship of the author of BookX?")
    assert result.value == "Brussels"
    assert len(result.hops) == 3


def test_stop_with_signal_left_continues():
    # valor intermediário do MESMO tipo do final não pode parar cedo (padrão q22)
    triples = {
        "f0": ("Categories", "author", "Aristotle"),
        "f1": ("Aristotle", "child", "George Kohut"),
    }
    scene = _scene(triples)
    result = ch.resolve_chain(
        scene, 'What is the name of the child of the author of "Categories"?')
    assert result.value == "George Kohut"


def test_hidden_hop_followed_when_unique():
    # padrão q58: nenhum token da pergunta casa com as relações — segue fan-out 1
    triples = {
        "f0": ("Sasanian Empire", "founded by", "Walter Chrysler"),
        "f1": ("Walter Chrysler", "child", "Duke Charles"),
    }
    scene = _scene(triples)
    result = ch.resolve_chain(
        scene, "What is the political entity established from the successor of the Sasanian Empire?")
    assert result.value == "Duke Charles"


def test_overshoot_guard_stops_on_wh_match():
    # resposta é o país; o país tem slot de saída (capital) SEM sinal — não seguir
    triples = {
        "f0": ("jazz", "created in country", "Canada"),
        "f1": ("Canada", "capital", "Ottawa"),
    }
    scene = _scene(triples)
    result = ch.resolve_chain(scene, "From which country does jazz come from?")
    assert result.value == "Canada"                  # parou; não foi até Ottawa


def test_relation_paraphrase_head(  ):
    # padrão q82: pergunta diz "head of government", fato é "head of state" —
    # overlap parcial {head} ainda vence 'capital' (overlap zero)
    triples = {
        "f0": ("Club Nouveau", "created in country", "Soviet Union"),
        "f1": ("Soviet Union", "head of state", "Elizabeth II"),
        "f2": ("Soviet Union", "capital", "Russellville"),
    }
    scene = _scene(triples)
    result = ch.resolve_chain(
        scene, "To whom does the head of government of the country of origin of Club Nouveau report to?")
    assert result.value == "Elizabeth II"


# ---------- abstenção ----------

def test_no_anchor_abstains():
    scene = _scene(_BASE)
    result = ch.resolve_chain(scene, "Completely unrelated question?")
    assert result.value is None
    assert result.abstained_at == "anchor"


def test_ambiguous_fanout_abstains_without_client():
    triples = {
        "f0": ("Entity", "head of state", "A"),
        "f1": ("Entity", "head of government", "B"),
    }
    scene = _scene(triples)
    # 'head' empata nas duas relações; sem client -> abstém com hop registrado
    result = ch.resolve_chain(scene, "Who is the head of Entity?")
    assert result.value is None
    assert result.abstained_at == "hop0:ambiguous"


class _PickFirst:
    name = "pick-first"

    def complete(self, system, user):
        return "0"


def test_ambiguous_fanout_resolved_by_menu_client():
    triples = {
        "f0": ("Entity", "head of state", "A"),
        "f1": ("Entity", "head of government", "B"),
    }
    scene = _scene(triples)
    result = ch.resolve_chain(scene, "Who is the head of Entity?", client=_PickFirst())
    assert result.value in ("A", "B")                # decidido pelo menu, não abstém
    assert result.hops[0].decided_by == "menu"


# ---------- dado real: extração de template perfeita (teto) ----------

def test_real_zero_llm_accuracy_floor():
    if not _MH_PATH.exists():
        print("  (skip: sem conflict_mh_6k.json)")
        return
    raw = json.loads(_MH_PATH.read_text())
    facts = mt.parse_context(raw["context"])
    triples = {f"f{f.idx}": (f.subject, f.relation, f.obj) for f in facts if f.relation}
    units = [MemoryUnit(id=f"f{f.idx}", text=f.text, ts=f.idx) for f in facts if f.relation]
    scene = Scene.from_triples(units, triples)

    gold_ok = silent_wrong = abstain = 0
    for question, answers in zip(raw["questions"], raw["answers"]):
        gold_chain = mt.derive_gold_chain(facts, question, answers[0] if answers else "")
        if gold_chain is None:
            continue                                  # exclusões pré-registradas
        result = ch.resolve_chain(scene, question)
        if result.value is None:
            abstain += 1
        elif result.value.lower() == answers[0].lower():
            gold_ok += 1
        else:
            silent_wrong += 1
    total = gold_ok + silent_wrong + abstain
    assert total == 96
    print(f"  (zero-LLM sobre templates: {gold_ok}/96 corretas, "
          f"{abstain} abstenções, {silent_wrong} erros)")
    # piso congelado: 95/96 medido (único erro = q62, label corrompido do
    # dataset — pergunta pede 'position', gold é uma pessoa); regressão quebra aqui
    assert gold_ok >= 93, f"acurácia zero-LLM caiu: {gold_ok}/96"
    assert silent_wrong <= 2, f"erros silenciosos demais: {silent_wrong}"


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
