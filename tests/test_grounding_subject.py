"""O `subject` nao pode ESTREAR um nome proprio que a fonte nunca menciona.

A lacuna: `validate` conferia `object` contra o span e nunca olhava para o
sujeito — que e' quem diz de QUEM o fato fala. Em 2026-07-31 o gemini-2.5-pro
emitiu `SIAC_GEE runs on: the Google Earth Engine (GEE) platform` com `quote` e
`object` perfeitamente aterrados e o sujeito inventado. Passou pela checagem,
entrou na cena renderizada com cara de fato, e virou um acerto no juiz.

A regra NAO exige o sujeito verbatim. Medido sobre ~23 mil fatos de tres
extratores: 1.448 sujeitos nao aparecem literalmente na fonte e quase todos sao
parafrase legitima ("user's sister", "omelette cooking"). Exigir verbatim
rejeitaria fatos bons em massa para pegar UM caso. A regra mira so' o que
falhou: parafrasear pode, estrear nome proprio nao.
"""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.facts.extract import Candidate  # noqa: E402
from scene_memory.facts.grounding import validate  # noqa: E402
from scene_memory.facts.types import TextSpan, TextTurn  # noqa: E402

FONTE = ("assistant: The MAJA algorithm runs on the Google Earth Engine (GEE) "
         "platform. My sister moved to Lisbon in March.")


def _turn(texto: str = FONTE) -> TextTurn:
    return TextTurn(id="t1", text=texto, speaker="assistant", at=datetime(2026, 7, 31))


def _cand(subject: str, obj: str, citacao: str) -> Candidate:
    inicio = FONTE.find(citacao)
    assert inicio >= 0, f"citacao de teste nao esta na fonte: {citacao!r}"
    return Candidate(subject=subject, relation="runs on", object=obj,
                     span=TextSpan(source_id="t1", start=inicio,
                                   end=inicio + len(citacao), text=citacao))


# -- a regressao concreta ------------------------------------------------------

def test_nome_proprio_inventado_no_sujeito_e_rejeitado():
    """SIAC_GEE: quote e object aterrados, sujeito do nada."""
    motivo = validate(_cand("SIAC_GEE", "the Google Earth Engine (GEE) platform",
                            "runs on the Google Earth Engine (GEE) platform"), _turn())
    assert motivo is not None
    assert "SIAC_GEE" in motivo


def test_nome_proprio_que_ESTA_na_fonte_passa():
    assert validate(_cand("MAJA", "the Google Earth Engine (GEE) platform",
                          "runs on the Google Earth Engine (GEE) platform"),
                    _turn()) is None


# -- parafrase continua passando: e' a maioria dos casos reais -----------------

def test_sujeito_parafraseado_sem_nome_proprio_passa():
    """"user's sister" nao aparece na fonte e e' um sujeito legitimo."""
    assert validate(_cand("the user's sister", "Lisbon", "moved to Lisbon"),
                    _turn()) is None


def test_sujeito_descritivo_composto_passa():
    assert validate(_cand("omelette cooking time", "Lisbon", "moved to Lisbon"),
                    _turn()) is None


def test_palavra_comum_capitalizada_nao_conta_como_nome():
    """Inicio de frase capitaliza palavra comum; isso nao pode virar rejeicao."""
    assert validate(_cand("Sister", "Lisbon", "moved to Lisbon"), _turn()) is None


# -- formas de nome que a regra precisa reconhecer -----------------------------

def test_sigla_inventada_e_rejeitada():
    assert validate(_cand("NASA", "Lisbon", "moved to Lisbon"), _turn()) is not None


def test_camelcase_inventado_e_rejeitado():
    assert validate(_cand("PyTorch", "Lisbon", "moved to Lisbon"), _turn()) is not None


def test_underscore_inventado_e_rejeitado():
    assert validate(_cand("foo_bar_baz", "Lisbon", "moved to Lisbon"),
                    _turn()) is not None


def test_sigla_com_digito_inventada_e_rejeitada():
    assert validate(_cand("GPT-4o", "Lisbon", "moved to Lisbon"), _turn()) is not None


# -- a checagem nao pode passar na frente das outras ---------------------------

def test_object_ainda_e_checado_antes_do_sujeito():
    """Um object nao aterrado continua sendo o motivo reportado."""
    motivo = validate(_cand("SIAC_GEE", "Porto", "moved to Lisbon"), _turn())
    assert motivo == "object is not recoverable from its span"


def test_sujeito_vazio_nao_quebra():
    assert validate(_cand("", "Lisbon", "moved to Lisbon"), _turn()) is None
