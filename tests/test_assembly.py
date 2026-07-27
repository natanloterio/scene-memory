"""Tests: build_scene — a cena pública, com reparo e com o núcleo preservado.

`obj` é o valor ENRIQUECIDO (o que o matcher lexical vê) e `display` é o núcleo
que o extrator copiou. Sem a distinção, um consumidor só tem
"lisboa; eu moro em lisboa e trabalho como engenheiro" para mostrar na tela.

Run with `python3 tests/test_assembly.py` or pytest.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory import Scene, build_scene
from scene_memory.scene.value_repair import repair_triples
from scene_memory.types import MemoryUnit

_TEXTO = "i converted my guest room into a home office last month"


def _unidade(texto=_TEXTO, id_unidade="u0", ts=0):
    return MemoryUnit(id=id_unidade, text=texto, ts=ts)


def test_valor_enriquecido_e_nucleo_convivem():
    """O reparo anexa a oração de origem ao valor; o núcleo tem de sobreviver."""
    unidade = _unidade()
    cena = build_scene([unidade], {"u0": [("user", "room converted into", "home office")]})
    valor = next(iter(cena.slots.values())).current

    assert valor.display == "home office"
    assert valor.obj.startswith("home office")
    assert len(valor.obj) > len(valor.display)      # houve enriquecimento


def test_obj_e_identico_ao_caminho_antigo():
    """build_scene não pode mudar o que o matcher vê — só acrescentar o núcleo."""
    unidade = _unidade()
    triplas = {"u0": [("user", "room converted into", "home office")]}

    nova = build_scene([unidade], triplas)
    velha = Scene.from_multi([unidade], repair_triples([unidade], triplas))
    assert ({k: [v.obj for v in s.values] for k, s in nova.slots.items()}
            == {k: [v.obj for v in s.values] for k, s in velha.slots.items()})


def test_nucleo_com_separador_na_extracao_nao_e_truncado():
    """0.56% dos objetos já saem da extração com '; ' dentro. O pareamento é
    posicional, não por recorte do separador — cortar truncaria valor legítimo."""
    obj = "vianne and isabelle; how they coped with the war"
    unidade = _unidade("the characters, vianne and isabelle; how they coped with the war")
    cena = build_scene([unidade], {"u0": [("user", "liked", obj)]})

    assert next(iter(cena.slots.values())).current.display == obj


def test_display_cai_para_obj_sem_reparo():
    """Scene.from_multi continua sendo o construtor cru: lá não há núcleo a
    guardar, e display não pode devolver string vazia."""
    unidade = _unidade()
    cena = Scene.from_multi([unidade], {"u0": [("user", "likes", "coffee")]})
    valor = next(iter(cena.slots.values())).current

    assert valor.core == ""
    assert valor.display == "coffee"


def test_nao_muta_as_triplas_do_chamador():
    """O dicionário do chamador é o cache de extração em disco, em muitos casos."""
    unidade = _unidade()
    triplas = {"u0": [("user", "room converted into", "home office")]}
    antes = {chave: list(valor) for chave, valor in triplas.items()}

    build_scene([unidade], triplas)
    assert triplas == antes


if __name__ == "__main__":
    for nome, funcao in sorted(dict(globals()).items()):
        if nome.startswith("test_"):
            funcao()
            print(f"ok {nome}")
    print("todos passaram")
