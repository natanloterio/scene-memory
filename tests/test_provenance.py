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


# Task 3: SYSTEM_CITED e o parser da citação
from scene_memory.scene.answer import SYSTEM, SYSTEM_CITED, split_citation


def test_SYSTEM_esta_congelado():
    """A constante que 24 sondas importam direto.

    `results/extractor_experiment/sonda_e2e_canonica.py` reproduz o placar de
    477/500 contra a Mastra lendo com ESTE prompt. Três dos seis indicadores
    estão exatamente no alvo — KU 76, user 68, temporal 128 —, margem zero.
    Editar o SYSTEM no lugar moveria o placar sem ninguém perceber. Este teste
    é o alarme: SYSTEM_CITED tem de ser ADITIVO.
    """
    import hashlib
    assert hashlib.sha256(SYSTEM.encode()).hexdigest() == (
        "30da960d9a211c7a0cacabf99a1284a896c6c370ca0d1e673c2c8cea65a96c44")


def test_system_cited_deriva_do_system_por_replace():
    """Mesmo mecanismo do SYSTEM_ENUMERATE: troca a última frase, não empilha
    um prompt novo por cima."""
    assert SYSTEM_CITED != SYSTEM
    assert "Used:" in SYSTEM_CITED
    assert SYSTEM_CITED.startswith(SYSTEM.split("Answer with ONLY")[0])


def test_system_cited_nao_usa_a_palavra_Facts_como_marcador():
    """O prompt do leitor já começa com 'Facts:'. Reusar a palavra faria o
    marcador de saída colidir com o cabeçalho de entrada."""
    assert "Facts:" not in SYSTEM_CITED


def test_split_citation_bem_formada():
    texto, indices = split_citation("porto\nUsed: 3, 7")
    assert texto == "porto"
    assert indices == (3, 7)


def test_split_citation_tolera_espaco_e_caixa():
    assert split_citation("porto\nused:  3 ,7  ")[1] == (3, 7)
    assert split_citation("porto\nUSED: 1")[1] == (1,)


def test_split_citation_ausente_preserva_o_texto_inteiro():
    texto, indices = split_citation("porto e lisboa")
    assert texto == "porto e lisboa"
    assert indices == ()


def test_split_citation_malformada_preserva_o_texto_inteiro():
    """Errar para o lado de NÃO mutilar a resposta."""
    texto, indices = split_citation("porto\nUsed: as duas primeiras")
    assert texto == "porto\nUsed: as duas primeiras"
    assert indices == ()


def test_split_citation_ignora_marcador_que_nao_e_a_ultima_linha():
    texto, indices = split_citation("Used: 1\nporto")
    assert texto == "Used: 1\nporto"
    assert indices == ()


# Task 4: O verificador
from scene_memory.scene.answer import Alerta, FatoCitado, resolve_citations


def test_resolve_citacao_valida():
    linhas = scene_rows(_cena_de_exemplo())
    fatos, alertas = resolve_citations((3,), linhas, "r$ 2.000")
    assert len(fatos) == 1
    assert fatos[0].indice == 3
    assert fatos[0].valor == "r$ 2.000"
    assert fatos[0].corrente is True
    assert alertas == ()


def test_valor_superado_levanta_alerta_e_MANTEM_o_fato():
    """A checagem que motivou o desenho inteiro: o leitor citou um valor que
    a cena já supersedeu. É o caso do total de 2.110.000 no Mercúrio."""
    linhas = scene_rows(_cena_de_exemplo())
    fatos, alertas = resolve_citations((1,), linhas, "r$ 1.000")
    assert len(fatos) == 1 and fatos[0].corrente is False
    assert [a.codigo for a in alertas] == ["valor_superado"]
    assert "r$ 2.000" in alertas[0].detalhe        # aponta o corrente


def test_indice_inexistente_e_descartado():
    linhas = scene_rows(_cena_de_exemplo())
    fatos, alertas = resolve_citations((47,), linhas, "seja o que for")
    assert fatos == ()
    assert [a.codigo for a in alertas] == ["indice_invalido"]


def test_sem_citacao_levanta_alerta():
    linhas = scene_rows(_cena_de_exemplo())
    fatos, alertas = resolve_citations((), linhas, "porto")
    assert fatos == ()
    assert [a.codigo for a in alertas] == ["sem_citacao"]


def test_indices_repetidos_sao_deduplicados_preservando_ordem():
    linhas = scene_rows(_cena_de_exemplo())
    fatos, _ = resolve_citations((3, 1, 3), linhas, "r$ 2.000 e r$ 1.000")
    assert [f.indice for f in fatos] == [3, 1]


def test_valor_ausente_no_texto_e_informativo_nao_erro():
    """Paráfrase legítima não contém o valor cru. Informa, não acusa."""
    linhas = scene_rows(_cena_de_exemplo())
    _, alertas = resolve_citations((2,), linhas, "Ele é um especialista em programação.")
    assert [a.codigo for a in alertas] == ["valor_ausente_no_texto"]


# Task 5: `answer()` passa a citar — a fiação


def test_answer_preenche_a_proveniencia():
    cena = _cena_de_exemplo()
    leitor = _LeitorFixo("r$ 2.000\nUsed: 3")
    saida = SceneMemory.for_scene(cena, leitor).answer("quanto?")
    assert saida == "r$ 2.000"                  # a citação NÃO vaza no texto
    assert [f.indice for f in saida.fatos] == [3]
    assert saida.fatos[0].corrente is True
    assert saida.alertas == ()


def test_answer_acusa_valor_superado_do_caso_mercurio():
    """O caso real: o leitor soma usando o orçamento inicial SUPERADO."""
    cena = _cena_de_exemplo()
    leitor = _LeitorFixo("r$ 1.000\nUsed: 1")
    saida = SceneMemory.for_scene(cena, leitor).answer("qual o orçamento?")
    assert saida == "r$ 1.000"
    assert [a.codigo for a in saida.alertas] == ["valor_superado"]


def test_answer_sem_citacao_preserva_texto_e_avisa():
    cena = _cena_de_exemplo()
    saida = SceneMemory.for_scene(cena, _LeitorFixo("sei lá")).answer("quanto?")
    assert saida == "sei lá"
    assert [a.codigo for a in saida.alertas] == ["sem_citacao"]
