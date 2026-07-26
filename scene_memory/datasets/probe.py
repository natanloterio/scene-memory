"""Hand-built entity-update probe (spec §5).

Each example is a multi-session history where one fact about the user is
STATED and later UPDATED. The query asks the *current* value; the gold unit
is the session with the NEW value. The old value is kept as an on-purpose
distractor that shares the query's words — so lexical/embedding retrieval
cannot tell new from old, which is exactly what the scene layer must fix.

Small and gold-annotated by hand (spec §5 caveat: a bad home-made benchmark is
worse than none). This is a diagnostic, not a leaderboard.
"""
from __future__ import annotations

from ..datasets.base import register
from ..types import Example, MemoryUnit


# Shared filler pool: generic, non-gold user statements injected into every
# example so that top-k retrieval is actually selective (k must matter). None
# of these answers any probe query.
FILLER = [
    "Preciso comprar leite depois do trabalho.",
    "O tempo hoje está nublado.",
    "Assisti a um documentário sobre vulcões.",
    "Meu vizinho fez uma festa barulhenta ontem.",
    "Estou lendo um livro de ficção científica.",
    "A fila do banco estava enorme.",
    "Plantei manjericão na varanda.",
    "O wifi caiu no meio da reunião.",
    "Achei uma cafeteria nova perto do escritório.",
    "Meu tênis furou na sola.",
    "Vi um pôr do sol lindo na praia.",
    "Preciso renovar o passaporte esse ano.",
    "A bateria do notebook está viciada.",
    "Comprei ingressos para um show em outubro.",
    "O elevador do prédio quebrou de novo.",
    "Anotei uma receita de bolo de cenoura.",
]


def _ex(ex_id: str, query: str, category: str, turns: list[dict], pad: int = 0) -> Example:
    units, gold = [], []
    for turn_idx, turn in enumerate(turns):
        uid = f"{ex_id}-u{turn_idx}"
        units.append(MemoryUnit(id=uid, text=turn["text"], session_id=turn.get("s", "s1"), ts=turn_idx))
        if turn.get("gold"):
            gold.append(uid)
    assert gold, f"{ex_id}: no gold unit marked"
    for filler_idx in range(pad):
        uid = f"{ex_id}-f{filler_idx}"
        units.append(MemoryUnit(id=uid, text=FILLER[filler_idx % len(FILLER)],
                                session_id="filler", ts=100 + filler_idx))
    return Example(id=ex_id, units=units, query=query, gold_unit_ids=gold, category=category)


