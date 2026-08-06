"""Taxa de erro da enumeração agregativa (achado 23).

Dois braços:
  A. TURNO 6 — conversa nova a cada trial, pergunta como primeira leitura.
     É a condição em que a falha apareceu.
  B. RELEITURA — uma cena só, construída uma vez, pergunta repetida.
     Controle: isola a variância de leitura com prefixo de cache já quente.

O gabarito é 910.000 com cinco rubricas. Cada resposta é classificada por
CÓDIGO, não a olho.
"""
import json
import re
import sys
import time
from pathlib import Path

RAIZ = Path("/media/loterio/workspace/workspace/research/scene-memory")
sys.path.insert(0, str(RAIZ / "demo" / "chat"))
sys.path.insert(0, str(RAIZ))

from servidor import Sessao                                    # noqa: E402
from protocolo import PROTOCOLO_CONGELADO                      # noqa: E402

SCRATCH = Path(__file__).resolve().parent
CENARIO = json.loads((RAIZ / "demo" / "chat" / "cenario_atlas.json")
                     .read_text(encoding="utf-8"))
TURNOS = [t["texto"] for t in CENARIO["turnos"]]
PERGUNTA = CENARIO["pergunta"]
GABARITO = CENARIO["gabarito"]["total"]          # 910000

N_TURNO6 = 30
N_RELEITURA = 30


def _num(bruto: str) -> float | None:
    """'910.000' / '1.700.000' -> float. Milhar BR."""
    limpo = bruto.strip().replace(".", "").replace(",", ".")
    try:
        return float(limpo)
    except ValueError:
        return None


def classifica(resposta: str) -> dict:
    """O que a enumeração listou e onde errou — por código."""
    total = None
    achado = re.search(r"^total\s*:\s*(?:r\$\s*)?([\d.,]+)", resposta,
                       re.I | re.M)
    if achado:
        total = _num(achado.group(1))
    baixo = resposta.lower()
    return {
        "total": total,
        "acertou": total == GABARITO,
        "listou_inicial": bool(re.search(r"^.*inicial.*:", baixo, re.M)),
        "marketing_superado": "80.000" in baixo,
        "marketing_corrente": "110.000" in baixo,
        "reserva_presente": "reserva" in baixo,
        "linhas": len([l for l in resposta.splitlines() if ":" in l]),
    }


def nova_sessao() -> Sessao:
    # cache descartável: cada conversa tem chave própria, então não há reuso a
    # perder, e o data/ do usuário não recebe 30 conversas de teste.
    return Sessao(PROTOCOLO_CONGELADO, SCRATCH / "cache_taxa")


def braco_turno6(n: int) -> list[dict]:
    saida = []
    for i in range(n):
        inicio = time.monotonic()
        sessao = nova_sessao()
        for texto in TURNOS:
            sessao.processa(texto)
        resposta = sessao.processa(PERGUNTA)["registro"]["resposta"]
        item = classifica(resposta)
        item.update({"trial": i + 1, "resposta": resposta,
                     "segundos": round(time.monotonic() - inicio, 1)})
        saida.append(item)
        print(f"[turno6 {i+1:>2}/{n}] total={item['total']} "
              f"{'OK ' if item['acertou'] else 'ERRO'} ({item['segundos']}s)",
              flush=True)
        json.dump(saida, open(SCRATCH / "taxa_turno6.json", "w",
                              encoding="utf-8"), ensure_ascii=False, indent=2)
        # espaça as conversas por >1s: a chave da Sessao tem resolução de
        # segundo e duas conversas no mesmo segundo colidiriam no cache.
        time.sleep(1.1)
    return saida


def braco_releitura(n: int) -> list[dict]:
    sessao = nova_sessao()
    for texto in TURNOS:
        sessao.processa(texto)
    saida = []
    for i in range(n):
        resposta = sessao.processa(PERGUNTA)["registro"]["resposta"]
        item = classifica(resposta)
        item.update({"trial": i + 1, "resposta": resposta})
        saida.append(item)
        print(f"[releitura {i+1:>2}/{n}] total={item['total']} "
              f"{'OK ' if item['acertou'] else 'ERRO'}", flush=True)
        json.dump(saida, open(SCRATCH / "taxa_releitura.json", "w",
                              encoding="utf-8"), ensure_ascii=False, indent=2)
    return saida


if __name__ == "__main__":
    print(f"gabarito: {GABARITO:.0f}\n", flush=True)
    t6 = braco_turno6(N_TURNO6)
    print(flush=True)
    rel = braco_releitura(N_RELEITURA)

    def resumo(rotulo, dados):
        erros = [d for d in dados if not d["acertou"]]
        print(f"\n=== {rotulo}: {len(dados)-len(erros)}/{len(dados)} corretos "
              f"({100*(len(dados)-len(erros))/len(dados):.0f}%) ===")
        for e in erros:
            print(f"  trial {e['trial']}: total={e['total']} "
                  f"inicial_listado={e['listou_inicial']} "
                  f"mkt_superado={e['marketing_superado']} "
                  f"reserva={e['reserva_presente']}")
    resumo("TURNO 6 (conversa nova)", t6)
    resumo("RELEITURA (cena fixa)", rel)
    json.dump({"turno6": t6, "releitura": rel},
              open(SCRATCH / "taxa_achado23.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print(f"\ngravado em {SCRATCH / 'taxa_achado23.json'}")
