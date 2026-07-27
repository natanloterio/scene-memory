"""Servidor do demo: chat de um lado, cena ao vivo do outro.

Só stdlib — o núcleo do scene_memory não tem dependências e o demo não vai ser
a porta de entrada delas.

    python3 demo/chat/servidor.py [--porta 8000] [--modelo gemma4:12b]

Um usuário, uma conversa, estado em memória: é instrumento de investigação de
API, não serviço.
"""
import argparse
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
sys.path.insert(0, str(AQUI))     # os módulos do demo
sys.path.insert(0, str(RAIZ))     # o scene_memory instalável

from arbitro import separa
from enunciado import parece_misturar_afirmacao
from fala import cliente_de_geracao, confirma_escrita, frase
from inspecao import diferenca, instantaneo, resumo
from memoria import MemoriaDeConversa
from protocolo import PROTOCOLO_CONGELADO

LIMITE_DO_CORPO = 64 * 1024      # turno de chat não passa disso; corta abuso trivial


class Sessao:
    """Estado do demo, serializado por um lock: a extração leva segundos e dois
    turnos simultâneos corromperiam a ordem dos ts."""

    def __init__(self, protocolo, diretorio_cache: Path) -> None:
        self.protocolo = protocolo
        self.memoria = MemoriaDeConversa(diretorio_cache, protocolo)
        self.gerador = cliente_de_geracao(protocolo)
        self.historico: list[dict] = []
        self.instantaneo_anterior: dict = {}
        self._lock = threading.Lock()

    def processa(self, texto: str) -> dict:
        with self._lock:
            # Afirmação escreve; pergunta lê. Um turno misto faz as duas coisas,
            # e cada lado usa a sua fatia do texto: consultar com o turno inteiro
            # deixa a afirmação casar com o slot errado. O corte é por pontuação,
            # com o árbitro entrando só quando ela não basta ("me mudei para
            # porto, onde eu moro?" — uma frase só, e as duas coisas dentro).
            divisao = separa(self.gerador, texto, parece_misturar_afirmacao(texto))
            turno = self.memoria.registra_turno(texto, falante="user",
                                                afirmado=divisao.afirma)
            if divisao.pergunta:
                resposta = self.memoria.responde(divisao.pergunta)
                texto_resposta = frase(self.gerador, divisao.pergunta, resposta)
            else:
                resposta = None
                texto_resposta = confirma_escrita(turno.fatos)

            atual = instantaneo(self.memoria.cena)
            mudancas = diferenca(self.instantaneo_anterior, atual)
            self.instantaneo_anterior = atual

            registro = {
                "turno": turno.numero,
                "pergunta": texto,
                "resposta": texto_resposta,
                "consultou": bool(divisao.pergunta),
                "so_pergunta": not divisao.afirma,
                "arbitrado": parece_misturar_afirmacao(texto),
                "memoria": {"valor": resposta.valor, "slot": resposta.slot,
                            "turno_de_origem": resposta.turno_de_origem,
                            "abstencao": resposta.abstencao} if resposta else None,
                "fatos_extraidos": [list(fato) for fato in turno.fatos],
            }
            self.historico.append(registro)
            return {"registro": registro, "cena": atual, "mudancas": mudancas,
                    "resumo": resumo(self.memoria.cena)}

    def estado(self) -> dict:
        with self._lock:
            atual = instantaneo(self.memoria.cena)
            return {"historico": self.historico, "cena": atual,
                    "mudancas": {chave: "inalterado" for chave in atual},
                    "resumo": resumo(self.memoria.cena),
                    "protocolo": vars(self.protocolo)}


class Manipulador(BaseHTTPRequestHandler):
    sessao: Sessao = None          # injetado em serve()

    def log_message(self, formato, *args):     # silencia o log por request
        pass

    def _responde_json(self, codigo: int, corpo: dict) -> None:
        dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def do_GET(self):
        if self.path == "/":
            pagina = (AQUI / "pagina.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(pagina)))
            self.end_headers()
            self.wfile.write(pagina)
        elif self.path == "/estado":
            self._responde_json(200, self.sessao.estado())
        else:
            self._responde_json(404, {"erro": "rota desconhecida"})

    def do_POST(self):
        if self.path != "/turno":
            self._responde_json(404, {"erro": "rota desconhecida"})
            return
        # validação na fronteira: nada do corpo é confiável
        try:
            tamanho = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._responde_json(400, {"erro": "Content-Length inválido"})
            return
        if tamanho <= 0 or tamanho > LIMITE_DO_CORPO:
            self._responde_json(400, {"erro": f"corpo deve ter entre 1 e {LIMITE_DO_CORPO} bytes"})
            return
        try:
            corpo = json.loads(self.rfile.read(tamanho).decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as erro:
            self._responde_json(400, {"erro": f"corpo não é JSON válido: {erro}"})
            return
        if not isinstance(corpo, dict) or not isinstance(corpo.get("texto"), str):
            self._responde_json(400, {"erro": "esperado {\"texto\": \"...\"}"})
            return

        try:
            self._responde_json(200, self.sessao.processa(corpo["texto"]))
        except ValueError as erro:
            self._responde_json(400, {"erro": str(erro)})
        except RuntimeError as erro:
            self._responde_json(503, {"erro": str(erro)})


def serve(porta: int, protocolo, diretorio_cache: Path) -> None:
    Manipulador.sessao = Sessao(protocolo, diretorio_cache)
    servidor = ThreadingHTTPServer(("127.0.0.1", porta), Manipulador)
    print(f"demo em http://127.0.0.1:{porta}  (modelo {protocolo.modelo}, "
          f"extração {protocolo.versao_extrator} x{protocolo.passadas})")
    print("ctrl-c para parar")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nparando")
    finally:
        servidor.server_close()


def main() -> None:
    analisador = argparse.ArgumentParser(description="chat de demo do scene-memory")
    analisador.add_argument("--porta", type=int, default=8000)
    analisador.add_argument("--modelo", default=PROTOCOLO_CONGELADO.modelo)
    analisador.add_argument("--host-ollama", default=PROTOCOLO_CONGELADO.host)
    analisador.add_argument("--passadas", type=int, default=PROTOCOLO_CONGELADO.passadas,
                            help="extrações por turno (2 = protocolo congelado; "
                                 "1 responde mais rápido e é OUTRO write-side)")
    analisador.add_argument("--cache", default=str(RAIZ / "data" / "chat_demo"),
                            help="onde guardar os fatos extraídos por turno")
    args = analisador.parse_args()

    protocolo = PROTOCOLO_CONGELADO.com(modelo=args.modelo, host=args.host_ollama,
                                        passadas=args.passadas)
    serve(args.porta, protocolo, Path(args.cache))


if __name__ == "__main__":
    main()
