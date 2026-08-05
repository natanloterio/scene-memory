"""Proveniência da leitura — a numeração, a citação e o verificador."""
import json

from scene_memory import Resposta, SceneMemory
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


class _LeitorFixo:
    """Cliente de leitura que devolve sempre a mesma coisa."""
    def __init__(self, saida): self.saida = saida
    def complete(self, system, user): return self.saida


def test_resposta_e_uma_string_de_verdade():
    """O eval compara, mede e serializa a resposta como string. Se qualquer
    uma dessas operações mudar, o tipo novo custou edição de call site —
    que é exatamente o que este desenho se propôs a evitar."""
    r = Resposta("porto")
    assert r == "porto"
    assert len(r) == 5
    assert json.dumps({"ans": r}) == '{"ans": "porto"}'
    assert isinstance(r, str)
    assert r.upper() == "PORTO"


def test_resposta_carrega_proveniencia():
    r = Resposta("porto", fatos=("f",), alertas=("a",))
    assert r.fatos == ("f",)
    assert r.alertas == ("a",)


def test_operacao_de_string_DESCARTA_a_proveniencia():
    """A armadilha do subclasse de `str`, documentada como teste para não
    virar surpresa: quem precisa da proveniência guarda o objeto ANTES de
    mexer no texto."""
    r = Resposta("  porto  ", fatos=("f",))
    limpo = r.strip()
    assert limpo == "porto"
    assert type(limpo) is str
    assert not hasattr(limpo, "fatos")


def test_answer_devolve_Resposta_sem_mudar_o_texto():
    cena = _cena_de_exemplo()
    saida = SceneMemory.for_scene(cena, _LeitorFixo("r$ 2.000")).answer("quanto?")
    assert saida == "r$ 2.000"
    assert isinstance(saida, Resposta)
    assert saida.fatos == ()          # ainda sem citação, esta é a Task 5