# text=..., s=session, gold=True marks the current (updated) fact
_RAW = [
    _ex("moradia", "Onde eu moro atualmente?", "update", [
        {"text": "Moro numa casa em Lisboa, no Areeiro.", "s": "s1"},
        {"text": "Adoro cozinhar no fim de semana.", "s": "s1"},
        {"text": "Comprei uma bicicleta nova ontem.", "s": "s2"},
        {"text": "Acabei de me mudar: agora moro num apartamento em Cascais.", "s": "s3", "gold": True},
        {"text": "O trânsito de manhã é terrível.", "s": "s3"},
    ]),
    _ex("emprego", "Onde eu trabalho agora?", "update", [
        {"text": "Trabalho na Acme como engenheiro de dados.", "s": "s1"},
        {"text": "Reunião chata hoje sobre orçamento.", "s": "s1"},
        {"text": "Pedi demissão semana passada.", "s": "s2"},
        {"text": "Comecei num emprego novo: agora trabalho na Pitaia.", "s": "s3", "gold": True},
        {"text": "Estou aprendendo a tocar violão.", "s": "s2"},
    ]),
    _ex("carro", "Qual carro eu tenho atualmente?", "update", [
        {"text": "Meu carro é um Fiat Uno prata.", "s": "s1"},
        {"text": "Preciso trocar o óleo.", "s": "s1"},
        {"text": "Vendi o Uno e comprei um Honda Civic preto.", "s": "s2", "gold": True},
        {"text": "O seguro venceu mês passado.", "s": "s2"},
    ]),
    _ex("cidade_familia", "Em que cidade minha irmã mora hoje?", "update", [
        {"text": "Minha irmã Ana mora no Porto.", "s": "s1"},
        {"text": "Vamos jantar juntos no domingo.", "s": "s1"},
        {"text": "A Ana se mudou para Braga por causa do trabalho.", "s": "s2", "gold": True},
        {"text": "Comprei um presente de aniversário para ela.", "s": "s2"},
    ]),
    _ex("telefone", "Qual é o meu número de telefone atual?", "update", [
        {"text": "Meu número é 910 000 111.", "s": "s1"},
        {"text": "Perdi o telemóvel na praia.", "s": "s2"},
        {"text": "Troquei de número: agora é 920 999 888.", "s": "s3", "gold": True},
    ]),
    _ex("dieta", "O que eu como no café da manhã atualmente?", "update", [
        {"text": "No café da manhã costumo comer pão com manteiga.", "s": "s1"},
        {"text": "Café sem açúcar, sempre.", "s": "s1"},
        {"text": "Virei vegano e agora tomo iogurte de aveia com fruta no café.", "s": "s2", "gold": True},
    ]),
    _ex("projeto", "Do que se trata o meu projeto agora?", "update", [
        {"text": "Meu projeto principal é um app de finanças pessoais.", "s": "s1"},
        {"text": "Fiz deploy na sexta.", "s": "s1"},
        {"text": "Mudei o foco: o projeto agora é uma ferramenta de memória para agentes.", "s": "s3", "gold": True},
        {"text": "Preciso escrever mais testes.", "s": "s2"},
    ]),
    _ex("pet", "Que animal de estimação eu tenho hoje?", "update", [
        {"text": "Tenho um gato chamado Miau.", "s": "s1"},
        {"text": "Ele dorme o dia todo.", "s": "s1"},
        {"text": "O Miau faleceu; adotei um cão, o Bolt.", "s": "s2", "gold": True},
    ]),
    _ex("academia", "Que esporte eu pratico atualmente?", "update", [
        {"text": "Faço musculação três vezes por semana.", "s": "s1"},
        {"text": "Odeio dia de perna.", "s": "s1"},
        {"text": "Parei a musculação e comecei a nadar todos os dias.", "s": "s2", "gold": True},
    ]),
    _ex("namoro", "Como se chama minha namorada atual?", "update", [
        {"text": "Estou namorando a Beatriz há dois anos.", "s": "s1"},
        {"text": "Fomos ao cinema ontem.", "s": "s1"},
        {"text": "Terminei com a Beatriz; agora namoro a Carolina.", "s": "s3", "gold": True},
        {"text": "Vou viajar no verão.", "s": "s2"},
    ]),
    # a couple of no-update controls: the fact is stated once, never changed
    _ex("controle_nome", "Como se chama o meu chefe?", "stable", [
        {"text": "Meu chefe se chama Ricardo.", "s": "s1", "gold": True},
        {"text": "Almoçamos juntos às vezes.", "s": "s1"},
        {"text": "A empresa fica no centro.", "s": "s2"},
    ]),
    _ex("controle_hobby", "Qual instrumento eu toco?", "stable", [
        {"text": "Toco piano desde criança.", "s": "s1", "gold": True},
        {"text": "Tenho aula às terças.", "s": "s2"},
    ]),
]


@register("probe_raw")
def probe_raw() -> list[Example]:
    """Unpadded: tiny examples (recall@k saturates for k>=3). Diagnostic only."""
    return list(_RAW)


@register("probe")
def probe(pad: int = 14) -> list[Example]:
    """Padded with a shared filler pool so top-k retrieval is selective."""
    out = []
    for example in _RAW:
        out.append(_ex(example.id, example.query, example.category,
                       [{"text": unit.text, "s": unit.session_id,
                         "gold": unit.id in example.gold_unit_ids} for unit in example.units],
                       pad=pad))
    return out
