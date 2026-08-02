#!/usr/bin/env python3
"""Tarefa 0.2 — gabaritos que nenhum sistema pode satisfazer, nas CINCO categorias.

Zero chamadas de modelo: codigo sobre os dados (as 422 do lme_heldout_s) mais o
arquivo ja' gravado resultados_benchmark_completo.json, que traz os DOIS
criterios por pergunta.

Previsao em previsao_gabaritos_impossiveis.json, commitada ANTES.

PRE-REGISTRADO (previsao commitada antes de rodar):
  P1 is_rubric_gold          congelado
  P2 is_unsatisfiable_gold   congelado
  P3 trava_de_contiguidade   NOVO — alarme, nao conta final
  P4 corretor=true & matcher=false   empirico, arm k=5/600
  P5 corretor=false & matcher=true   empirico, mesmo arm

DESCRITIVO POS-HOC (escrito DEPOIS de ver P1..P5, marcado como tal; descreve o
que a leitura manual encontrou, nao serve de barra para nada):
  D1 gabarito de abstencao (`_abs`)
  D2 gabarito com moldura ("padded"): >6 palavras, fora de P1/P2/abs
  D3 composicao das discordancias P4
  D4 quanto `obj_match` (ja' existe no repositorio) resgataria
  D5 acerto do arm recomputado sem as classes estruturalmente impossiveis
"""
from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from scene_memory import datasets  # noqa: E402
from scene_memory.eval.e2e import (  # noqa: E402
    _SENTENCE_SPLIT, _norm, is_rubric_gold, is_unsatisfiable_gold, obj_match,
    substring_match_relaxed)

CATEGORIAS = ["multi-session", "temporal-reasoning", "single-session-user",
              "single-session-assistant", "single-session-preference"]


VEREDITO = {
    "B1_concentracao": {
        "barra": ("H1 morre se single-session-user E single-session-assistant tiverem, "
                  "AS DUAS, mais de 15% de perguntas com corretor=true e matcher=false"),
        "medido": "single-session-user 12/70 = 17,1% | single-session-assistant 13/56 = 23,2%",
        "resultado": "FALSIFICADA",
        "o_que_isso_obriga": [
            "O artefato NAO esta' concentrado em temporal e preferencia. A regua",
            "subestima em TODAS as cinco categorias, e mais na que parecia mais",
            "saudavel: single-session-assistant, 89% pelo corretor e 66% pelo matcher.",
            "Excluir gabaritos nao conserta isso — em single-session-assistant nenhum",
            "predicado estrutural flagra nada (P1=P2=abs=0) e ainda assim 13 respostas",
            "certas foram recusadas. O conserto e' de COMPARADOR, nao de lista de",
            "exclusao."]},
    "B2_preferencia_e_regua": {
        "barra": "H3 morre se o corretor LLM aprovar MENOS de 40% das 30 de preferencia",
        "medido": "corretor aprovou 17% (5 de 30); matcher aprovou 10% (3 de 30)",
        "resultado": "FALSIFICADA",
        "o_que_isso_obriga": [
            "Os 17% nao sao explicados pela regua sozinha. Lendo as respostas do arm:",
            "para 'Do you have any tips for getting around Tokyo?' o leitor respondeu",
            "'Suica card'; para 'What should I serve for dinner this weekend?',",
            "'Veggie-Packed Pasta Primavera'. O gabarito pede uma RECOMENDACAO moldada",
            "pela preferencia; o leitor esta' instruido a devolver so' o valor. E'",
            "genero errado, e nenhum juiz conserta isso. Excluir a categoria esconderia",
            "uma falha real e barata de arrumar."]},
    "B3_a_generalizacao_acrescenta": {
        "barra": ("H2 morre se P3 flagar MENOS de 40 em temporal-reasoning, ou se em "
                  "multi-session P3 for subconjunto de P2"),
        "medido": ("temporal 40 (P2 sozinho da' 34) | multi-session 16, dos quais 14 "
                   "fora de P2"),
        "resultado": "SOBREVIVEU, mas a clausula temporal passou por UMA pergunta — "
                     "dentro do piso de ruido declarado; nao trato isso como conclusao. "
                     "A clausula multi-session sobreviveu com folga (14 casos novos).",
        "o_que_P3_de_fato_achou": [
            "P3 nao descobriu um mecanismo novo: dos 63 flagados, 34 ja' eram P2, 23 sao",
            "gabarito de ABSTENCAO e 1 e' falso positivo conhecido ('Dr. Arati",
            "Prabhakar', que o proprio docstring avisava). Os 5 restantes sao gabaritos",
            "de enumeracao. O achado util foi lateral: a classe de abstencao, que P3",
            "pegou de rebote e que nenhum predicado congelado cobria.",
            "P3 tambem VAZA: 80ec1f4f_abs ('0. You did not mention visitng any museum in",
            "December') escapa porque a quebra de frase ignora digito solto, e e'",
            "igualmente impossivel."]},
    "previsoes_que_erraram": [
        "P3 em single-session-preference: previ 28 (faixa 20-30), deu 0. Motivo: o",
        "gabarito-regua tem virgulas, entao a primeira frase contem alguma fatia que o",
        "proprio matcher aceita e P3 nao dispara. A regua e' impossivel por OUTRA razao",
        "(P1 pega as 30), nao por contiguidade.",
        "P3 em single-session-assistant: previ 8 (faixa 2-20), deu 1 — e esse 1 e' falso",
        "positivo. A categoria nao tem gabarito de duas frases.",
        "P4 em single-session-assistant: previ 3-18%, deu 23,2%. Foi o erro que",
        "falsificou B1.",
        "P1 e P2 sairam exatos (30/0/0/0/0 e 34/2/0/0/0), como previsto — eram",
        "regressao de predicado congelado, nao descoberta."],
}

