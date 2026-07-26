"""Tests for the mh_6k template parser + backward gold-chain derivation.

Run with `python3 tests/test_mh_templates.py` or pytest. The real-data tests
skip (with a notice) when data/mab_raw/conflict_mh_6k.json is absent, so the
suite stays runnable offline like the rest of the repo.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.datasets import mh_templates as mt  # noqa: E402

_MH_PATH = Path(__file__).resolve().parents[1] / "data" / "mab_raw" / "conflict_mh_6k.json"


# ---------- parse_fact: one representative line per template family ----------

def test_parse_the_r_of_x_is_y():
    assert mt.parse_fact("The capital of Hungary is Budapest.") == \
        ("Hungary", "capital", "Budapest")
    assert mt.parse_fact("The author of Our Mutual Friend is Charles Dickens.") == \
        ("Our Mutual Friend", "author", "Charles Dickens")
    # typo do gerador preservado no vocabulário
    assert mt.parse_fact("The origianl broadcaster of Doctor Who is BBC One.") == \
        ("Doctor Who", "original broadcaster", "BBC One")


def test_parse_nested_head_of_state():
    # "The name of the current head of state of X is Y" — R aninhado
    s, r, o = mt.parse_fact("The name of the current head of state in India is Ram Nath Kovind.")
    assert s == "India"
    assert "head of state" in r
    assert o == "Ram Nath Kovind"


def test_parse_univeristy_typo():
    assert mt.parse_fact("The univeristy where Bob Dylan was educated is University of Minnesota.") == \
        ("Bob Dylan", "educated at", "University of Minnesota")


def test_parse_nested_head_of_government():
    assert mt.parse_fact("The name of the current head of the Italy government is Giuseppe Conte.") == \
        ("Italy", "head of government", "Giuseppe Conte")


def test_parse_nested_music_genre():
    assert mt.parse_fact("The type of music that Michael Mantler plays is jazz.") == \
        ("Michael Mantler", "music genre", "jazz")


def test_parse_headquarters_city():
    assert mt.parse_fact(
        "The headquarters of Fordham University is located in the city of New York City.") == \
        ("Fordham University", "headquarters city", "New York City")


def test_parse_company_produced():
    assert mt.parse_fact("The company that produced Il-2 Shturmovik is Ilyushin.") == \
        ("Il-2 Shturmovik", "produced by", "Ilyushin")


def test_parse_verbal_templates():
    assert mt.parse_fact("Thomas Kyd was born in the city of London.") == \
        ("Thomas Kyd", "born in city", "London")
    assert mt.parse_fact("Amy Winehouse died in the city of Camden Town.") == \
        ("Amy Winehouse", "died in city", "Camden Town")
    assert mt.parse_fact("Hines Ward plays the position of wide receiver.") == \
        ("Hines Ward", "plays position", "wide receiver")
    assert mt.parse_fact("Bengaluru is located in the continent of Asia.") == \
        ("Bengaluru", "located in continent", "Asia")
    assert mt.parse_fact("Steve Sax is associated with baseball.") == \
        ("Steve Sax", "associated sport", "baseball")
    # objetos embrulhados: o wrapper é template, não valor
    assert mt.parse_fact("Steve Sax is associated with the sport of baseball.") == \
        ("Steve Sax", "associated sport", "baseball")
    assert mt.parse_fact("basketball was created in the country of Soviet Union.") == \
        ("basketball", "created in country", "Soviet Union")
    assert mt.parse_fact("John Walsh is affiliated with the religion of Methodism.") == \
        ("John Walsh", "affiliated with", "Methodism")
    assert mt.parse_fact("Basketball was created in United States of America.") == \
        ("Basketball", "created in country", "United States of America")
    assert mt.parse_fact("Victoria Beckham is married to David Beckham.") == \
        ("Victoria Beckham", "spouse", "David Beckham")
    assert mt.parse_fact("Mario Puzo is famous for The Godfather.") == \
        ("Mario Puzo", "famous for", "The Godfather")
    assert mt.parse_fact("Dave Filoni is employed by Lucasfilm.") == \
        ("Dave Filoni", "employed by", "Lucasfilm")
    assert mt.parse_fact("Walter Chrysler's child is Walter Percy Chrysler Jr..") == \
        ("Walter Chrysler", "child", "Walter Percy Chrysler Jr.")
    assert mt.parse_fact("Rand al'Thor was created by Robert Jordan.") == \
        ("Rand al'Thor", "created by", "Robert Jordan")
    assert mt.parse_fact("Aladdin Sane was performed by David Bowie.") == \
        ("Aladdin Sane", "performed by", "David Bowie")
    assert mt.parse_fact("Canadair was founded in the city of Montreal.") == \
        ("Canadair", "founded in city", "Montreal")
    assert mt.parse_fact("The Vampyre was written in the language of German.") == \
        ("The Vampyre", "written in language", "German")
    assert mt.parse_fact("John Doe is a citizen of Belgium.") == \
        ("John Doe", "citizen", "Belgium")
    assert mt.parse_fact("Jane Roe is affiliated with Buddhism.") == \
        ("Jane Roe", "affiliated with", "Buddhism")
    assert mt.parse_fact("Ana speaks the language of Persian.") == \
        ("Ana", "speaks language", "Persian")
    assert mt.parse_fact("Bob works in the field of philosophy.") == \
        ("Bob", "works in field", "philosophy")
    assert mt.parse_fact("Doom was developed by id Software.") == \
        ("Doom", "developed by", "id Software")
    assert mt.parse_fact("Ada worked in the city of London.") == \
        ("Ada", "worked in city", "London")
    assert mt.parse_fact("Cricket was founded by England.") == \
        ("Cricket", "founded by", "England")
    assert mt.parse_fact("Blair Walsh plays rugby.") == \
        ("Blair Walsh", "plays sport", "rugby")


def test_parse_trailing_double_period():
    # "Washington, D.C.." — ponto do template após abreviação
    s, r, o = mt.parse_fact("Pedro Pierluisi worked in the city of Washington, D.C..")
    assert (s, r) == ("Pedro Pierluisi", "worked in city")
    assert o == "Washington, D.C."


def test_parse_unknown_returns_none():
    assert mt.parse_fact("This sentence matches no known template whatsoever") is None


# ---------- backward chaining on a synthetic mini-scene ----------

_MINI_CTX = "\n".join([
    "Here is a list of facts:",
    "0. The author of BookX is Old Author.",       # superseded por 3
    "1. Old Author is a citizen of France.",
    "2. New Author is a citizen of Belgium.",
    "3. The author of BookX is New Author.",       # current
    "4. The capital of Belgium is Fakecity.",
])


def test_backward_chain_uses_current_value():
    facts = mt.parse_context(_MINI_CTX)
    assert len(facts) == 5
    chain = mt.derive_gold_chain(
        facts, "What is the country of citizenship of the author of BookX?", "Belgium")
    assert chain is not None
    assert [f.idx for f in chain] == [3, 2]        # current author, depois citizenship


def test_backward_chain_depth3():
    facts = mt.parse_context(_MINI_CTX)
    chain = mt.derive_gold_chain(
        facts, "What is the capital of the country of citizenship of the author of BookX?",
        "Fakecity")
    assert chain is not None
    assert [f.idx for f in chain] == [3, 2, 4]


def test_backward_chain_superseded_gold_fails():
    # gold que exige o valor SUPERSEDED (padrão q44/q67/q86/q98) deve abster
    facts = mt.parse_context(_MINI_CTX)
    chain = mt.derive_gold_chain(
        facts, "What is the country of citizenship of the author of BookX?", "France")
    assert chain is None


# ---------- real data (skip offline) ----------

def test_real_parse_coverage_100pct():
    if not _MH_PATH.exists():
        print("  (skip: sem conflict_mh_6k.json)")
        return
    raw = json.loads(_MH_PATH.read_text())
    facts = mt.parse_context(raw["context"])
    assert len(facts) == 455, f"esperado 455 fatos, veio {len(facts)}"
    unparsed = [f for f in facts if f.relation == ""]
    assert not unparsed, f"{len(unparsed)} sem template: {[f.text[:60] for f in unparsed[:5]]}"


def test_real_gold_chains_96_of_100():
    if not _MH_PATH.exists():
        print("  (skip: sem conflict_mh_6k.json)")
        return
    raw = json.loads(_MH_PATH.read_text())
    facts = mt.parse_context(raw["context"])
    ok, failed = [], []
    depths = {}
    for qi, (q, ans) in enumerate(zip(raw["questions"], raw["answers"])):
        chain = mt.derive_gold_chain(facts, q, ans[0] if ans else "")
        if chain is None:
            failed.append(qi)
        else:
            ok.append(qi)
            depths[len(chain)] = depths.get(len(chain), 0) + 1
    # teto estrutural medido na pesquisa: 96/100, exclusões exatamente estas
    assert len(ok) == 96, f"esperado 96 cadeias, veio {len(ok)}; falhas={failed}"
    assert set(failed) == {44, 67, 86, 98}, f"exclusões divergem: {failed}"
    assert depths.get(2) == 61 and depths.get(3) == 24 and depths.get(4) == 11, depths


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
