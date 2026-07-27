"""Tests: bancada de replay offline (eval/bancada_replay.py).

Cobre as partes puras — transformação de cena e classificação de caminho do
matcher. O replay do seletor e a reconstrução das cenas dependem de Ollama e do
cache das 422, e ficam fora daqui de propósito.

Run with `python3 tests/test_bancada_replay.py` or pytest.
"""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "eval"))

from bancada_replay import (Efeito, Escolha, caminho_match,  # noqa: E402
                            cena_transformada, resposta_da_escolha)
from scene_memory.scene.scene import Scene, Slot, SlotValue  # noqa: E402
from scene_memory.types import MemoryUnit  # noqa: E402


def _cena_de_um_slot(chave="ana|mora em", obj="Lisboa"):
    unidade = MemoryUnit(id="u0", text="ana mora em Lisboa", ts=0)
    scene = Scene()
    scene.slots[chave] = Slot(subject="ana", relation="mora em", key=chave,
                              values=[SlotValue(obj=obj, unit=unidade)])
    return scene


def test_cena_transformada_nao_muta_a_original():
    """Candidatos concorrentes têm de partir do mesmo estado — mutação aqui
    contaminaria a medição do candidato seguinte."""
    original = _cena_de_um_slot(obj="Lisboa")
    nova = cena_transformada(original, lambda subject, relation, obj: f"{obj} em Portugal")

    assert original.slots["ana|mora em"].values[0].obj == "Lisboa"
    assert nova.slots["ana|mora em"].values[0].obj == "Lisboa em Portugal"
    assert nova is not original


def test_cena_transformada_preserva_chaves_de_slot():
    """A bancada só modela a família 'corrige o valor dentro do slot': se as
    chaves mudassem, a escolha replayed do seletor deixaria de fazer sentido."""
    original = _cena_de_um_slot()
    nova = cena_transformada(original, lambda subject, relation, obj: obj.upper())

    assert list(nova.slots) == list(original.slots)


def test_resposta_da_escolha_recusa_slot_que_sumiu():
    """Falha alto: medir com o slot ausente devolveria número silenciosamente
    errado, que é o modo de falha que a bancada existe para evitar."""
    scene = _cena_de_um_slot()
    escolha = Escolha(id_questao="q1", slot_key="ana|trabalha em",
                      none_explicito=False, n_slots=1)
    try:
        resposta_da_escolha(scene, escolha, "onde ana mora?")
    except KeyError as erro:
        assert "sumiu da cena" in str(erro)
    else:
        raise AssertionError("esperava KeyError para slot inexistente")


def test_resposta_da_escolha_abstem_so_no_none_explicito():
    """-1 explícito é abstenção sob strict; falha de parse cai no resolvedor
    heurístico. Confundir os dois inventa abstenções que o pipeline não faz."""
    scene = _cena_de_um_slot()
    abstencao = Escolha(id_questao="q1", slot_key=None, none_explicito=True, n_slots=1)
    parse_falhou = Escolha(id_questao="q2", slot_key=None, none_explicito=False, n_slots=1)

    assert resposta_da_escolha(scene, abstencao, "onde ana mora?") is None
    assert resposta_da_escolha(scene, parse_falhou, "onde ana mora?") is not None


def test_caminho_match_separa_pred_em_gold():
    """A cláusula pred⊆gold credita respostas incompletas: quem some quando o
    valor do slot fica mais completo é ela, não o mecanismo regredindo."""
    assert caminho_match("$75", "$0.75") == "pred_em_gold"
    assert caminho_match("nada a ver", "$0.75") == "nenhum"


def test_efeito_net_e_ganhos_menos_perdas():
    efeito = Efeito(ganhos=["a", "b", "c"], perdas=["d"])
    assert efeito.net == 2


if __name__ == "__main__":
    for nome, funcao in sorted(dict(globals()).items()):
        if nome.startswith("test_"):
            funcao()
            print(f"ok {nome}")
    print("todos passaram")
