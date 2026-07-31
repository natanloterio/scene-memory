"""Tests: a superfície pública de leitura é UMA só — `SceneMemory.answer`.

Havia três caminhos de leitura, todos públicos, e eles não faziam a mesma coisa:

  SceneMemory.ask()      resolvia UM slot e devolvia o valor dele;
  FactStore.recall()     rankeava e cortava num orçamento, sem modelo nenhum;
  answer_from_scene()    renderizava a cena inteira e perguntava ao modelo
                         (virou o corpo de `SceneMemory.answer`).

Quem chamasse a biblioteca escolhia um dos três sem ter como saber que o
primeiro não responde nada que atravesse dois fatos (está no docstring dele, não
na assinatura) e que o segundo não usa modelo. Os números da pesquisa são todos
do terceiro — `eval/` só chama esse — então a API oferecia dois caminhos que
ninguém mediu.

Os dois viraram privados. Continuam existindo e continuam testados; o que muda é
que não são mais oferta da biblioteca.

Run with `python3 tests/test_api_publica.py` or pytest.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import scene_memory
from scene_memory.facts import FactStore
from scene_memory.memory import SceneMemory


def test_existe_UM_jeito_de_ler_e_e_um_metodo_da_memoria():
    """`SceneMemory.answer`, e mais nada.

    Havia um método e uma função fazendo a mesma coisa — `answer` delegava a
    `answer_from_scene` — o que é duas portas para o mesmo quarto. A função foi
    absorvida. Quem tem cena, portão e cliente é a memória; quem tem só uma cena
    pronta (o eval) entra por `for_scene`.
    """
    import scene_memory.scene.answer as modulo
    assert callable(SceneMemory.answer)
    assert not hasattr(modulo, "answer_from_scene"), (
        "answer_from_scene voltou — o prompt do leitor tem de existir num "
        "lugar só, porque é dele que sai todo número medido")


def test_cena_pronta_le_pela_mesma_porta():
    """O eval monta cenas por outras rotas e precisa ler UMA delas. Sem este
    construtor ele reimplementaria o prompt do leitor, e duas cópias do prompt
    divergem em silêncio."""
    assert callable(SceneMemory.for_scene)


def test_a_scene_continua_sem_entrada_e_saida():
    """`Scene` é estrutura pura: o eval e o caminho multi-hop constroem em cima
    dela justamente por ela ser inerte. A leitura chama modelo, então mora na
    memória, não na cena."""
    assert not hasattr(scene_memory.Scene, "answer")


def test_os_dois_caminhos_antigos_nao_sao_mais_publicos():
    for classe, nome in ((SceneMemory, "ask"), (FactStore, "recall")):
        assert not hasattr(classe, nome), (
            f"{classe.__name__}.{nome}() voltou a ser público")
        assert hasattr(classe, f"_{nome}"), (
            f"{classe.__name__}._{nome}() sumiu — era para virar privado, "
            "não para ser apagado")


def test_recollection_sai_das_duas_listas_de_exportacao():
    """Era o tipo de retorno dos dois métodos privatizados, e havia DUAS
    classes com esse nome — `memory.Recollection` e `facts.Recollection` —
    exportadas dos dois lugares. Um `from scene_memory import Recollection`
    trazia uma delas por acidente de import."""
    import scene_memory.facts as facts
    assert "Recollection" not in scene_memory.__all__
    assert "Recollection" not in facts.__all__


if __name__ == "__main__":
    for nome, funcao in sorted(dict(globals()).items()):
        if nome.startswith("test_"):
            funcao()
            print(f"ok {nome}")
    print("todos passaram")