RECOMENDACAO = {
    "1_excluir_de_qualquer_numero_de_substring": {
        "quais": "as 36 de alternativa-na-2a-frase + as 24 de abstencao = 60 das 422 (14%)",
        "por_categoria": {"multi-session": 14, "temporal-reasoning": 40,
                          "single-session-user": 6, "single-session-assistant": 0,
                          "single-session-preference": 0},
        "argumento": [
            "Sao impossiveis por CONSTRUCAO, nao por dificuldade. Nas 36, o gabarito",
            "afirma a resposta e o matcher recusa essa mesma resposta. Nas 24 de",
            "abstencao, a unica coisa que o matcher aceita e' a frase explicativa",
            "inteira — mediana de 14 palavras, com os erros de digitacao do proprio",
            "gabarito ('you did not mention how many paged do you have left'). Nenhuma",
            "passou no matcher neste braco: 0 de 24.",
            "Elas nao medem sistema; medem regua. Mantidas na conta, elas so' abaixam",
            "todo braco pelo mesmo tanto, o que parece inofensivo — mas nao e': elas",
            "estao concentradas em temporal (40 de 133), justamente a categoria que",
            "esta' sendo comparada com as outras."],
        "como_publicar": [
            "LADO A LADO, nunca substituindo. Todo numero ja' publicado foi medido com",
            "as 422 e tem que continuar reproduzivel. A linha nova e' 'sem as",
            "impossiveis', com o n declarado. Neste braco (k=5/600): matcher 38,6% ->",
            "48,2%; corretor 52,8% -> 60,8%.",
            "O gate ja' existe no repositorio (`is_unscoreable_gold`) e e' usado em",
            "scene_memory/eval/sq_reader.py — mas NENHUM script de",
            "results/extractor_experiment/ o chama. E' onde todo numero publicado do",
            "projeto e' produzido."]},
    "2_pontuar_a_parte_com_juiz_declarado": {
        "quais": "as 30 de single-session-preference (regua) e as 24 de abstencao",
        "argumento": [
            "Regua e abstencao sao perguntas legitimas — 'o sistema recomenda coisa",
            "coerente com a preferencia?' e 'o sistema sabe quando calar?' — e ambas so'",
            "sao verificaveis por juiz. Viram DUAS metricas com nome proprio, com o juiz",
            "declarado no relatorio, e nao entram na media com as outras.",
            "NAO excluir a preferencia e esquece-la: a barra B2 falsificou 'e' so' a",
            "regua'. O corretor tambem so' aprova 17%, e o motivo esta' na resposta, nao",
            "no gabarito — o leitor devolve um valor curto ('Suica card') onde se pedia",
            "uma recomendacao. Isso e' uma falha de sistema, barata, e a exclusao a",
            "esconderia. E' a unica categoria que nunca foi tocada, e agora se sabe por",
            "onde comecar."]},
    "3_nao_excluir_as_molduras_consertar_o_comparador": {
        "quais": "49 gabaritos que embrulham a resposta numa frase (ssa 20, temporal 20, multi 8, ssu 1)",
        "argumento": [
            "Aqui o gabarito esta' certo e a resposta esta' certa; quem erra e' o",
            "comparador, que so' testa gabarito-dentro-da-resposta e nunca o contrario.",
            "'38' contra 'gold: 38 subjects' e' recusado. Excluir seria jogar fora",
            "pergunta boa.",
            "O conserto ja' existe no repositorio: `obj_match` (e2e.py) faz contencao",
            "bidirecional para gabarito curto. Ele resgataria 28 das 422 respostas que o",
            "matcher recusou, e o corretor LLM concorda com 24 dessas 28 — ou seja, o",
            "resgate e' quase todo legitimo.",
            "MAS: trocar o comparador muda TODO numero historico. Nao fazer isso na",
            "mesma rodada de nenhum tratamento, e medir a troca como um braco proprio,",
            "com previsao antes."]},
    "4_o_que_esta_auditoria_proibe": [
        "Comparar bracos por matcher em single-session-assistant: 23% das perguntas ali",
        "tem resposta certa recusada e nenhum predicado estrutural flagra nada.",
        "Concluir que a lista de exclusao resolve o problema da regua. B1 caiu: o",
        "desacordo e' de 9% a 23% em TODAS as categorias, inclusive nas limpas."],
}

