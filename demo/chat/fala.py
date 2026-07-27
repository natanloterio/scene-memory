"""A frase que o chat devolve, a partir do que a MEMÓRIA respondeu.

Separação deliberada, e é ela que o demo existe para mostrar: quem responde é a
cena — o LLM só põe em português o fato que ela devolveu. Se a cena abstém, o
chat diz que não sabe em vez de inventar, porque não há fato para frasear.
"""
from urllib.error import URLError

from memoria import Resposta
from protocolo import Protocolo

# ACHADO 6: o cliente é afinado para EXTRAÇÃO (num_predict=32), o que trunca
# qualquer frase. Gerar texto exige construir outro cliente à mão, sabendo
# desse detalhe — a biblioteca não oferece um cliente de geração.
from scene_memory.reader.clients import OllamaClient

_SISTEMA = ("Você responde em português, em UMA frase curta e direta. "
            "Use somente o fato fornecido. Não acrescente informação nova, "
            "não especule e não faça perguntas.")


def cliente_de_geracao(protocolo: Protocolo) -> OllamaClient:
    return OllamaClient(model=protocolo.modelo, host=protocolo.host,
                        num_predict=protocolo.tokens_da_resposta)


def confirma_escrita(fatos: tuple[tuple[str, str, str], ...]) -> str:
    """Resposta a um turno que só afirma: diz o que foi guardado.

    Não passa pelo LLM de propósito. Consultar a memória para responder uma
    afirmação produz diálogo absurdo — "meu nome é natan" foi respondido com
    "O fato não foi informado." porque o slot ainda trazia lixo de um turno
    anterior. Afirmação escreve; quem lê é pergunta.
    """
    if not fatos:
        return "Anotado, mas não consegui extrair nenhum fato disso."
    guardados = ", ".join(f"{relacao}: {objeto}" for _sujeito, relacao, objeto in fatos)
    return f"Guardei — {guardados}."


def frase(cliente: OllamaClient, pergunta: str, resposta: Resposta) -> str:
    """Frase curta ancorada no fato da cena; texto fixo quando não há fato."""
    if resposta.abstencao or not resposta.valor:
        return "Não tenho isso na memória desta conversa."
    pedido = (f"Pergunta: {pergunta}\n"
              f"Fato guardado na memória: {resposta.valor}\n"
              f"Responda à pergunta usando esse fato.")
    try:
        gerado = cliente.complete(_SISTEMA, pedido)
    except (URLError, OSError):
        # o fato existe e é o que importa: degradar para ele é melhor que
        # derrubar o turno porque a frase bonita falhou
        return resposta.valor
    gerado = (gerado or "").strip()
    return gerado or resposta.valor
