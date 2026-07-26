"""Classifica as 75 falhas do leitor em modos, e AUDITA meu próprio diagnóstico.

O teste "o gold aparece na cena renderizada" tem falso-positivo alto para golds
curtos ("3", "18", "Sarah"): a string pode estar num fato sem relação nenhuma
com a pergunta. Aqui separo:

  metrica    — a resposta contém o gold semanticamente e o matcher recusou
               ("18th birthday" vs "18") -> o número está SUBESTIMADO
  nao_achou  — o leitor respondeu "not stated"/vazio -> provável falso-positivo
               do meu teste de presença (gold coincidente na cena)
  errou      — resposta específica e diferente do gold -> falha real de leitura
               (escolha de versão errada, contagem, agregação)
"""
import json
import re
import sys

REPO = "/media/loterio/workspace/workspace/research/scene-memory"
sys.path.insert(0, REPO)

from scene_memory.eval.e2e import substring_match_relaxed

NAO_ACHOU = re.compile(
    r"\bnot stated\b|\bnot mentioned\b|\bnot provided\b|\bunknown\b|"
    r"\bno information\b|\bnot enough\b|\bnot specified\b|\bnot in the\b", re.I)
GOLD_CURTO_MAX_CHARS = 4          # "3", "18", "two" — presença é quase sorteio

with open(f"{REPO}/results/diagnostico_leitor_subset.json", encoding="utf-8") as handle:
    records = json.load(handle)["registros"]


def eh_quase_acerto(answer: str, gold: str) -> bool:
    """O gold aparece como PREFIXO de um token da resposta ('18' em '18th'), ou
    todos os tokens do gold estão na resposta em outra ordem/flexão."""
    answer_lower, gold_lower = answer.lower(), str(gold).lower()
    if gold_lower in answer_lower:                 # substring literal presente
        return True
    gold_tokens = re.findall(r"[^\W_]+", gold_lower)
    answer_tokens = re.findall(r"[^\W_]+", answer_lower)
    if not gold_tokens:
        return False
    return all(any(token.startswith(gold_token) or gold_token.startswith(token)
                   for token in answer_tokens)
               for gold_token in gold_tokens)


modos = {"metrica": [], "nao_achou": [], "errou": []}
golds_curtos = 0
for record in records:
    answer = record["answer_64"].strip()
    gold = str(record["gold"])
    if len(gold) <= GOLD_CURTO_MAX_CHARS:
        golds_curtos += 1
    if eh_quase_acerto(answer, gold) and not substring_match_relaxed(answer, gold):
        modos["metrica"].append(record)
    elif NAO_ACHOU.search(answer) or not answer:
        modos["nao_achou"].append(record)
    else:
        modos["errou"].append(record)

total = len(records)
print(f"75 falhas do leitor (cena 'carrega' o gold), classificadas:\n")
for modo, items in modos.items():
    por_categoria = {}
    for record in items:
        por_categoria[record["category"]] = por_categoria.get(record["category"], 0) + 1
    detalhe = " ".join(f"{cat.replace('single-session-', 'ss-')}={count}"
                       for cat, count in sorted(por_categoria.items()))
    print(f"  {modo:<10} {len(items):>3}/{total} ({len(items)/total:>5.1%})  {detalhe}")
print(f"\n  golds com <= {GOLD_CURTO_MAX_CHARS} chars (presença na cena é quase "
      f"sorteio): {golds_curtos}/{total}")

print("\nExemplos de 'metrica' (resposta certa, matcher recusou):")
for record in modos["metrica"][:5]:
    print(f"  gold={str(record['gold'])[:40]!r}  resp={record['answer_64'].strip()[:60]!r}")

print("\nExemplos de 'errou' (falha real de leitura):")
for record in modos["errou"][:5]:
    print(f"  [{record['category'][:18]}] {record['query'][:60]}")
    print(f"     gold={str(record['gold'])[:40]!r}  resp={record['answer_64'].strip()[:55]!r}")
