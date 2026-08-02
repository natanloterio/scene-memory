#!/usr/bin/env python3
"""2.2 — o erro do PROPRIO roteador, cortado por rota. Custo ZERO.

Nao roda braco nenhum. Os bracos que dao as duas rotas ja rodaram nas MESMAS
perguntas de forma GLOBAL (aplicados a categoria inteira, nao ao subconjunto que
uma regra escolheria). Por isso da' para simular o despacho e ler, para cada
pergunta, o resultado da rota que ela teria tomado E o da rota que ela nao
tomou.

As regras e as regras de leitura estao congeladas em
`previsao_roteador_confusao.json`, commitada antes desta rodada.

Uso: /home/loterio/anaconda3/bin/python3 .../roteador_confusao.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from olhar_multissessao import carregar  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402

PREVISAO = json.loads((HERE / "previsao_roteador_confusao.json").read_text(encoding="utf-8"))
REGRAS = PREVISAO["as_regras_do_roteador_congeladas_aqui"]

R_CONTAGEM = re.compile(REGRAS["R_contagem"]["regex"], re.I)
R_TEMPORAL = re.compile(REGRAS["R_temporal"]["regex"], re.I)

OURO_CONTAGEM = re.compile(r"\d+([.,]\d+)?( ?(times?|x))?$", re.I)
OURO_TEMPORAL = re.compile(
    r"(19|20)\d\d|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b"
    r"|\b\d{1,2}/\d{1,2}\b|\b\d+ ?(day|week|month|year|hour|minute)s?\b", re.I)

SINGLE = ("single-session-user", "single-session-assistant", "single-session-preference")


def ouro_de_contagem(ouro: str) -> bool:
    return bool(OURO_CONTAGEM.fullmatch(str(ouro).strip().rstrip(".")))


def ouro_de_tempo(ouro: str) -> bool:
    return bool(OURO_TEMPORAL.search(str(ouro)))


def pct(a: int, b: int) -> str:
    return f"{a/b:>4.0%}" if b else "  — "


class Braco:
    """Um lado de uma rota: acerto por pergunta pelos DOIS criterios."""

    def __init__(self, nome, certo, respostas, ouro, sem_linha=None):
        self.nome = nome
        self.certo = {q: bool(v) for q, v in certo.items()}
        self.sem_linha = sem_linha
        if respostas:
            self.matcher = {q: match(respostas[q], ouro[q]) for q in respostas}
        else:
            self.matcher = None


def carregar_bracos(exemplos):
    ouro = {q: str(e.gold_answer) for q, e in exemplos.items()}
    ler = lambda n: json.loads((HERE / n).read_text(encoding="utf-8"))

    enum_ms = ler("resultados_enumerar_v2.json")
    enum_s = ler("resultados_enumerar_outras_v2.json")
    datas_ms = ler("resultados_sonda_datas_multi-session.json")
    datas_tr = ler("resultados_sonda_datas_temporal-reasoning.json")
    varr = ler("resultados_varredura_k.json")

    b = {}
    for rot, d in (("multi-session", enum_ms), ("as_156_single", enum_s)):
        for lado in ("base1024", "enumerar"):
            b[f"enumerar|{rot}|{lado}"] = Braco(
                f"{lado}@{rot}", d[lado]["certo"], d[lado]["respostas"], ouro,
                d[lado].get("sem_linha_answer"))
    for rot, d in (("multi-session", datas_ms), ("temporal-reasoning", datas_tr)):
        b[f"datado|{rot}|alvo"] = Braco(f"datado@{rot}", d["por_pergunta"],
                                        d["respostas"], ouro)
    for cat in ("multi-session", "temporal-reasoning"):
        for cel, lado in ((f"{cat}|k=10|2000", "k10_2000"), (f"{cat}|k=5|600", "k5_600")):
            b[f"varredura|{cat}|{lado}"] = Braco(
                f"{lado}@{cat}", varr[cel]["por_pergunta"], None, ouro)
    return b


def delta(alvo: Braco, base: Braco, ids):
    a = sum(alvo.certo[q] for q in ids)
    z = sum(base.certo[q] for q in ids)
    linha = {"n": len(ids), "alvo_corretor": a, "base_corretor": z, "delta_corretor": a - z}
    if alvo.matcher is not None and base.matcher is not None:
        am = sum(alvo.matcher[q] for q in ids)
        zm = sum(base.matcher[q] for q in ids)
        linha |= {"alvo_matcher": am, "base_matcher": zm, "delta_matcher": am - zm}
    else:
        linha |= {"alvo_matcher": None, "base_matcher": None, "delta_matcher": None,
                  "nota": "sem respostas guardadas — so' o corretor existe nesta celula"}
    return linha


def main() -> None:
    exemplos, notas, _ = carregar()
    bracos = carregar_bracos(exemplos)
    saida = {"o_que_e": "tabela de confusao do roteador de forma de pergunta (passo 2.2)",
             "custo": "zero chamadas — recorte do cache"}

    perg = {q: str(e.query) for q, e in exemplos.items()}
    cat = {q: notas[q]["categoria"] for q in exemplos}
    disp_c = {q: bool(R_CONTAGEM.search(perg[q])) for q in exemplos}
    disp_t = {q: bool(R_TEMPORAL.search(perg[q])) for q in exemplos}

    # ---------- 1. quantas cada regra captura ----------
    cats = ["multi-session", "temporal-reasoning", *SINGLE]
    captura = {}
    for nome, disp in (("R_contagem", disp_c), ("R_temporal", disp_t)):
        por_cat = {c: {"total": sum(1 for q in exemplos if cat[q] == c),
                       "capturadas": sum(1 for q in exemplos if cat[q] == c and disp[q])}
                   for c in cats}
        captura[nome] = {"nas_422": sum(disp.values()), "por_categoria": por_cat}
    ambas = [q for q in exemplos if disp_c[q] and disp_t[q]]
    nenhuma = [q for q in exemplos if not disp_c[q] and not disp_t[q]]
    captura["as_duas_regras_na_mesma_pergunta"] = {
        "n": len(ambas),
        "por_categoria": {c: sum(1 for q in ambas if cat[q] == c) for c in cats}}
    captura["nenhuma_regra"] = {
        "n": len(nenhuma),
        "por_categoria": {c: sum(1 for q in nenhuma if cat[q] == c) for c in cats}}
    saida["1_quantas_cada_regra_captura"] = captura

    print("=" * 92)
    print("1. QUANTAS PERGUNTAS CADA REGRA CAPTURA  (regex congelada na previsao)\n")
    print(f"  {'categoria':<28}{'total':>7}{'R_contagem':>13}{'R_temporal':>13}{'as duas':>10}{'nenhuma':>10}")
    for c in cats:
        ids = [q for q in exemplos if cat[q] == c]
        print(f"  {c:<28}{len(ids):>7}"
              f"{sum(disp_c[q] for q in ids):>8} {pct(sum(disp_c[q] for q in ids), len(ids))}"
              f"{sum(disp_t[q] for q in ids):>8} {pct(sum(disp_t[q] for q in ids), len(ids))}"
              f"{sum(1 for q in ids if disp_c[q] and disp_t[q]):>10}"
              f"{sum(1 for q in ids if not disp_c[q] and not disp_t[q]):>10}")
    print(f"  {'TODAS':<28}{len(exemplos):>7}{sum(disp_c.values()):>8} "
          f"{pct(sum(disp_c.values()), len(exemplos))}"
          f"{sum(disp_t.values()):>8} {pct(sum(disp_t.values()), len(exemplos))}"
          f"{len(ambas):>10}{len(nenhuma):>10}")

    # ---------- 2. a confusao: disparou x acerto nas DUAS rotas ----------
    print("\n" + "=" * 92)
    print("2. A CONFUSAO — disparou? x acerto na rota que tomou e na que NAO tomou\n")
    confusao = {}

    pares = [
        ("R_contagem -> enumerar v2", "multi-session", disp_c,
         "enumerar|multi-session|enumerar", "enumerar|multi-session|base1024",
         "k=10/2000 · categoria de casa da regra"),
        ("R_contagem -> enumerar v2", "as_156_single", disp_c,
         "enumerar|as_156_single|enumerar", "enumerar|as_156_single|base1024",
         "k=5/600 · FORA da categoria de casa"),
        ("R_temporal -> render datado", "temporal-reasoning", disp_t,
         "datado|temporal-reasoning|alvo", "varredura|temporal-reasoning|k10_2000",
         "k=10/2000 · categoria de casa da regra"),
        ("R_temporal -> render datado", "multi-session", disp_t,
         "datado|multi-session|alvo", "varredura|multi-session|k10_2000",
         "k=10/2000 · FORA da categoria de casa"),
        ("R_amplo -> k=10/2000", "multi-session", disp_c,
         "varredura|multi-session|k10_2000", "varredura|multi-session|k5_600",
         "orcamento · categoria de casa"),
        ("R_amplo -> k=10/2000", "temporal-reasoning", disp_c,
         "varredura|temporal-reasoning|k10_2000", "varredura|temporal-reasoning|k5_600",
         "orcamento · FORA da categoria de casa"),
    ]

    for regra, escopo, disp, chave_alvo, chave_base, nota in pares:
        alvo, base = bracos[chave_alvo], bracos[chave_base]
        comuns = sorted(set(alvo.certo) & set(base.certo))
        if escopo == "as_156_single":
            ids_escopo = [q for q in comuns if cat[q] in SINGLE]
        else:
            ids_escopo = [q for q in comuns if cat[q] == escopo]
        fora = len([q for q in exemplos if (cat[q] in SINGLE if escopo == "as_156_single"
                                            else cat[q] == escopo)]) - len(ids_escopo)
        cap = [q for q in ids_escopo if disp[q]]
        nao = [q for q in ids_escopo if not disp[q]]
        bloco = {"nota": nota, "n_no_escopo": len(ids_escopo), "excluidas_por_falta_de_cache": fora,
                 "CAPTUROU": delta(alvo, base, cap),
                 "NAO_CAPTUROU_e_teria_ganho_na_rota_alvo": delta(alvo, base, nao),
                 "sem_linha_answer_alvo": alvo.sem_linha, "sem_linha_answer_base": base.sem_linha}
        # corte por forma do OURO dentro das capturadas
        legit = ouro_de_contagem if "contagem" in regra or "amplo" in regra else ouro_de_tempo
        cap_ok = [q for q in cap if legit(exemplos[q].gold_answer)]
        cap_engano = [q for q in cap if not legit(exemplos[q].gold_answer)]
        bloco["CAPTUROU_e_o_ouro_bate_com_a_rota"] = delta(alvo, base, cap_ok)
        bloco["CAPTUROU_POR_ENGANO_ouro_nao_bate"] = delta(alvo, base, cap_engano)
        confusao[f"{regra} | {escopo}"] = bloco

        print(f"  {regra}   [{escopo}]  — {nota}")
        if fora:
            print(f"    {fora} perguntas fora da conta (sem as duas rotas no cache)")
        print(f"    {'celula':<44}{'n':>5}{'rota TOMADA':>13}{'rota NAO tomada':>17}{'delta':>8}")
        for rot, ch in (("CAPTUROU", "CAPTUROU"),
                        ("  das quais o ouro BATE com a rota", "CAPTUROU_e_o_ouro_bate_com_a_rota"),
                        ("  das quais CAPTURA POR ENGANO", "CAPTUROU_POR_ENGANO_ouro_nao_bate"),
                        ("NAO CAPTUROU (ficou na rota base)", "NAO_CAPTUROU_e_teria_ganho_na_rota_alvo")):
            d = bloco[ch]
            m = ("" if d["delta_matcher"] is None
                 else f"   [matcher {d['alvo_matcher']} vs {d['base_matcher']}, {d['delta_matcher']:+d}]")
            print(f"    {rot:<44}{d['n']:>5}{d['alvo_corretor']:>13}{d['base_corretor']:>17}"
                  f"{d['delta_corretor']:>+8d}{m}")
        print()
    saida["2_confusao_por_regra"] = confusao

    # ---------- 3. celulas NAO medaveis ----------
    saida["3_celulas_nao_medaveis"] = {
        "R_contagem em temporal-reasoning": "o braco enumerar NUNCA rodou em temporal. "
            f"A regra captura {captura['R_contagem']['por_categoria']['temporal-reasoning']['capturadas']} "
            "perguntas la' e nao existe cache para dizer o que acontece com elas.",
        "R_temporal nas 156 single-session": "o braco datado NUNCA rodou nas single-session. "
            f"A regra captura {sum(captura['R_temporal']['por_categoria'][c]['capturadas'] for c in SINGLE)} "
            "perguntas la' e nao existe cache para dizer o que acontece com elas.",
        "por_que_isso_importa": "sao capturas reais de um roteador real. Ficam VAZIAS, nunca zeradas."}

    print("=" * 92)
    print("3. CELULAS QUE O CACHE NAO COBRE (capturas reais, resultado desconhecido)\n")
    for k, v in saida["3_celulas_nao_medaveis"].items():
        print(f"  {k}: {v}")

    # ---------- 4. o roteador inteiro contra os globais ----------
    print("\n" + "=" * 92)
    print("4. O ROTEADOR INTEIRO CONTRA OS DOIS GLOBAIS (so' onde as duas rotas existem)\n")
    inteiro = {}
    for regra, escopo, disp, ka, kb, nota in pares:
        alvo, base = bracos[ka], bracos[kb]
        comuns = sorted(set(alvo.certo) & set(base.certo))
        ids = ([q for q in comuns if cat[q] in SINGLE] if escopo == "as_156_single"
               else [q for q in comuns if cat[q] == escopo])
        rot = sum((alvo.certo[q] if disp[q] else base.certo[q]) for q in ids)
        ga = sum(alvo.certo[q] for q in ids)
        gb = sum(base.certo[q] for q in ids)
        chave = f"{regra} | {escopo}"
        inteiro[chave] = {"n": len(ids), "roteador": rot, "sempre_alvo": ga, "sempre_base": gb,
                          "roteador_menos_melhor_global": rot - max(ga, gb)}
        print(f"  {chave:<52} n={len(ids):>4}  roteador {rot:>3} ({rot/len(ids):>4.0%})"
              f"   sempre-alvo {ga:>3}   sempre-base {gb:>3}"
              f"   roteador-melhor global {rot - max(ga, gb):+d}")
    saida["4_roteador_contra_globais"] = inteiro

    # ---------- 5. as barras ----------
    eng = sum(confusao[k]["CAPTUROU_POR_ENGANO_ouro_nao_bate"]["delta_corretor"]
              for k in confusao if k.startswith(("R_contagem -> enumerar v2 | as_156_single",
                                                 "R_temporal -> render datado | multi-session")))
    fora_casa = sum(captura["R_contagem"]["por_categoria"][c]["capturadas"]
                    for c in ["temporal-reasoning", *SINGLE])
    dentro_ms = captura["R_temporal"]["por_categoria"]["multi-session"]["capturadas"]
    barras = {
        "BARRA_PRIMARIA": {
            "texto": "as capturas POR ENGANO das duas regras custam <= 2 perguntas (delta >= -2) "
                     "=> erro do roteador imaterial, hipotese FALSIFICADA",
            "medido_delta_corretor": eng,
            "passou_a_hipotese": eng <= -3},
        "B1_vazamento": {
            "texto": "R_contagem captura < 20 fora de multi-session E R_temporal < 20 dentro de multi-session",
            "R_contagem_fora_de_multi_session": fora_casa,
            "R_temporal_dentro_de_multi_session": dentro_ms,
            "regras_vazam": not (fora_casa < 20 and dentro_ms < 20)},
        "B3_precedencia": {
            "texto": "as duas regras se sobrepoem em < 10 perguntas",
            "sobreposicao": len(ambas),
            "precedencia_e_problema": len(ambas) >= 10},
    }
    saida["5_barras"] = barras
    print("\n" + "=" * 92)
    print("5. AS BARRAS DECLARADAS ANTES\n")
    for k, v in barras.items():
        print(f"  {k}: {json.dumps(v, ensure_ascii=False)}")

    # ---------- 6. precedencia: as 50 perguntas que as DUAS regras capturam ----------
    # LEITURA DERIVADA, SEM BARRA. Sai dos mesmos numeros; nada aqui foi
    # declarado como criterio de aceite depois de ver resultado.
    print("\n" + "=" * 92)
    print("6. PRECEDENCIA — a mesma pergunta capturada pelas DUAS regras vai para onde?\n")
    prec = {}
    for cat_alvo, ka, kb in (("temporal-reasoning", "datado|temporal-reasoning|alvo",
                              "varredura|temporal-reasoning|k10_2000"),
                             ("multi-session", "datado|multi-session|alvo",
                              "varredura|multi-session|k10_2000")):
        alvo, base = bracos[ka], bracos[kb]
        ids = [q for q in sorted(set(alvo.certo) & set(base.certo)) if cat[q] == cat_alvo]
        grupos = {
            "so_R_temporal (vai datado nas duas ordens)":
                [q for q in ids if disp_t[q] and not disp_c[q]],
            "AS DUAS (a ordem decide)": [q for q in ids if disp_t[q] and disp_c[q]],
            "so_R_contagem (vai enumerar, rota SEM cache aqui)":
                [q for q in ids if disp_c[q] and not disp_t[q]],
            "nenhuma (fica no tronco)": [q for q in ids if not disp_c[q] and not disp_t[q]],
        }
        prec[cat_alvo] = {n: delta(alvo, base, g) for n, g in grupos.items()}
        print(f"  [{cat_alvo}]  ganho do render datado dentro de cada grupo:")
        for n, g in grupos.items():
            d = prec[cat_alvo][n]
            print(f"    {n:<52}{d['n']:>5}  datado {d['alvo_corretor']:>3}  "
                  f"controle {d['base_corretor']:>3}  {d['delta_corretor']:>+4d}")
        chega_t = len(grupos["so_R_temporal (vai datado nas duas ordens)"]) \
            + len(grupos["AS DUAS (a ordem decide)"])
        chega_c = len(grupos["so_R_temporal (vai datado nas duas ordens)"])
        prec[cat_alvo]["quantas_chegam_ao_datado"] = {
            "ordem_temporal_primeiro": chega_t, "ordem_contagem_primeiro": chega_c,
            "de_um_total_de": len(ids)}
        print(f"    chegam ao datado: {chega_t} se temporal tem precedencia, "
              f"{chega_c} se contagem tem — de {len(ids)}\n")
    saida["6_precedencia_leitura_derivada"] = prec

    # ---------- 7. onde mora o ganho: densidade dentro e fora da captura ----------
    print("=" * 92)
    print("7. ONDE MORA O GANHO — por pergunta, dentro e fora da captura (derivado)\n")
    dens = {}
    for chave, bloco in confusao.items():
        c, n = bloco["CAPTUROU"], bloco["NAO_CAPTUROU_e_teria_ganho_na_rota_alvo"]
        dc = c["delta_corretor"] / c["n"] if c["n"] else None
        dn = n["delta_corretor"] / n["n"] if n["n"] else None
        dens[chave] = {"ganho_por_pergunta_CAPTURADA": dc,
                       "ganho_por_pergunta_NAO_capturada": dn,
                       "ganho_total_da_rota_global": c["delta_corretor"] + n["delta_corretor"],
                       "fracao_do_ganho_que_o_roteador_ENTREGA":
                           (c["delta_corretor"] / (c["delta_corretor"] + n["delta_corretor"])
                            if (c["delta_corretor"] + n["delta_corretor"]) else None),
                       "fracao_das_perguntas_que_a_regra_captura": c["n"] / (c["n"] + n["n"])}
        print(f"  {chave:<52} capturada {str(round(dc, 3)):>7} /pergunta   "
              f"nao capturada {str(round(dn, 3)):>7} /pergunta   "
              f"regra pega {c['n']/(c['n']+n['n']):>4.0%} das perguntas e entrega "
              f"{dens[chave]['fracao_do_ganho_que_o_roteador_ENTREGA'] if dens[chave]['fracao_do_ganho_que_o_roteador_ENTREGA'] is None else format(dens[chave]['fracao_do_ganho_que_o_roteador_ENTREGA'], '.0%')} do ganho")
    saida["7_onde_mora_o_ganho_leitura_derivada"] = dens

    # ---------- 8. os dois criterios lado a lado, no global de cada rota ----------
    print("\n" + "=" * 92)
    print("8. OS DOIS CRITERIOS LADO A LADO — a rota aplicada GLOBALMENTE (licao 8)\n")
    desac = {}
    for rotulo, ka, kb, escopo in (
            ("enumerar v2 | multi-session", "enumerar|multi-session|enumerar",
             "enumerar|multi-session|base1024", "multi-session"),
            ("enumerar v2 | as 156 single", "enumerar|as_156_single|enumerar",
             "enumerar|as_156_single|base1024", "as_156_single")):
        alvo, base = bracos[ka], bracos[kb]
        ids = sorted(set(alvo.certo) & set(base.certo))
        ids = [q for q in ids if (cat[q] in SINGLE if escopo == "as_156_single"
                                  else cat[q] == escopo)]
        d = delta(alvo, base, ids)
        desac[rotulo] = d
        print(f"  {rotulo:<32} n={d['n']:>4}  corretor {d['delta_corretor']:>+3d}   "
              f"matcher {d['delta_matcher']:>+3d}"
              f"{'   DISCORDAM DE SINAL' if d['delta_corretor'] * d['delta_matcher'] < 0 else ''}")
    saida["8_dois_criterios_no_global"] = desac

    # ---------- 9. a regra mais fina, ESCOLHIDA DEPOIS DE VER OS NUMEROS ----------
    # NAO E' RESULTADO DESTE BRACO. E' hipotese para o proximo, e vai precisar da
    # sua propria previsao commitada antes. Esta aqui com a etiqueta a vista
    # porque foi escolhida depois de ver a secao 6.
    fina = re.compile(r"how (many|long)\b.*\b(day|days|week|weeks|month|months|year|years)\b", re.I)
    print("\n" + "=" * 92)
    print("9. HIPOTESE PARA O PROXIMO BRACO — regra escolhida DEPOIS de ver a secao 6\n")
    nova = {"regex": fina.pattern,
            "AVISO": "post-hoc. Nao e' achado deste braco; e' o braco seguinte, "
                     "que precisa de previsao propria commitada antes.",
            "origem": "CONTA_DE_DIAS, ja existente em sonda_datas.py"}
    for cat_alvo, ka, kb in (("temporal-reasoning", "datado|temporal-reasoning|alvo",
                              "varredura|temporal-reasoning|k10_2000"),
                             ("multi-session", "datado|multi-session|alvo",
                              "varredura|multi-session|k10_2000")):
        alvo, base = bracos[ka], bracos[kb]
        ids = [q for q in sorted(set(alvo.certo) & set(base.certo)) if cat[q] == cat_alvo]
        cap = [q for q in ids if fina.search(perg[q])]
        nao = [q for q in ids if not fina.search(perg[q])]
        nova[cat_alvo] = {"CAPTUROU": delta(alvo, base, cap),
                          "NAO_CAPTUROU": delta(alvo, base, nao)}
        print(f"  [{cat_alvo}]  capturadas {len(cap):>3}  delta {delta(alvo, base, cap)['delta_corretor']:>+4d}"
              f"   |   nao capturadas {len(nao):>3}  delta {delta(alvo, base, nao)['delta_corretor']:>+4d}")
    saida["9_hipotese_post_hoc_para_o_proximo_braco"] = nova

    saida["0_veredito"] = {
        "barra_primaria": "as capturas por engano custam <= 2 => hipotese FALSIFICADA",
        "medido": f"{eng} perguntas — a barra PEGOU. A hipotese que eu registrei esta FALSIFICADA.",
        "o_que_matou_o_roteador_nao_foi_o_que_eu_previ": (
            "Eu previ que o dano viria de FALSO POSITIVO: a regra disparando fora de casa e "
            "levando a representacao oposta para uma categoria que ia bem. Isso custa -2 no "
            "total, dentro do piso de ruido. O que derruba o roteador e' FALSO NEGATIVO: em "
            "seis pares de rota, o despacho perde para o melhor global em TODOS "
            "(-1, -6, -13, -2, -1, -3), porque o tratamento tambem paga nas perguntas que a "
            "regra nao reconhece."),
        "o_achado_mecanico": (
            "A mesma forma de pergunta quer rotas OPOSTAS em categorias diferentes. As "
            "'how many' que R_contagem pega sozinha valem +13 em 19 perguntas temporais e "
            "-9 em 101 multi-sessao, com a MESMA rota datada. Forma de pergunta sozinha nao "
            "identifica a rota; e' a licao 2 da bancada aparecendo dentro do proprio "
            "roteador."),
        "previsao_contra_resultado": {
            "P1_R_contagem_nas_422": {"previsto": "175 [140,215]", "medido": sum(disp_c.values()),
                                      "dentro": True,
                                      "erro_por_categoria": "temporal previsto 25 [10,45], medido 56 — FORA"},
            "P2_R_temporal_nas_422": {"previsto": "210 [160,260]", "medido": sum(disp_t.values()),
                                      "dentro": False,
                                      "detalhe": "errei para MAIS nas tres celulas: temporal 68 (previ 105), "
                                                 "multi-session 17 (previ 55), single 20 (previ 50)"},
            "P3_as_duas": {"previsto": "60 [30,100]", "medido": len(ambas), "dentro": True},
            "P4_enumerar_nas_capturas_por_engano": {"previsto": "-3 [-8,1]", "medido": -1, "dentro": True},
            "P5_datar_em_multi_session_capturadas": {"previsto": "-4 [-9,0]", "medido": -2,
                                                     "dentro": True,
                                                     "ressalva": "so' 17 perguntas — a regra quase nao dispara la'"},
            "P6_roteador_contra_o_melhor_global": {"previsto": "+2 [-6,8]", "medido": "-1,-6,-13,-2,-1,-3",
                                                   "dentro": False,
                                                   "detalhe": "errei o SINAL. O roteador nao empata: perde nos seis"}},
        "guardas": {
            "sem_linha_ANSWER": "0 em todos os bracos de enumerar (base e alvo, nas duas rodadas)",
            "piso_de_ruido": "1 pergunta em 122 — -2 da barra primaria e' do tamanho do ruido, e a "
                             "leitura publicada e' 'nao ha' dano', nao 'ha' dano pequeno'",
            "confundimento_declarado": "base1024 e a celula k=10|2000 sao controles diferentes do mesmo "
                                       "ponto (tokens de saida). Cada regra foi comparada so' contra o "
                                       "seu proprio controle; os dois controles nunca sao comparados entre si",
            "os_dois_criterios": "corretor e substring_match_relaxed discordam de SINAL no global das "
                                 "156 (corretor +5, matcher -2). Nenhum ganho do enumerar fora de "
                                 "multi-session e' afirmado aqui",
            "celulas_sem_cache": "56 capturas de R_contagem em temporal e 20 de R_temporal nas single "
                                 "nao tem braco medido. Ficam vazias"}}

    destino = HERE / "resultados_roteador_confusao.json"
    destino.write_text(json.dumps(saida, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