CLASSIFICACAO = {
    "legenda": {
        "a": "o comparador nao alcanca — existe resposta certa, e nenhuma forma "
             "razoavel dela passa no substring_match_relaxed",
        "b": "o gabarito e' regua e nao resposta",
        "c": "o gabarito e' ambiguo ou esta' errado"},
    "multi-session": {
        "n": 133,
        "a_estrutural": {"n": 14, "de_que": "2 alternativa-na-2a-frase + 12 abstencao"},
        "a_por_moldura": {"n": 8, "de_que": "gabarito embrulha a resposta numa frase"},
        "a_por_enumeracao": {
            "n": 3,
            "de_que": "gabarito de contagem que so' aceita a LISTA, nunca o numero",
            "exemplo": "gpt4_2f8be40d — 'I attended three weddings. The couples were "
                       "Rachel and Mike, Emily and Sarah, and Jen and Tom.' A resposta "
                       "'three' e' recusada; qualquer resposta que contenha 'Emily and "
                       "Sarah' passa, ate' com a contagem errada. Furo nos DOIS sentidos."},
        "b": {"n": 0},
        "c": {"n": 1,
              "exemplo": "80ec1f4f_abs — gabarito '0. You did not mention visitng any "
                         "museum in December' responde 0 E declara insuficiencia na "
                         "mesma linha; nao da' para saber qual comportamento e' o certo."}},
    "temporal-reasoning": {
        "n": 133,
        "a_estrutural": {"n": 40, "de_que": "34 alternativa-na-2a-frase + 6 abstencao"},
        "a_por_moldura": {"n": 20},
        "b": {"n": 0},
        "c": {"n": 0,
              "observacao": "as 34 de '18 days. 19 days (including the last day) is also "
                            "acceptable' sao ambiguidade da PERGUNTA (contar o ultimo dia "
                            "ou nao) que o gabarito resolve bem e o comparador destroi. "
                            "Conto como (a), nao como (c): o gabarito esta' certo."}},
    "single-session-user": {
        "n": 70,
        "a_estrutural": {"n": 6, "de_que": "6 abstencao"},
        "a_por_moldura": {"n": 1},
        "b": {"n": 0},
        "c": {"n": 0,
              "observacao": "10 das 12 discordancias tem a resposta CONTIDA no gabarito "
                            "('University of Melbourne' contra 'University of Melbourne in "
                            "Australia'). Gabarito super-especificado, nao errado."}},
    "single-session-assistant": {
        "n": 56,
        "a_estrutural": {"n": 0},
        "a_por_moldura": {"n": 20,
                          "exemplo": "0e5e2d1a — gold '38 subjects', resposta '38': "
                                     "recusada. 4baee567 — gold 'The Chiefs played the "
                                     "Jaguars 12 times at Arrowhead Stadium', resposta "
                                     "'12': recusada."},
        "b": {"n": 0},
        "c": {"n": 0},
        "nota": "NENHUM gabarito impossivel por construcao, e mesmo assim a maior "
                "discordancia de regua das cinco (23%). E' o contraexemplo que mata a "
                "ideia de resolver isso com lista de exclusao."},
    "single-session-preference": {
        "n": 30,
        "a_estrutural": {"n": 0},
        "b": {"n": 30, "de_que": "todas — mediana de 58 palavras, 'The user would prefer "
                                 "responses that...'; descrevem propriedades de uma boa "
                                 "resposta, nao uma resposta"},
        "c": {"n": 0},
        "nota": "o corretor LLM tambem so' aprova 17%, e a leitura das respostas mostra "
                "genero errado do leitor (valor curto onde se pedia recomendacao)."},
}


