"""Tests: protocolo e inspeção do chat de demo (demo/chat/).

A mecânica de memória migrou para a biblioteca e é coberta em
test_scene_memory.py; aqui fica o que é do demo — o objeto de protocolo e a
classificação de mudanças que o painel mostra.

Run with `python3 tests/test_chat_demo.py` or pytest.
"""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "demo" / "chat"))

from inspecao import diferenca, instantaneo, resumo
from protocolo import PROTOCOLO_CONGELADO

from scene_memory.scene.scene import Scene, Slot, SlotValue
from scene_memory.types import MemoryUnit


def _cena(*valores_por_turno):
    """Cena de um slot só, com um SlotValue por (valor, turno)."""
    scene = Scene()
    chave = "ana|mora em"
    scene.slots[chave] = Slot(
        subject="ana", relation="mora em", key=chave,
        values=[SlotValue(obj=valor,
                          unit=MemoryUnit(id=f"t{turno}", text="", ts=turno))
                for valor, turno in valores_por_turno])
    return scene


def test_protocolo_com_devolve_copia_sem_mutar():
    rapido = PROTOCOLO_CONGELADO.com(passadas=1)
    assert rapido.passadas == 1
    assert PROTOCOLO_CONGELADO.passadas == 2
    assert rapido is not PROTOCOLO_CONGELADO


def test_protocolo_recusa_campo_desconhecido():
    """Erra alto: um typo em campo de protocolo mudaria silenciosamente nada e
    o usuário acharia que configurou."""
    try:
        PROTOCOLO_CONGELADO.com(passsadas=1)
    except ValueError as erro:
        assert "passsadas" in str(erro)
    else:
        raise AssertionError("esperava ValueError para campo desconhecido")


def test_instantaneo_traz_valor_atual_e_historico():
    foto = instantaneo(_cena(("Lisboa", 1), ("Porto", 3)))
    slot = foto["ana|mora em"]
    assert slot["valor_atual"] == "Porto"
    assert slot["turno_do_valor"] == 3
    assert [item["valor"] for item in slot["historico"]] == ["Lisboa"]


def test_diferenca_classifica_novo_atualizado_e_inalterado():
    antes = instantaneo(_cena(("Lisboa", 1)))
    depois = instantaneo(_cena(("Lisboa", 1), ("Porto", 3)))

    assert diferenca({}, antes) == {"ana|mora em": "novo"}
    assert diferenca(antes, depois) == {"ana|mora em": "atualizado"}
    assert diferenca(antes, antes) == {"ana|mora em": "inalterado"}


def test_resumo_conta_slots_e_atualizacoes():
    contadores = resumo(_cena(("Lisboa", 1), ("Porto", 3)))
    assert contadores["slots"] == 1
    assert contadores["com_valor"] == 1
    assert contadores["atualizados"] == 1


if __name__ == "__main__":
    for nome, funcao in sorted(dict(globals()).items()):
        if nome.startswith("test_"):
            funcao()
            print(f"ok {nome}")
    print("todos passaram")


def test_instantaneo_traz_valores_completos_para_inspecao():
    """O painel de inspeção precisa de TODOS os valores com origem: display,
    obj (o que o matcher vê), atual/superado, falante e texto da unidade."""
    scene = _cena(("lisboa", 1), ("porto", 7))
    registro = instantaneo(scene)["ana|mora em"]

    valores = registro["valores"]
    assert [v["display"] for v in valores] == ["lisboa", "porto"]
    assert [v["atual"] for v in valores] == [False, True]
    assert [v["turno"] for v in valores] == [1, 7]
    assert valores[0]["unidade"] == "t1"
    # todo valor carrega o obj — no helper não há reparo, então obj == display
    assert valores[1]["obj"] == "porto"
    assert "falante" in valores[0] and "texto_origem" in valores[0]


def test_instantaneo_serializa_metadata_do_slot():
    """Metadata vai para o painel; o que não for serializável vira str()."""
    scene = _cena(("porto", 1))
    slot = scene.slots["ana|mora em"]
    slot.metadata["type"] = "location"
    slot.metadata["fonte"] = object()

    registro = instantaneo(scene)["ana|mora em"]
    assert registro["metadata"]["type"] == "location"
    assert isinstance(registro["metadata"]["fonte"], str)

    import json
    json.dumps(instantaneo(scene))     # o instantâneo inteiro é serializável


# ---------------------------------------------------------------- achado 14
# O VAZAMENTO DA PERGUNTA (demo/chat/ACHADOS.md, achado 14) — RESOLVIDO.
# remember() guardava `spoken.asserted or clean` na unidade: num turno
# só-pergunta o fallback punha a PERGUNTA INTEIRA no texto, e a re-extração
# POR CONVERSA do turno seguinte a lia e extraía fato dela (observado em
# produção: t6 no cache v4x2). O conserto: turno só-pergunta não cria unidade
# nenhuma — o turno fica registrado, a memória não.


def test_turno_so_pergunta_nao_cria_unidade(tmp_path):
    from scene_memory import SceneMemory

    class ClienteMudo:
        """Nunca deve ser chamado: só-pergunta não extrai, e arbitrate=False
        separa por pontuação."""
        model = "mudo"

        def complete(self, system, user):
            raise AssertionError("turno só-pergunta não deveria chamar o modelo")

    memoria = SceneMemory(tmp_path, ClienteMudo(), conversation_id="t")
    turno = memoria.remember("qual é o meu nome?", arbitrate=False)
    assert turno.number == 1 and turno.asserted == "" and turno.facts == ()
    assert len(memoria._units) == 0, "pergunta não afirma nada — nenhuma unidade"


