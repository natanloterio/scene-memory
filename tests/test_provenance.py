"""Proveniência da leitura — a numeração, a citação e o verificador."""
from scene_memory.scene.answer import render_scene, scene_rows
from scene_memory.scene.scene import Scene
from scene_memory.types import MemoryUnit


def _cena_de_exemplo() -> Scene:
    """Dois slots, um deles com supersessão — o caso que interessa."""
    units = [MemoryUnit(id="t1", text="", ts=1),
             MemoryUnit(id="t2", text="", ts=2)]
    return Scene.from_multi(units, {
        "t1": [("projeto", "orçamento inicial", "r$ 1.000"),
               ("rafael", "cargo", "engenheiro")],
        "t2": [("projeto", "orçamento inicial", "r$ 2.000")]})


def test_render_scene_permanece_byte_identica():
    """Teste-ouro: `render_scene` é peça compartilhada com o caminho medido."""
    esperado = (
        "1. projeto orçamento inicial: r$ 1.000\n"
        "2. rafael cargo: engenheiro\n"
        "3. projeto orçamento inicial: r$ 2.000")
    assert render_scene(_cena_de_exemplo()) == esperado


def test_scene_rows_alinha_com_as_linhas_do_prompt():
    """O índice de cada registro é a linha que o modelo vê. Se desalinhar,
    a citação aponta para o fato errado — o defeito silencioso pior."""
    cena = _cena_de_exemplo()
    linhas = render_scene(cena).splitlines()
    registros = scene_rows(cena)
    assert len(registros) == len(linhas) == 3
    for registro, linha in zip(registros, linhas):
        assert linha.startswith(f"{registro.index}. ")
        assert linha == f"{registro.index}. {registro.subject} {registro.relation}: {registro.obj}"


def test_scene_rows_marca_o_corrente():
    """`corrente` sai de Slot.current por identidade, não por heurística."""
    registros = scene_rows(_cena_de_exemplo())
    orcamento = [r for r in registros if r.relation == "orçamento inicial"]
    assert [r.obj for r in orcamento] == ["r$ 1.000", "r$ 2.000"]
    assert [r.current for r in orcamento] == [False, True]
    assert all(r.current for r in registros if r.relation == "cargo")


def test_scene_rows_respeita_o_portao_do_assistente():
    units = [MemoryUnit(id="t1", text="", ts=1)]
    cena = Scene.from_multi(units, {
        "t1": [("user", "cidade", "lisboa"), ("assistant", "sugeriu", "porto")]})
    assert any(r.subject == "assistant" for r in scene_rows(cena))
    assert not any(r.subject == "assistant"
                   for r in scene_rows(cena, include_assistant=False))