def frases(gold) -> list[str]:
    return [p.strip() for p in _SENTENCE_SPLIT.split(str(gold).strip()) if p.strip()]


def alternativas(gold) -> list[str]:
    """As mesmas fatias que `substring_match_relaxed` aceita."""
    texto = str(gold)
    return [a for a in [texto] + re.split(r"\bor\b|/|\(|\)|;|,", texto) if _norm(a)]


def menor_alternativa(gold) -> int:
    return min(len(_norm(a).split()) for a in alternativas(gold))


def trava_de_contiguidade(gold) -> bool:
    """P3: gabarito com >=2 frases cuja PRIMEIRA frase o proprio matcher recusa.

    Para passar, a resposta tem que atravessar a fronteira de frase. Alarme com
    falso positivo conhecido: gabarito de enumeracao tem conteudo obrigatorio na
    segunda frase e nao e' impossivel."""
    partes = frases(gold)
    if len(partes) < 2:
        return False
    return not substring_match_relaxed(partes[0], str(gold))


def eh_abstencao(qid: str) -> bool:
    return qid.endswith("_abs")


def eh_moldura(qid: str, gold) -> bool:
    """D2: gabarito que embrulha a resposta numa frase ('38 subjects', 'The
    recommended ratio is 1:10, meaning...'). Nao e' impossivel — e' impossivel
    para uma resposta CONCISA, porque o matcher so' testa gabarito dentro da
    resposta, nunca o contrario."""
    texto = str(gold)
    return (not eh_abstencao(qid) and not is_rubric_gold(texto)
            and not is_unsatisfiable_gold(texto) and len(texto.split()) > 6)


