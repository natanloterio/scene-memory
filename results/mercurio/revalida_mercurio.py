"""Reingere o cenário Mercúrio do zero e revalida, comparando com a rodada 1.

A pergunta que isto responde: os achados de ESCRITA da rodada 1 (a entidade
`projeto mercúário`, a colisão no slot `orçamento inicial aprovado`, a reserva
em quatro sujeitos) são propriedade do cenário ou acidente de uma extração?
n=1 não distingue.
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

S = Path("/tmp/claude-1000/-media-loterio-workspace-workspace-research-scene-memory"
         "/d6e6e6dd-b821-4651-9485-49f9c3b89b2d/scratchpad")
sys.path.insert(0, str(S))
from perguntas_mercurio import PERGUNTAS, TODOS                    # noqa: E402

BASE = "http://127.0.0.1:8000"


def http(rota: str, corpo=None) -> dict:
    if corpo is None:
        req = urllib.request.Request(f"{BASE}{rota}")
    else:
        req = urllib.request.Request(
            f"{BASE}{rota}", data=json.dumps(corpo).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.loads(r.read().decode("utf-8"))


def reiniciar() -> dict:
    req = urllib.request.Request(f"{BASE}/reiniciar", data=b"", method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def marcadores(cena: dict) -> dict:
    """Os sinais que a rodada 1 encontrou, para conferir na rodada 2."""
    sujeitos = {v["sujeito"] for v in cena.values()}
    inicial = next((v for k, v in cena.items()
                    if v["relacao"] == "orçamento inicial aprovado"), None)
    reserva = {k: v["valor_atual"] for k, v in cena.items()
               if "reserva" in (k + json.dumps(v, ensure_ascii=False)).lower()
               and ("reserva" in v["relacao"].lower()
                    or "reserva" in v["sujeito"].lower()
                    or "aporte" in v["relacao"].lower())}
    return {
        "n_slots": len(cena),
        "entidade_com_grafia_corrompida": sorted(
            s for s in sujeitos if "merc" in s.lower() and "mercúrio" not in s.lower()),
        "sujeitos_de_reserva": sorted({v["sujeito"] for k, v in cena.items()
                                       if "reserva" in v["relacao"].lower()
                                       or "reserva" in v["sujeito"].lower()
                                       or "aporte" in v["relacao"].lower()}),
        "registros_de_reserva": reserva,
        "slot_orcamento_inicial": None if inicial is None else {
            "valor_atual": inicial["valor_atual"],
            "superados": [h["valor"] for h in inicial.get("historico", [])],
            "colidiu": "aporte" in (inicial["valor_atual"] or "").lower(),
        },
    }


# --- rodada 1: o que está na tela agora -------------------------------------
antes = http("/estado")
turnos = [r["pergunta"] for r in antes["historico"] if not r["consultou"]]
m1 = marcadores(antes["cena"])
print(f"RODADA 1 (atual): {m1['n_slots']} slots, {len(turnos)} turnos assertivos")
print(f"  entidade corrompida : {m1['entidade_com_grafia_corrompida'] or 'nenhuma'}")
print(f"  sujeitos de reserva : {m1['sujeitos_de_reserva']}")
print(f"  colisão no inicial  : {m1['slot_orcamento_inicial']}")
print(flush=True)

# --- rodada 2: reingerir do zero --------------------------------------------
print("reingerindo…", flush=True)
reiniciar()
for i, texto in enumerate(turnos, 1):
    t = time.monotonic()
    http("/turno", {"texto": texto})
    print(f"  turno {i}/{len(turnos)} ({time.monotonic()-t:.1f}s)", flush=True)

depois = http("/estado")
m2 = marcadores(depois["cena"])
print(f"\nRODADA 2 (nova):  {m2['n_slots']} slots")
print(f"  entidade corrompida : {m2['entidade_com_grafia_corrompida'] or 'nenhuma'}")
print(f"  sujeitos de reserva : {m2['sujeitos_de_reserva']}")
print(f"  colisão no inicial  : {m2['slot_orcamento_inicial']}")

chaves1, chaves2 = set(antes["cena"]), set(depois["cena"])
print(f"\nslots só na rodada 1: {sorted(chaves1 - chaves2) or 'nenhum'}")
print(f"slots só na rodada 2: {sorted(chaves2 - chaves1) or 'nenhum'}")
divergentes = [k for k in chaves1 & chaves2
               if antes["cena"][k]["valor_atual"] != depois["cena"][k]["valor_atual"]]
print(f"slots com valor corrente diferente: {divergentes or 'nenhum'}", flush=True)

# --- validação --------------------------------------------------------------
print("\n=== 20 perguntas ===", flush=True)
linhas = []
for i, (q, esperado, tokens, modo) in enumerate(PERGUNTAS, 1):
    reg = http("/turno", {"texto": q})["registro"]
    obtido = (reg["resposta"] or "").strip()
    casa = (all if modo == TODOS else any)(t in obtido.lower() for t in tokens)
    linhas.append({"n": i, "pergunta": q, "esperado": esperado,
                   "obtido": obtido, "casa": bool(casa),
                   "escreveu": reg["fatos_extraidos"]})
    print(f"[{i:>2}] {'OK ' if casa else 'XX '} {q}", flush=True)
    if not casa:
        print(f"      esperado: {esperado}")
        print(f"      obtido  : {obtido[:400]}", flush=True)

acertos = sum(l["casa"] for l in linhas)
print(f"\n=== RODADA 2: {acertos}/20 (rodada 1 foi 18/20) ===")
print(f"perguntas que escreveram na memória: "
      f"{[l['n'] for l in linhas if l['escreveu']] or 'nenhuma'}")
json.dump({"marcadores_rodada1": m1, "marcadores_rodada2": m2,
           "cena_rodada2": depois["cena"], "respostas_rodada2": linhas},
          open(S / "revalidacao_mercurio.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print(f"gravado em {S / 'revalidacao_mercurio.json'}")
