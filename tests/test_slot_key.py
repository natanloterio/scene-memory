"""Tests: chave de slot quando a relação inteira é função-palavra.

A lista de stopwords do canon reduz "the name of the current head of X" a
"current head" — mas `name`, `who` e `current` estão nela, então uma relação que
seja SÓ isso reduzia a nada e a chave virava `sujeito|`. Fatos sem relação
alguma entre si colidiam ali, cada um supersedendo o anterior.

Run with `python3 tests/test_slot_key.py` or pytest.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.scene import canon


def test_relacao_toda_stopword_preserva_identidade():
    """'name' é a relação de verdade num chat; sem isto a chave era 'user|'."""
    assert canon.slot_key("user", "name") == "user|name"
    assert canon.slot_key("user", "who") == "user|who"
    assert canon.slot_key("user", "current") == "user|current"


def test_fatos_sem_relacao_entre_si_nao_colidem():
    """Nome, profissão e cidade caíam todos em 'user|' e se sobrescreviam."""
    chaves = {canon.slot_key("user", "name"),
              canon.slot_key("user", "who"),
              canon.slot_key("user", "current")}
    assert len(chaves) == 3


def test_reducao_segue_valendo_quando_sobra_conteudo():
    """O fallback é só para o caso em que NÃO sobra token: a redução que motivou
    a lista de stopwords continua acontecendo."""
    assert canon.slot_key("user", "the name of the current head") == "user|head"
    assert canon.slot_key("user", "is the residence of") == "user|residence"


def test_relacao_vazia_continua_vazia():
    """Sem relação nenhuma não há identidade a preservar — e não pode explodir."""
    assert canon.slot_key("user", "") == "user|"
    assert canon.slot_key("user", "   ") == "user|"


if __name__ == "__main__":
    for nome, funcao in sorted(dict(globals()).items()):
        if nome.startswith("test_"):
            funcao()
            print(f"ok {nome}")
    print("todos passaram")
