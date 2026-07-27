"""Tests: separação afirmação/pergunta (scene_memory/scene/utterance.py).

Os casos vieram de uma conversa real no chat de demo, não de imaginação — cada
teste abaixo corresponde a um turno que quebrou alguma coisa.

Run with `python3 tests/test_utterance.py` or pytest.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory import Utterance, split_utterance
from scene_memory.scene.utterance import (
    MIN_ARBITER_BUDGET,
    needs_arbitration,
    split_by_punctuation,
)


class _StubClient:
    """Cliente de LLM com resposta fixa — ou que explode, para o fallback."""
    model = "stub"
    seed = 42
    num_predict = MIN_ARBITER_BUDGET

    def __init__(self, answer=None, error=None, num_predict=None):
        self._answer, self._error = answer, error
        if num_predict is not None:
            self.num_predict = num_predict

    def complete(self, system, user):
        if self._error:
            raise self._error
        return self._answer


def test_pergunta_pura_nao_afirma_nada():
    """O defeito de origem: 'e como que se chama meu nome?' foi ingerido e o
    extrator escreveu (user, name, 'não informado')."""
    falado = split_utterance("e como que se chama meu nome?")
    assert falado.asserted == ""
    assert falado.is_question_only is True


def test_afirmacao_pura_nao_pergunta_nada():
    falado = split_utterance("meu nome é natan")
    assert falado.asserted == "meu nome é natan"
    assert falado.asked == ""
    assert falado.is_question_only is False


def test_turno_misto_com_ponto_final_separa_por_pontuacao():
    """Cortar o turno inteiro por conter '?' perderia o fato que ele afirma."""
    falado = split_utterance("Fui ao médico ontem. O que você acha?")
    assert falado.asserted == "Fui ao médico ontem."
    assert falado.asked == "O que você acha?"


def test_frase_unica_com_virgula_precisa_de_arbitro():
    """'me mudei para porto, onde eu moro?' é UMA frase: a pontuação a lê como
    pergunta pura e a mudança para o Porto se perde."""
    texto = "me mudei para porto, onde eu moro?"
    assert needs_arbitration(texto) is True
    assert split_by_punctuation(texto).asserted == ""

    falado = split_utterance(
        texto, _StubClient("AFIRMA: me mudei para porto\nPERGUNTA: onde eu moro?"))
    assert falado.asserted == "me mudei para porto"
    assert falado.asked == "onde eu moro?"


def test_pergunta_curta_nao_gasta_arbitro():
    """Marcar à toa custa uma chamada; aqui não há afirmação a resgatar."""
    assert needs_arbitration("qual é meu nome?") is False


def test_arbitro_que_inventa_texto_e_descartado():
    """Se não copiou do original, não é de confiança — e escrever fato inventado
    é justamente o que tudo isto evita."""
    falado = split_utterance("onde eu moro?",
                             _StubClient("AFIRMA: mora em marte\nPERGUNTA: onde?"))
    assert falado.asserted == ""


def test_arbitro_fora_do_ar_degrada_para_so_pergunta():
    """Lado seguro do erro: perde-se uma afirmação, não se inventa fato."""
    texto = "me mudei para porto, onde eu moro?"
    falado = split_utterance(texto, _StubClient(error=OSError("sem rede")))
    assert falado == Utterance(asserted="", asked=texto)


def test_arbitro_com_resposta_ilegivel_degrada_para_so_pergunta():
    texto = "me mudei para porto, onde eu moro?"
    falado = split_utterance(texto, _StubClient("sei lá, tanto faz"))
    assert falado.asserted == ""
    assert falado.asked == texto


def test_cliente_de_extracao_e_recusado_em_vez_de_truncar():
    """O cliente do extrator tem num_predict=32: devolveria uma separação
    cortada no meio, e sem aviso. Falha alto."""
    try:
        split_utterance("me mudei para porto, onde eu moro?",
                        _StubClient("AFIRMA: x\nPERGUNTA: y", num_predict=32))
    except ValueError as erro:
        assert "num_predict" in str(erro)
    else:
        raise AssertionError("esperava ValueError para cliente sem orçamento")


def test_texto_vazio_nao_quebra():
    assert split_utterance("   ") == Utterance(asserted="", asked="")
    assert split_utterance(None) == Utterance(asserted="", asked="")


def test_sem_cliente_usa_so_a_pontuacao():
    """Consumidor sem LLM à mão continua funcionando, com o limite declarado."""
    texto = "me mudei para porto, onde eu moro?"
    assert split_utterance(texto) == split_by_punctuation(texto)


if __name__ == "__main__":
    for nome, funcao in sorted(dict(globals()).items()):
        if nome.startswith("test_"):
            funcao()
            print(f"ok {nome}")
    print("todos passaram")
