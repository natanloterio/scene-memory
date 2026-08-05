"""Servidor do demo: chat de um lado, cena ao vivo do outro.

Só stdlib — o núcleo do scene_memory não tem dependências e o demo não vai ser
a porta de entrada delas.

    python3 demo/chat/servidor.py [--porta 8000] [--modelo gemma4:12b]

Um usuário, uma conversa, estado em memória: é instrumento de investigação de
API, não serviço.
"""
import argparse
import faulthandler
import itertools
import json
import signal
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
sys.path.insert(0, str(AQUI))     # os módulos do demo
sys.path.insert(0, str(RAIZ))     # o scene_memory instalável

from fala import cliente_de_geracao, confirma_escrita, frase
from inspecao import diferenca, instantaneo, resumo
from memoria import MemoriaDeConversa
from protocolo import PROTOCOLO_CONGELADO

from scene_memory import split_utterance

# Import the analysis module
try:
    from analise_historico import AnalisadorDeHistorico, formatar_relatorio
    ANALISE_DISPONIVEL = True
except ImportError:
    ANALISE_DISPONIVEL = False

LIMITE_DO_CORPO = 64 * 1024      # turno de chat não passa disso; corta abuso trivial


class Sessao:
    """Estado do demo, serializado por um lock: a extração leva segundos e dois
    turnos simultâneos corromperiam a ordem dos ts."""

    # Sufixo que separa duas conversas nascidas no MESMO segundo. A chave só
    # tinha resolução de segundo, o que bastava quando ela só era criada no
    # boot; com o botão de reiniciar, dois cliques rápidos gerariam a MESMA
    # chave e a cena nova herdaria os fatos da anterior — o achado 17 de volta
    # pela porta dos fundos.
    _contador = itertools.count(1)

    def __init__(self, protocolo, diretorio_cache: Path) -> None:
        self.protocolo = protocolo
        self._diretorio_cache = diretorio_cache
        self.gerador = cliente_de_geracao(protocolo)
        self._lock = threading.Lock()
        self._zera()

    def _zera(self) -> None:
        """Instala uma conversa nova. Só chame com o lock em mãos (ou no init,
        antes de a sessão ser visível para qualquer thread)."""
        # Chave de conversa ÚNICA POR CONVERSA. Era o literal "chat", e o
        # cache de extração é por (chave, versão, modelo): um servidor novo
        # herdava os fatos da conversa anterior, e os ids t1.. colidiam —
        # "levei o cão para passear" respondia "Guardei — dog's name: mel"
        # (achado 17). O cache continua incremental DENTRO da sessão.
        chave = (f"{time.strftime('chat-%Y%m%d-%H%M%S')}"
                 f"-{next(Sessao._contador)}")
        # Estado SUBSTITUÍDO, nunca limpo no lugar: quem estiver segurando a
        # lista antiga continua com ela coerente em vez de vê-la esvaziar.
        self.memoria = MemoriaDeConversa(self._diretorio_cache, self.protocolo,
                                         chave_da_conversa=chave)
        self.historico: list[dict] = []
        self.instantaneo_anterior: dict = {}

    def reinicia(self) -> dict:
        """Descarta a conversa e devolve o estado limpo, pronto para desenhar."""
        with self._lock:
            self._zera()
            atual = instantaneo(self.memoria.cena)
            return {"historico": self.historico, "cena": atual,
                    "mudancas": {}, "resumo": resumo(self.memoria.cena),
                    "protocolo": vars(self.protocolo)}

    def processa(self, texto: str) -> dict:
        with self._lock:
            # Afirmação escreve; pergunta lê — a separação é da biblioteca
            # agora (split_utterance), e o registro do turno já a aplica.
            divisao = split_utterance(texto, self.gerador)
            turno = self.memoria.registra_turno(texto, falante="user")

            # Check for special filtering commands
            filtros = None
            pergunta_processada = divisao.asked

            if divisao.asked:
                # Simple demo of filtering - look for special keywords
                if "alta confiança" in divisao.asked.lower():
                    # Remove the filter keyword from the actual question
                    pergunta_processada = divisao.asked.replace("alta confiança", "").strip()
                    from scene_memory.scene.filter import FilterBuilder
                    filtros = FilterBuilder().with_metadata("confidence", lambda x: x >= 0.9).build()
                elif "localização" in divisao.asked.lower():
                    pergunta_processada = divisao.asked.replace("localização", "").strip()
                    from scene_memory.scene.filter import FilterBuilder
                    filtros = FilterBuilder().with_metadata("type", "location").build()

                resposta = self.memoria.responde(pergunta_processada, filtros)
                if resposta.indice_utilizado == "enumerar_total":
                    # a enumeração com o total JÁ É a resposta que se quer ver
                    # (achado 19) — o frase() a resumiria de volta a um número.
                    texto_resposta = resposta.valor
                else:
                    texto_resposta = frase(self.gerador, pergunta_processada, resposta)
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
                "consultou": bool(divisao.asked),
                "so_pergunta": divisao.is_question_only,
                "memoria": {"valor": resposta.valor, "slot": resposta.slot,
                            "turno_de_origem": resposta.turno_de_origem,
                            "abstencao": resposta.abstencao,
                            "parcial": resposta.parcial,
                            "outros_slots": list(resposta.outros_slots),
                            "filtros_aplicados": getattr(resposta, 'filtros_aplicados', None),
                            "indice_utilizado": getattr(resposta, 'indice_utilizado', None),
                            "fatos": [vars(f) for f in resposta.fatos],
                            "alertas": [vars(a) for a in resposta.alertas]} if resposta else None,
                "fatos_extraidos": [list(fato) for fato in turno.fatos],
            }
            self.historico.append(registro)
            return {"registro": registro, "cena": atual, "mudancas": mudancas,
                    "resumo": resumo(self.memoria.cena)}

    def historico_exportavel(self) -> list:
        with self._lock:
            return list(self.historico)

    def fatos_exportaveis(self) -> list:
        with self._lock:
            fatos = []
            for slot in self.memoria.cena.slots.values():
                for valor in slot.values:
                    fatos.append({
                        "slot_key": slot.key,
                        "subject": slot.subject,
                        "relation": slot.relation,
                        "value": valor.display,
                        "core_value": valor.core,
                        "timestamp": valor.unit.ts,
                        "speaker": getattr(valor.unit, 'speaker', 'desconhecido'),
                        "turn_number": getattr(valor.unit, 'number', None),
                        "unit_id": valor.unit.id,
                    })
            return fatos

    def analise_de(self, fabrica):
        """Roda a análise sob o lock; `fabrica(cena)` -> resultado."""
        with self._lock:
            return fabrica(self.memoria.cena)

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

    def _responde_download(self, nome: str, corpo) -> None:
        dados = json.dumps(corpo, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Disposition", f"attachment; filename={nome}")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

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
        elif self.path == "/download/historico":
            # Handlers NÃO tocam sessao._lock (achado 16): quem gere o lock é
            # a Sessao. O /download/cena pegava o lock e chamava estado(), que
            # o pega DE NOVO — deadlock consigo mesmo, e todo request seguinte
            # esperava para sempre ("loading forever").
            try:
                self._responde_download("historico_chat.json",
                                        self.sessao.historico_exportavel())
            except Exception as e:
                self._responde_json(500, {"erro": f"Erro ao exportar histórico: {str(e)}"})
        elif self.path == "/download/fatos":
            try:
                self._responde_download("fatos_coletados.json",
                                        self.sessao.fatos_exportaveis())
            except Exception as e:
                self._responde_json(500, {"erro": f"Erro ao exportar fatos: {str(e)}"})
        elif self.path == "/download/cena":
            try:
                estado = self.sessao.estado()
                self._responde_download("cena_completa.json", {
                    "resumo": estado["resumo"],
                    "protocolo": estado["protocolo"],
                    "slots": estado["cena"],
                    "historico": estado["historico"],
                })
            except Exception as e:
                self._responde_json(500, {"erro": f"Erro ao exportar cena: {str(e)}"})
        elif self.path == "/analise":
            if ANALISE_DISPONIVEL:
                try:
                    analise = self.sessao.analise_de(
                        lambda cena: AnalisadorDeHistorico(cena).obter_resumo_estatisticas())
                    self._responde_json(200, analise)
                except Exception as e:
                    self._responde_json(500, {"erro": f"Erro na análise: {str(e)}"})
            else:
                self._responde_json(500, {"erro": "Módulo de análise não disponível"})
        elif self.path == "/analise/relatorio":
            if ANALISE_DISPONIVEL:
                try:
                    analise = self.sessao.analise_de(
                        lambda cena: AnalisadorDeHistorico(cena).obter_resumo_estatisticas())
                    self._responde_json(200, {"relatorio": formatar_relatorio(analise)})
                except Exception as e:
                    self._responde_json(500, {"erro": f"Erro na análise: {str(e)}"})
            else:
                self._responde_json(500, {"erro": "Módulo de análise não disponível"})
        elif self.path.startswith("/analise/busca/"):
            if ANALISE_DISPONIVEL:
                try:
                    # Extrai a palavra-chave da URL
                    palavra_chave = self.path.split("/analise/busca/", 1)[1]
                    if palavra_chave:
                        resultados = self.sessao.analise_de(
                            lambda cena: AnalisadorDeHistorico(cena)
                            .buscar_por_palavra_chave(palavra_chave))
                        self._responde_json(200, {"resultados": resultados})
                    else:
                        self._responde_json(400, {"erro": "Palavra-chave não especificada"})
                except Exception as e:
                    self._responde_json(500, {"erro": f"Erro na busca: {str(e)}"})
            else:
                self._responde_json(500, {"erro": "Módulo de análise não disponível"})
        else:
            self._responde_json(404, {"erro": "rota desconhecida"})

    def do_POST(self):
        if self.path == "/reiniciar":
            # POST, não GET: apaga estado, então não pode ser disparado por
            # prefetch do navegador nem sobreviver num histórico de URLs.
            self._responde_json(200, self.sessao.reinicia())
            return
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


def serve(porta: int, protocolo, diretorio_cache: Path,
          host: str = "127.0.0.1") -> None:
    # kill -USR1 <pid> imprime a stack de TODAS as threads no stderr — o
    # instrumento que faltou no primeiro travamento (achado 16).
    faulthandler.register(signal.SIGUSR1)
    Manipulador.sessao = Sessao(protocolo, diretorio_cache)
    servidor = ThreadingHTTPServer((host, porta), Manipulador)
    print(f"demo em http://{host}:{porta}  (modelo {protocolo.modelo}, "
          f"extração {protocolo.versao_extrator} x{protocolo.passadas})")
    if host != "127.0.0.1":
        print("AVISO: escutando fora do loopback. O demo não tem autenticação "
              "e é UMA sessão global — qualquer um que alcance a porta lê e "
              "escreve a mesma memória. Em tailnet privada, ok; em LAN "
              "aberta, não.")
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
    analisador.add_argument("--host", default="127.0.0.1",
                            help="onde escutar. 127.0.0.1 = só esta máquina; "
                                 "o IP do Tailscale (100.x.y.z) = só a tailnet; "
                                 "0.0.0.0 = todas as interfaces (evite em LAN aberta)")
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
    serve(args.porta, protocolo, Path(args.cache), host=args.host)


if __name__ == "__main__":
    main()
