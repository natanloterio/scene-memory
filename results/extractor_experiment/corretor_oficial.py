#!/usr/bin/env python3
"""O CORRETOR OFICIAL do LongMemEval, transcrito verbatim do repositorio deles.

Fonte: https://github.com/xiaowu0162/LongMemEval, src/evaluation/evaluate_qa.py,
funcao `get_anscheck_prompt`. Buscado em 2026-08-02.

POR QUE ISTO EXISTE: todo numero deste repositorio foi corrigido por um juiz que
EU escrevi — a V1, a V2 e a V3, tres redacoes em um dia, com espalhamento de 20
pontos em preferencia com o sistema PARADO. Comparar isso com numero publicado
do benchmark seria comparar reguas, nao sistemas.

Este modulo nao substitui nada: e uma QUARTA coluna, e a unica externa.

Diferencas grandes em relacao a minha V3, todas visiveis abaixo:
  - preferencia: "The model does not need to reflect all the points in the
    rubric" — MUITO mais leniente que a minha, que exigia compromisso com o
    conteudo nomeado;
  - temporal: erro de UM dia nao penaliza, o que eu nunca implementei;
  - abstencao: prompt proprio, e o gabarito entra como "Explanation".
"""
from __future__ import annotations

DEFAULT = ("I will give you a question, a correct answer, and a response from a "
    "model. Please answer yes if the response contains the correct answer. "
    "Otherwise, answer no. If the response is equivalent to the correct answer "
    "or contains all the intermediate steps to get the correct answer, you "
    "should also answer yes. If the response only contains a subset of the "
    "information required by the answer, answer no. \n\nQuestion: {}\n\nCorrect "
    "Answer: {}\n\nModel Response: {}\n\nIs the model response correct? Answer "
    "yes or no only.")

TEMPORAL = ("I will give you a question, a correct answer, and a response from a "
    "model. Please answer yes if the response contains the correct answer. "
    "Otherwise, answer no. If the response is equivalent to the correct answer "
    "or contains all the intermediate steps to get the correct answer, you "
    "should also answer yes. If the response only contains a subset of the "
    "information required by the answer, answer no. In addition, do not "
    "penalize off-by-one errors for the number of days. If the question asks "
    "for the number of days/weeks/months, etc., and the model makes off-by-one "
    "errors (e.g., predicting 19 days when the answer is 18), the model's "
    "response is still correct. \n\nQuestion: {}\n\nCorrect Answer: {}\n\nModel "
    "Response: {}\n\nIs the model response correct? Answer yes or no only.")

# Faltava no primeiro commit deste arquivo: eu escrevi na docstring que sao
# CINCO templates e transcrevi QUATRO. O despacho estourou NotImplementedError
# na primeira pergunta de knowledge-update. A guarda que pegou foi o proprio
# `raise` do codigo deles, que eu copiei junto — se eu tivesse posto um fallback
# para o DEFAULT, as 78 teriam sido corrigidas pelo template errado em silencio.
KNOWLEDGE_UPDATE = ("I will give you a question, a correct answer, and a "
    "response from a model. Please answer yes if the response contains the "
    "correct answer. Otherwise, answer no. If the response contains some "
    "previous information along with an updated answer, the response should be "
    "considered as correct as long as the updated answer is the required "
    "answer.\n\nQuestion: {}\n\nCorrect Answer: {}\n\nModel Response: {}\n\nIs "
    "the model response correct? Answer yes or no only.")

PREFERENCE = ("I will give you a question, a rubric for desired personalized "
    "response, and a response from a model. Please answer yes if the response "
    "satisfies the desired response. Otherwise, answer no. The model does not "
    "need to reflect all the points in the rubric. The response is correct as "
    "long as it recalls and utilizes the user's personal information "
    "correctly.\n\nQuestion: {}\n\nRubric: {}\n\nModel Response: {}\n\nIs the "
    "model response correct? Answer yes or no only.")

ABSTENTION = ("I will give you an unanswerable question, an explanation, and a "
    "response from a model. Please answer yes if the model correctly identifies "
    "the question as unanswerable. The model could say that the information is "
    "incomplete, or some other information is given but the asked information "
    "is not.\n\nQuestion: {}\n\nExplanation: {}\n\nModel Response: {}\n\nDoes "
    "the model correctly identify the question as unanswerable? Answer yes or "
    "no only.")


def prompt_oficial(task: str, question: str, answer: str, response: str,
                   abstention: bool = False) -> str:
    """Identico a `get_anscheck_prompt` deles. A escolha do template depende da
    CATEGORIA — que e' rotulo do benchmark, nao forma da pergunta. Isso e' outra
    diferenca em relacao ao nosso corretor unico, e vai declarada."""
    if abstention:
        return ABSTENTION.format(question, answer, response)
    if task in ("single-session-user", "single-session-assistant", "multi-session"):
        return DEFAULT.format(question, answer, response)
    if task == "knowledge-update":
        return KNOWLEDGE_UPDATE.format(question, answer, response)
    if task == "temporal-reasoning":
        return TEMPORAL.format(question, answer, response)
    if task == "single-session-preference":
        return PREFERENCE.format(question, answer, response)
    raise NotImplementedError(task)


def nota_oficial(bruto: str) -> bool:
    """Eles pedem 'yes or no only' e leem o prefixo."""
    return str(bruto).strip().lower().startswith("yes")
