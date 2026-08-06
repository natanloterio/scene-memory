"""Tests: SceneMemory — entra texto, a cena se atualiza.

Sem rede: o cliente é um dublê que devolve triplas em JSON, no formato que o
extrator já espera, e que ACUSA se for chamado quando não deveria.

Run with `python3 tests/test_scene_memory.py` or pytest.
"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory import SceneMemory


class _ClienteDeTriplas:
    """Devolve as triplas combinadas por trecho do texto; conta as chamadas."""
    model = "stub"
    seed = 42
    num_predict = 256

    def __init__(self, por_trecho=None):
        self._por_trecho = por_trecho or {}
        self.chamadas = 0

    def complete(self, system, user):
        self.chamadas += 1
        for trecho, triplas in self._por_trecho.items():
            if trecho in user:
                return "\n".join(json.dumps({"s": s, "r": r, "o": o}) for s, r, o in triplas)
        return ""


class _ClienteQueAcusa:
    """Qualquer chamada é falha do teste."""
    model = "stub"
    seed = 42
    num_predict = 256

    def complete(self, system, user):
        raise AssertionError("o modelo não devia ter sido chamado neste turno")


def _memoria(cliente):
    return SceneMemory(Path(tempfile.mkdtemp()), cliente)


def test_texto_entra_e_a_cena_se_atualiza():
    """O ciclo que a biblioteca passou a oferecer: nada de MemoryUnit ou cache_key."""
    cliente = _ClienteDeTriplas({"lisboa": [("user", "residence", "lisboa")]})
    memoria = _memoria(cliente)

    turno = memoria.remember("eu moro em lisboa")
    assert turno.facts == (("user", "residence", "lisboa"),)
    assert memoria.scene.slots["user|residence"].current.display == "lisboa"


def test_turno_seguinte_supersede_em_vez_de_criar_slot():
    """A ancoragem de rótulos é o mecanismo do v4 — e depende de os turnos
    compartilharem UMA chave de cache, não uma por turno."""
    cliente = _ClienteDeTriplas({"lisboa": [("user", "residence", "lisboa")],
                                 "porto": [("user", "residence", "porto")]})
    memoria = _memoria(cliente)
    memoria.remember("eu moro em lisboa")
    memoria.remember("me mudei para porto")

    slot = memoria.scene.slots["user|residence"]
    assert slot.current.display == "porto"
    assert [valor.display for valor in slot.superseded] == ["lisboa"]


def test_pergunta_nao_escreve_e_nem_chama_o_modelo():
    """Ingerir pergunta faz o extrator inventar fato; aqui ela nem chega lá."""
    memoria = _memoria(_ClienteQueAcusa())
    turno = memoria.remember("como que eu me chamo?", arbitrate=False)

    assert turno.wrote_nothing
    assert memoria.scene.slots == {}


def test_extracao_so_roda_para_o_turno_novo():
    """Cache incremental: re-extrair a conversa inteira a cada turno seria
    quadrático, e devolver o cache velho inteiro (o comportamento antigo)
    congelaria a memória no primeiro turno."""
    cliente = _ClienteDeTriplas({"lisboa": [("user", "residence", "lisboa")],
                                 "gato": [("user", "pet", "bigode")]})
    memoria = _memoria(cliente)
    memoria.remember("eu moro em lisboa")
    apos_primeiro = cliente.chamadas
    memoria.remember("meu gato se chama bigode")

    # uma extração por passada do protocolo (2), só do turno novo — se o
    # primeiro fosse re-extraído seriam 4
    assert cliente.chamadas - apos_primeiro == 2
    assert set(memoria.scene.slots) == {"user|residence", "user|pet"}


def test_answer_com_cena_vazia_ainda_consulta_o_modelo():
    """O que o leitor faz com a lista de fatos EM BRANCO é a abstenção, e ela é
    medida. Um atalho aqui ("sem slots, devolve '' sem gastar chamada") mudaria
    calado todo número publicado — foi tentado e quebrou três testes do eval."""
    class _Eco:
        model, seed, num_predict = "stub", 42, 256

        def __init__(self):
            self.vistos = []

        def complete(self, system, user):
            self.vistos.append(user)
            return "não sei"

    cliente = _Eco()
    assert _memoria(cliente).answer("onde eu moro?") == "não sei"
    assert cliente.vistos and "Facts:" in cliente.vistos[0]


def test_answer_valida_pergunta_vazia():
    try:
        _memoria(_ClienteQueAcusa()).answer("   ")
    except ValueError as erro:
        assert "empty question" in str(erro)
    else:
        raise AssertionError("esperava ValueError para pergunta vazia")


def test_ask_abstem_com_cena_vazia():
    """Primeiro turno de qualquer conversa passa por aqui: nem erro, nem chamada."""
    recordacao = _memoria(_ClienteQueAcusa())._ask("onde eu moro?")
    assert recordacao.abstained is True
    assert recordacao.value is None


def test_valida_entradas_na_fronteira():
    memoria = _memoria(_ClienteQueAcusa())
    for vazio in ("", "   "):
        try:
            memoria.remember(vazio)
        except ValueError as erro:
            assert "empty turn" in str(erro)
        else:
            raise AssertionError("esperava ValueError para turno vazio")
    try:
        memoria.remember("oi", speaker="sistema")
    except ValueError as erro:
        assert "speaker" in str(erro)
    else:
        raise AssertionError("esperava ValueError para speaker inválido")
    try:
        memoria._ask("  ")
    except ValueError as erro:
        assert "empty question" in str(erro)
    else:
        raise AssertionError("esperava ValueError para pergunta vazia")


def test_precisa_de_cliente():
    try:
        SceneMemory(Path(tempfile.mkdtemp()), None)
    except ValueError as erro:
        assert "extraction client" in str(erro)
    else:
        raise AssertionError("esperava ValueError sem cliente")


def test_estado_e_substituido_nao_mutado():
    """Erro no meio de um turno não pode deixar a memória pela metade."""
    cliente = _ClienteDeTriplas({"lisboa": [("user", "residence", "lisboa")]})
    memoria = _memoria(cliente)
    memoria.remember("eu moro em lisboa")
    cena_antiga = memoria.scene
    turnos_antigos = memoria.turns

    memoria.remember("eu moro em lisboa de novo")
    assert memoria.scene is not cena_antiga
    assert turnos_antigos == memoria.turns[:1]


class _ClientePorFalante:
    """Devolve triplas diferentes conforme o prompt de sistema (v4 vs a1)."""
    model = "stub"
    seed = 42
    num_predict = 256

    def __init__(self):
        self.versoes_vistas = []

    def complete(self, system, user):
        de_assistente = "assistant" in system.lower()
        self.versoes_vistas.append("a1" if de_assistente else "v4")
        sujeito, relacao, objeto = (("assistant", "recommended", "um livro")
                                    if de_assistente
                                    else ("user", "residence", "lisboa"))
        return json.dumps({"s": sujeito, "r": relacao, "o": objeto})


def test_composicao_por_falante_entra_so_quando_a_pergunta_e_ao_assistente():
    """Espelha o _retrieve_scene: a extração mira fatos do USUÁRIO, e os do
    assistente entram por uma segunda extração unida à primeira, condicional à
    pergunta. Sem isso o SceneMemory rodaria outro write-side."""
    cliente = _ClientePorFalante()
    memoria = _memoria(cliente)
    memoria.remember("eu moro em lisboa")
    assert set(memoria.scene.slots) == {"user|residence"}

    memoria.answer("what did you recommend?")            # dirigida ao assistente
    assert "a1" in cliente.versoes_vistas


def test_pergunta_sobre_o_usuario_nao_paga_a_segunda_extracao():
    """A união é cara e dilui: render assistente em toda cena derrubou a
    acurácia das perguntas sobre o usuário (0.641 -> 0.590 medido)."""
    cliente = _ClientePorFalante()
    memoria = _memoria(cliente)
    memoria.remember("eu moro em lisboa")
    cliente.versoes_vistas.clear()

    memoria.answer("onde eu moro?")
    assert "a1" not in cliente.versoes_vistas


def test_portao_do_assistente_e_trocavel_para_outro_idioma():
    """O default é regex em INGLÊS, portado verbatim da pesquisa: numa conversa
    em português ele nunca dispara."""
    from scene_memory.scene.answer import wants_assistant_facts
    assert wants_assistant_facts("o que voce recomendou?") is False
    assert wants_assistant_facts("what did you recommend?") is True

    cliente = _ClientePorFalante()
    memoria = SceneMemory(Path(tempfile.mkdtemp()), cliente,
                          assistant_gate=lambda pergunta: "voce" in pergunta.lower())
    memoria.remember("eu moro em lisboa")
    cliente.versoes_vistas.clear()
    memoria.answer("o que voce recomendou?")
    assert "a1" in cliente.versoes_vistas


def test_composicao_desligavel():
    cliente = _ClientePorFalante()
    memoria = SceneMemory(Path(tempfile.mkdtemp()), cliente, assistant_version=None)
    memoria.remember("eu moro em lisboa")
    cliente.versoes_vistas.clear()
    memoria.answer("what did you recommend?")
    assert "a1" not in cliente.versoes_vistas


class _ClienteDeNome:
    """Extrai nome e sobrenome; na leitura, escolhe sempre o primeiro do menu."""
    model = "stub"
    seed = 42
    num_predict = 256

    def complete(self, system, user):
        if "menu" in system.lower() or "number" in system.lower():
            return "1"                       # o seletor escolhe o slot 1
        if "sobrenome" in user:
            return json.dumps({"s": "user", "r": "sobrenome", "o": "loterio"})
        if "nome" in user:
            return json.dumps({"s": "user", "r": "nome", "o": "natan"})
        return ""


def _memoria_com_nome_partido():
    memoria = _memoria(_ClienteDeNome())
    memoria.remember("meu nome e natan")
    memoria.remember("meu sobrenome e loterio")
    return memoria


def test_resposta_parcial_e_sinalizada():
    """'nome completo' casa dois slots e a leitura devolve um. Entregar isso
    com cara de resposta completa é o que a sinalização evita."""
    memoria = _memoria_com_nome_partido()
    assert set(memoria.scene.slots) == {"user|nome", "user|sobrenome"}

    recordacao = memoria._ask("qual e meu nome e meu sobrenome?")
    assert recordacao.may_be_partial is True
    assert recordacao.other_matching_slots
    assert recordacao.slot not in recordacao.other_matching_slots


def test_resposta_de_slot_unico_nao_e_marcada_como_parcial():
    """O sinal tem de ser específico: marcar tudo o tornaria ruído."""
    memoria = _memoria_com_nome_partido()
    recordacao = memoria._ask("qual e meu sobrenome?")

    assert recordacao.may_be_partial is False
    assert recordacao.other_matching_slots == ()


def test_abstencao_nao_e_parcial():
    recordacao = _memoria(_ClienteQueAcusa())._ask("onde eu moro?")
    assert recordacao.abstained is True
    assert recordacao.may_be_partial is False


if __name__ == "__main__":
    for nome, funcao in sorted(dict(globals()).items()):
        if nome.startswith("test_"):
            funcao()
            print(f"ok {nome}")
    print("todos passaram")