def test_pergunta_nunca_chega_ao_extrator(tmp_path):
    """A cadeia inteira do achado 14: pergunta no turno 1, afirmação no
    turno 2 — a re-extração por conversa não pode ver a pergunta."""
    from scene_memory import SceneMemory

    class ClienteQueGrava:
        model = "gravador"

        def __init__(self):
            self.prompts = []

        def complete(self, system, user):
            self.prompts.append(user)
            return '{"s": "user", "r": "live", "o": "porto"}'

    cliente = ClienteQueGrava()
    memoria = SceneMemory(tmp_path, cliente, conversation_id="t")
    memoria.remember("onde eu moro?", arbitrate=False)
    turno = memoria.remember("eu moro no porto.", arbitrate=False)

    assert any(p for p in cliente.prompts), "o turno assertivo extrai"
    juntos = "\n".join(cliente.prompts)
    assert "onde eu moro" not in juntos, (
        "a pergunta vazou para um prompt de extração — achado 14 regrediu")
    assert turno.facts, "o turno assertivo produz fatos"
    # e a numeração dos turnos segue contando a pergunta
    assert turno.number == 2
    assert memoria._units[-1].id == "t2"


# ---------------------------------------------------------------- achado 16
def test_exportar_cena_nao_deadlocka(tmp_path):
    """O /download/cena pegava sessao._lock e chamava estado(), que pega o
    MESMO lock — deadlock consigo (Lock não é reentrante), e todo request
    seguinte esperava para sempre ("loading forever"). Agora só a Sessao
    gere o lock; este teste falha em <5s se o deadlock voltar."""
    import threading
    from servidor import Sessao

    sessao = Sessao(PROTOCOLO_CONGELADO, tmp_path)
    resultado = {}

    def exporta():
        estado = sessao.estado()               # o caminho do /download/cena
        resultado["cena"] = estado["cena"]
        resultado["fatos"] = sessao.fatos_exportaveis()
        resultado["historico"] = sessao.historico_exportavel()

    fio = threading.Thread(target=exporta, daemon=True)
    fio.start()
    fio.join(timeout=5)
    assert not fio.is_alive(), "deadlock: a exportação segurou o lock e travou"
    assert resultado["cena"] == {} and resultado["historico"] == []


# ---------------------------------------------------------------- achado 19
def test_pergunta_agregativa_usa_leitura_enumerada(tmp_path):
    """Pergunta agregativa ('total', 'ao todo') deve ler com o SYSTEM de
    enumerar-antes-de-somar; as demais seguem byte-identicas ao caminho
    medido (achado 19)."""
    from scene_memory import SceneMemory
    from scene_memory.scene.answer import SYSTEM_CITED, SYSTEM_ENUMERATE

    class ClienteQueGrava:
        model = "gravador"

        def __init__(self):
            self.systems = []

        def complete(self, system, user):
            self.systems.append(system)
            return '{"s": "user", "r": "budget", "o": "100"}'

    cliente = ClienteQueGrava()
    memoria = SceneMemory(tmp_path, cliente, conversation_id="t")
    memoria.remember("the budget is 100.", arbitrate=False)
    cliente.systems.clear()

    memoria.answer("what is the budget?")
    assert cliente.systems == [SYSTEM_CITED]
    memoria.answer("what is the total budget in all?", enumerate_totals=True)
    assert cliente.systems[-1] == SYSTEM_ENUMERATE

    from memoria import AGREGATIVA
    assert AGREGATIVA.search("Qual é o orçamento atual total?")
    assert AGREGATIVA.search("how much did I spend in all?")
    assert not AGREGATIVA.search("Onde eu moro?")


def test_recompute_total_corrige_a_soma_do_leitor():
    """O leitor enumera bem e soma mal (medido: linhas somando 1.790.000 com
    'Total: 1.840.000'). A soma vira código; texto sem o formato volta intacto."""
    from scene_memory.scene.answer import recompute_total

    errado = ("dev: r$ 450.000\ninfra: r$ 170.000\npesquisa: r$ 150.000\n"
              "marketing: r$ 110.000\nreserva: r$ 30.000\nTotal: 1.840.000")
    corrigido = recompute_total(errado)
    assert corrigido.endswith("Total: 910.000")
    assert recompute_total("Porto") == "Porto"                 # sem formato
    assert recompute_total("a: 3\nTotal: 3") == "a: 3\nTotal: 3"  # 1 item so


def test_demo_expoe_a_proveniencia_da_leitura(tmp_path, monkeypatch):
    """O `Resposta` do demo tinha slot/turno_de_origem fixos em None desde que
    a leitura virou cena-inteira (achado 13). Com a proveniência, o demo passa
    a saber de onde a resposta veio — agora podendo apontar vários fatos."""
    import memoria as memoria_demo

    class ClienteFalso:
        model = "falso"
        seed = 0
        num_predict = 32

        def complete(self, system, user):
            # a leitura é a única chamada cujo prompt tem "Question:"
            if "Question:" in user:
                return "porto\nUsed: 1"
            return '{"s": "user", "r": "cidade", "o": "porto"}'

    # MemoriaDeConversa constrói o cliente por dentro (via make_client), então
    # a única costura para injetar um falso é o próprio make_client. Que isto
    # seja necessário É a fricção de API — anotar como achado se incomodar.
    monkeypatch.setattr(memoria_demo, "make_client",
                        lambda *args, **kwargs: ClienteFalso())
    mem = memoria_demo.MemoriaDeConversa(tmp_path, chave_da_conversa="t")
    mem.registra_turno("eu moro no porto.")

    resposta = mem.responde("onde eu moro?")
    assert resposta.valor == "porto"
    assert len(resposta.fatos) == 1
    assert resposta.fatos[0].relacao == "cidade"
    assert resposta.fatos[0].corrente is True