def main() -> None:
    exemplos = {e.id: e for e in datasets.load("lme_heldout_s")}
    arm = {r["id"]: r for r in json.loads(
        (HERE / "resultados_benchmark_completo.json").read_text(encoding="utf-8"))}

    def impossivel_estrutural(qid: str) -> bool:
        gold = str(exemplos[qid].gold_answer)
        return is_rubric_gold(gold) or is_unsatisfiable_gold(gold) or eh_abstencao(qid)

    saida = {
        "o_que_e": "auditoria de gabaritos impossiveis nas 5 categorias do lme_heldout_s",
        "veredito_das_barras": VEREDITO,
        "classificacao_manual": CLASSIFICACAO,
        "recomendacao": RECOMENDACAO,
        "arm_do_desacordo": ("k=5 / orcamento 600 / vertex:gemini-3-flash-preview "
                             "(resultados_benchmark_completo.json) — UM braco so'; "
                             "mede desacordo de regua, NUNCA teto de sistema"),
        "por_categoria": {},
    }

    for cat in CATEGORIAS:
        ids = [i for i, e in exemplos.items() if e.category == cat]
        golds = {i: str(exemplos[i].gold_answer) for i in ids}
        p1 = sorted(i for i in ids if is_rubric_gold(golds[i]))
        p2 = sorted(i for i in ids if is_unsatisfiable_gold(golds[i]))
        p3 = sorted(i for i in ids if trava_de_contiguidade(golds[i]))
        ab = sorted(i for i in ids if eh_abstencao(i))
        mold = sorted(i for i in ids if eh_moldura(i, golds[i]))
        p3_novo = sorted(set(p3) - set(p2) - set(p1))

        no_arm = [i for i in ids if i in arm]
        p4 = sorted(i for i in no_arm
                    if arm[i]["certo_corretor"] and not arm[i]["certo_matcher"])
        p5 = sorted(i for i in no_arm
                    if not arm[i]["certo_corretor"] and arm[i]["certo_matcher"])
        p4_p2 = [i for i in p4 if is_unsatisfiable_gold(golds[i])]
        p4_ab = [i for i in p4 if eh_abstencao(i)]
        p4_dentro = [i for i in p4 if i not in p4_p2 and i not in p4_ab
                     and _norm(arm[i]["resposta"])
                     and _norm(arm[i]["resposta"]) in _norm(golds[i])]
        p4_resto = [i for i in p4 if i not in p4_p2 and i not in p4_ab
                    and i not in p4_dentro]
        resgate = [i for i in no_arm if not arm[i]["certo_matcher"]
                   and obj_match(arm[i]["resposta"], golds[i])]

        limpos = [i for i in no_arm if not impossivel_estrutural(i)]

        def taxa(sel, criterio):
            return None if not sel else round(
                100 * sum(arm[i][criterio] for i in sel) / len(sel), 1)

        saida["por_categoria"][cat] = {
            "n": len(ids),
            "gold_palavras_mediana": statistics.median(len(g.split()) for g in golds.values()),
            "PRE_REGISTRADO": {
                "P1_regua": {"n": len(p1), "ids": p1[:12]},
                "P2_alternativa_2a_frase": {"n": len(p2), "ids": p2[:12]},
                "P3_trava_contiguidade": {
                    "n": len(p3), "novos_alem_de_P1P2": len(p3_novo),
                    "dos_quais_abstencao": sum(eh_abstencao(i) for i in p3),
                    "ids_novos": p3_novo[:14]},
                "P4_corretor_sim_matcher_nao": {
                    "n": len(p4), "pct": round(100 * len(p4) / len(no_arm), 1),
                    "ids": p4[:14]},
                "P5_corretor_nao_matcher_sim": {
                    "n": len(p5), "pct": round(100 * len(p5) / len(no_arm), 1),
                    "ids": p5[:14]},
            },
            "DESCRITIVO_POS_HOC": {
                "D1_abstencao": {
                    "n": len(ab),
                    "passaram_no_matcher_neste_arm": sum(arm[i]["certo_matcher"]
                                                         for i in ab if i in arm),
                    "menor_alternativa_aceita_mediana_palavras":
                        None if not ab else statistics.median(menor_alternativa(golds[i]) for i in ab),
                    "ids": ab},
                "D2_moldura": {"n": len(mold), "ids": mold[:14]},
                "D3_composicao_do_P4": {
                    "P2": len(p4_p2), "abstencao": len(p4_ab),
                    "resposta_contida_no_gold": len(p4_dentro), "resto": len(p4_resto)},
                "D4_obj_match_resgataria": {
                    "n": len(resgate),
                    "corretor_concorda": sum(arm[i]["certo_corretor"] for i in resgate)},
                "D5_acerto_do_arm": {
                    "com_tudo": {"n": len(no_arm), "matcher": taxa(no_arm, "certo_matcher"),
                                 "corretor": taxa(no_arm, "certo_corretor")},
                    "sem_as_impossiveis": {"n": len(limpos),
                                           "excluidas": len(no_arm) - len(limpos),
                                           "matcher": taxa(limpos, "certo_matcher"),
                                           "corretor": taxa(limpos, "certo_corretor")}},
            },
        }

    todos = list(arm)
    limpos = [i for i in todos if not impossivel_estrutural(i)]
    saida["total"] = {
        "n": len(todos),
        "impossiveis_estruturais": len(todos) - len(limpos),
        "matcher_com_tudo": round(100 * sum(arm[i]["certo_matcher"] for i in todos) / len(todos), 1),
        "corretor_com_tudo": round(100 * sum(arm[i]["certo_corretor"] for i in todos) / len(todos), 1),
        "matcher_sem_impossiveis": round(100 * sum(arm[i]["certo_matcher"] for i in limpos) / len(limpos), 1),
        "corretor_sem_impossiveis": round(100 * sum(arm[i]["certo_corretor"] for i in limpos) / len(limpos), 1),
    }

    (HERE / "resultados_gabaritos_impossiveis.json").write_text(
        json.dumps(saida, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"{'categoria':<28}{'n':>5}{'P1':>4}{'P2':>4}{'P3':>4}{'abs':>5}"
          f"{'mold':>6}{'P4':>4}{'P5':>4}{'mat':>6}{'cor':>6}{'mat*':>6}{'cor*':>6}")
    for cat in CATEGORIAS:
        d = saida["por_categoria"][cat]
        pre, pos = d["PRE_REGISTRADO"], d["DESCRITIVO_POS_HOC"]
        limpo = pos["D5_acerto_do_arm"]["sem_as_impossiveis"]
        def pct(valor):
            return "   n/a" if valor is None else f"{valor:>5.0f}%"

        print(f"{cat:<28}{d['n']:>5}{pre['P1_regua']['n']:>4}"
              f"{pre['P2_alternativa_2a_frase']['n']:>4}"
              f"{pre['P3_trava_contiguidade']['n']:>4}"
              f"{pos['D1_abstencao']['n']:>5}{pos['D2_moldura']['n']:>6}"
              f"{pre['P4_corretor_sim_matcher_nao']['n']:>4}"
              f"{pre['P5_corretor_nao_matcher_sim']['n']:>4}"
              f"{pct(pos['D5_acerto_do_arm']['com_tudo']['matcher'])}"
              f"{pct(pos['D5_acerto_do_arm']['com_tudo']['corretor'])}"
              f"{pct(limpo['matcher'])}{pct(limpo['corretor'])}")
    t = saida["total"]
    print(f"\nTOTAL 422: impossiveis estruturais {t['impossiveis_estruturais']} "
          f"| matcher {t['matcher_com_tudo']}% -> {t['matcher_sem_impossiveis']}% "
          f"| corretor {t['corretor_com_tudo']}% -> {t['corretor_sem_impossiveis']}%")


if __name__ == "__main__":
    main()
