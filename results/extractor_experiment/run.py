#!/usr/bin/env python3
"""Roda o extrator qwen3.5:27b no conjunto-alvo e mede sobrevivência do gold.

Uso: /home/loterio/anaconda3/bin/python3 results/extractor_experiment/run.py

Cacheia por (qid, unit_id) em cache/, então re-rodar é barato e uma interrupção
não perde trabalho.
"""
from __future__ import annotations

import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

# Só a forma --x=y é aceita. "--prompt extract_v4" (com espaço) caía nos
# defaults sem erro: rodava extract_qwen no modelo de referência, lia o cache do
# baseline e SOBRESCREVIA results-extract_qwen-ollama_qwen3.5_27b.json com uma
# run que parecia ser da variante. Destruía o baseline em silêncio.
_VALIDOS = ('--prompt=', '--model=', '--limit=', '--num-predict=', '--think', '--workers=', '--k=', '--todas')
for _a in sys.argv[1:]:
    if not _a.startswith(_VALIDOS):
        raise SystemExit(
            f"argumento nao reconhecido: {_a!r}\n"
            f"use a forma --chave=valor, ex.: --prompt=extract_v3 --model=ollama:gemma4:12b")
_PROMPT = next((a.split('=',1)[1] for a in sys.argv[1:] if a.startswith('--prompt=')), 'extract_qwen')
_mod = __import__(_PROMPT)
Extracted, extract_unit, render = _mod.Extracted, _mod.extract_unit, _mod.render  # noqa: E402
build_user = _mod.build_user  # noqa: E402

from scene_memory import datasets  # noqa: E402
from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.reader.clients import (  # noqa: E402
    make_client, request_fingerprint, set_token_budget)
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
from scene_memory.scene.answer import wants_assistant_facts  # noqa: E402

MODEL = "ollama:qwen3.5:27b"   # override: --model=ollama:gemma4:12b
NUM_PREDICT = 16384        # 2048 cut long units into unparseable JSON; 8192 still
                           # truncated 4 units across the runs of 2026-07-30.
                           # Ajustavel por --num-predict=: 16384 bastou para os
                           # arms Ollama (cut=0 nos quatro) e NAO bastou para o
                           # gemini-3-flash, que extrai mais fatos por unidade.
                           # Um arm truncado mede o MEU orcamento, nao o extrator,
                           # entao subir o teto e' remover a minha limitacao da
                           # medicao — mas o valor usado vai gravado em cada linha
                           # do results, porque arms em orcamentos diferentes
                           # precisam disso VISIVEL para serem comparados.
UNIT_CHARS = 24000         # NO truncation: max unit in the target set is 20673 chars.
                           # An earlier 4000 silently cut 89% of units (median 11584) and
                           # would have measured the truncation, not the extractor —
                           # verified: the answer to 2bf43736 sits at char 7544.
CACHE = HERE / "cache"         # per-model subdir, set in main()


def _caminho_cache(qid: str, unit, client) -> Path:
    """Um lugar so' calcula o caminho. Tres lugares remontavam o nome a mao e
    bastava um deles ficar para tras numa mudanca de parametro."""
    fp = request_fingerprint(client, _mod.SYSTEM, build_user(unit.text[:UNIT_CHARS]))
    return CACHE / f"{qid}.{unit.id}.{fp}.json"


def cached_extract(qid: str, unit, client) -> tuple[list[Extracted], list, bool]:
    # The budget and the input cap BOTH change the output, so both belong in the
    # key. Leaving num_predict out meant raising it silently reused answers that
    # had been cut off at the old budget — the one parameter that caused the
    # truncation was the one absent from the invalidation key.
    # A chave e' a impressao digital do PEDIDO REAL, nao uma lista de parametros
    # mantida a mao. Cinco vezes nesta base um parametro novo ficou de fora de
    # uma lista dessas (num_predict, nome do modulo de prompt, think, --k, o
    # prompt do juiz) e a execucao releu em silencio respostas de outra
    # configuracao. Derivada do pedido, essa familia de defeito nao volta:
    # num_predict, UNIT_CHARS, think, modelo, semente e o texto da instrucao
    # entram todos sozinhos, porque todos aparecem no corpo da requisicao.
    path = _caminho_cache(qid, unit, client)
    if path.exists():
        raw = json.loads(path.read_text(encoding="utf-8"))
        facts = [Extracted(**{**f, "qualifiers": tuple(tuple(q) for q in f["qualifiers"])})
                 for f in raw["facts"]]
        return facts, raw["rejected"], True
    try:
        facts, rejected, truncated = extract_unit(unit.text[:UNIT_CHARS], client)
        bloqueio = None
    except Exception as err:
        # So' o bloqueio de conteudo e' absorvido, e mesmo assim GRAVADO: numa
        # extracao de 2.450 unidades de conversa real algumas batem no filtro de
        # seguranca, e derrubar tudo por uma delas custa as outras 2.449.
        # Zero fatos aqui e' um FATO CONHECIDO, nao uma inferencia — a diferenca
        # que separa isto de "a unidade nao tinha nada" fica no arquivo.
        if type(err).__name__ != "ConteudoBloqueado":
            raise
        facts, rejected, truncated, bloqueio = [], [], False, getattr(err, "motivo", "?")
        print(f"    BLOQUEADO {qid}/{unit.id}: {bloqueio}", flush=True)
    # O Ollama nao diz se cortou, entao `truncated` acima e' heuristica do _parse
    # (json.loads falhou -> salvamos objeto a objeto). O Vertex DIZ, em
    # finishReason. Construir esse sinal e nao grava-lo seria deixar a resposta
    # autoritativa de lado para continuar inferindo — grava.
    finish = getattr(client, "last_finish_reason", None)
    path.write_text(json.dumps({
        "facts": [{**f.__dict__, "qualifiers": [list(q) for q in f.qualifiers]} for f in facts],
        "rejected": [[item, reason] for item, reason in rejected],
        "truncated": truncated,
        "bloqueado": bloqueio,
        "finish_reason": finish,
        "truncated_autoritativo": None if finish is None else finish == "MAX_TOKENS",
        # Custo real por unidade. Rodei um provedor pago sem registrar isto e
        # fiquei com estimativa de memoria no lugar de numero medido — o mesmo
        # descuido das outras medicoes, em outra moeda.
        "usage": dict(getattr(client, "last_usage", {}) or {}),
    }, ensure_ascii=False), encoding="utf-8")
    return facts, rejected, False


def main() -> None:
    global CACHE, NUM_PREDICT
    model = MODEL
    for arg in sys.argv[1:]:
        if arg.startswith("--model="):
            model = arg.split("=", 1)[1]
        elif arg.startswith("--num-predict="):
            # Antes de qualquer extracao: NUM_PREDICT entra na chave do cache.
            NUM_PREDICT = int(arg.split("=", 1)[1])
            if NUM_PREDICT <= 0:
                raise SystemExit(f"--num-predict precisa ser positivo, nao {NUM_PREDICT}")
    # One cache per model, or the control run would silently read the
    # treatment's extractions and "reproduce" them exactly.
    # Hash do TEXTO do SYSTEM, não o nome do módulo: editar extract_v3.py no lugar
    # em vez de criar um arquivo novo reusaria as extrações antigas em silêncio —
    # a lição do cache compartilhado com outra roupa.
    import hashlib
    _h = hashlib.sha1(_mod.SYSTEM.encode("utf-8")).hexdigest()[:8]
    CACHE = HERE / f"cache-{_PROMPT}.{_h}-{model.replace(':', '_').replace('/', '_')}"
    CACHE.mkdir(exist_ok=True)
    examples = {e.id: e for e in datasets.load("lme_heldout_s")}
    prediction = json.loads((HERE / "prediction.json").read_text(encoding="utf-8"))
    lost = prediction["baseline_12_alvo"]["ids_que_perdem"]      # the 9 to beat
    target = [i for i in prediction["baseline_12_alvo"]["ids_que_perdem"]]
    ssa = sorted(i for i, e in examples.items()
                 if e.category == "single-session-assistant"
                 and wants_assistant_facts(e.query))
    # --todas: o conjunto INTEIRO, nao so' as single-session-assistant. O
    # default (alvo + ssa) e' o recorte em que este experimento foi desenvolvido,
    # e medir nele de novo nao diz se as melhorias generalizam — 369 das 422
    # perguntas nunca foram vistas, e 63% do conjunto e' multi-sessao ou
    # raciocinio temporal, estruturalmente diferentes do que foi ajustado.
    todo = (sorted(examples) if "--todas" in sys.argv[1:]
            else list(dict.fromkeys(target + ssa)))
    for arg in sys.argv[1:]:
        if arg.startswith("--limit="):
            todo = todo[:int(arg.split("=", 1)[1])]

    if model.startswith("vertex:"):
        import scene_memory.reader.vertex  # noqa: F401  registra o esquema 'vertex'

    retriever = make_retriever("bm25")
    # Pelo set_token_budget, nao pelo nome do atributo: Ollama chama num_predict,
    # Vertex chama max_tokens, e escrever um dos dois direto criaria um teto
    # ignorado em silencio no outro provedor — resposta cortada sem aviso e' o
    # defeito que ja custou uma medicao inteira aqui.
    client = set_token_budget(make_client(model), NUM_PREDICT)
    # Desligado por padrao: a comparabilidade entre arms depende disso, e modelo
    # de raciocinio com orcamento de extracao devolve conteudo vazio.
    # --think existe porque o gemini-2.5-pro RECUSA thinkingBudget=0 (minimo 128):
    # sem a flag ele aborta na primeira chamada. Um arm com --think NAO esta na
    # mesma regua dos outros — os tokens de pensamento saem do mesmo orcamento
    # de saida e o custo os inclui. Diga isso ao citar o numero dele.
    client.think = True if "--think" in sys.argv[1:] else False

    # --k=0 extrai TODAS as unidades da conversa, nao so' o top-5 do retriever.
    # E' a diferenca entre "o retriever ja achou o contexto certo, extrair ajuda?"
    # (nao ajuda — ele ja fez o trabalho dificil) e a arquitetura de verdade:
    # extrair tudo uma vez, offline, e recuperar SOBRE os fatos. Sao ~51 unidades
    # e ~99 mil palavras de texto bruto por pergunta, tamanho em que nao comprimir
    # deixa de ser opcao.
    k = int(next((a.split("=", 1)[1] for a in sys.argv[1:]
                  if a.startswith("--k=")), "5"))
    tops = {}
    for qid in todo:
        exemplo = examples[qid]
        if k <= 0:
            tops[qid] = list(exemplo.units)
            continue
        por_id = {u.id: u for u in exemplo.units}
        tops[qid] = [por_id[r.unit_id]
                     for r in retriever.retrieve(exemplo.units, exemplo.query, k)]

    # Fase 1: preenche o cache em PARALELO. O laco original era serial porque foi
    # escrito para o Ollama local, onde uma GPU serializa de qualquer forma. Numa
    # API remota isso deixa 8 requisicoes de latencia na mesa por unidade: o
    # gemini-2.5-flash levava 1,85 min/pergunta serial.
    #
    # UM CLIENTE POR THREAD, nao um compartilhado: last_finish_reason e
    # last_usage sao estado de INSTANCIA, e um cliente unico faria cada unidade
    # gravar o finishReason e o custo de outra. Corrupcao silenciosa justamente
    # nos campos criados para parar de adivinhar truncagem e custo.
    trabalhadores = next((int(a.split("=", 1)[1]) for a in sys.argv[1:]
                          if a.startswith("--workers=")),
                         8 if model.startswith("vertex:") else 1)
    if trabalhadores > 1:
        local = threading.local()

        def _cliente():
            if not hasattr(local, "cliente"):
                novo = set_token_budget(make_client(model), NUM_PREDICT)
                novo.think = client.think
                local.cliente = novo
            return local.cliente

        pendentes = [(qid, unit) for qid in todo for unit in tops[qid]
                     if not _caminho_cache(qid, unit, _cliente()).exists()]
        if pendentes:
            print(f"fase 1: {len(pendentes)} unidades em {trabalhadores} threads",
                  flush=True)
            feitas, t0 = [0], [time.time()]
            trava = threading.Lock()

            def _uma(par):
                cached_extract(par[0], par[1], _cliente())
                with trava:
                    feitas[0] += 1
                    if feitas[0] % 25 == 0 or feitas[0] == len(pendentes):
                        # As retentativas dizem se a concorrencia esta ajudando
                        # ou so' virando backoff. Sem isso, subir workers e'
                        # fe, nao medicao.
                        try:
                            from scene_memory.reader.vertex import retry_stats
                            extra = f"  retentativas={retry_stats()}"
                        except ImportError:
                            extra = ""
                        decorrido = (time.time() - t0[0]) / 60
                        print(f"  {feitas[0]}/{len(pendentes)} unidades  "
                              f"{decorrido:.1f}min  "
                              f"{feitas[0]/max(decorrido,0.01):.0f} un/min{extra}",
                              flush=True)

            with ThreadPoolExecutor(trabalhadores) as pool:
                # list() forca o consumo: um erro numa tarefa TEM de propagar,
                # senao a fase 2 leria um cache incompleto como "sem fatos".
                list(pool.map(_uma, pendentes))

    # Fase 2: monta as linhas lendo o cache. Sem chamada de rede, ordem estavel.
    rows, started = [], time.time()
    for index, qid in enumerate(todo, 1):
        top = tops[qid]
        example = examples[qid]
        facts, rejected, hits, cut = [], [], 0, 0
        for unit in top:
            got, bad, cached = cached_extract(qid, unit, client)
            facts.extend(got)
            rejected.extend(bad)
            hits += cached
            blob = json.loads(_caminho_cache(qid, unit, client).read_text(encoding="utf-8"))
            if "truncated" not in blob:      # written before the flag existed:
                raise SystemExit(              # unknown is NOT clean
                    f"cache sem flag truncated: {qid}/{unit.id} — apague e re-extraia")
            # O sinal autoritativo manda quando existe. `truncated` e' heuristica
            # do _parse e ja produziu falso positivo (resposta completa terminada
            # em "]]" com finishReason=STOP). Provedor que informa finishReason
            # responde a pergunta; nao ha por que continuar adivinhando.
            autoritativo = blob.get("truncated_autoritativo")
            cut += bool(blob["truncated"] if autoritativo is None else autoritativo)
        gold = str(example.gold_answer)
        rows.append({
            "id": qid,
            "in_target_9": qid in lost,
            "facts": len(facts),
            "rejected": len(rejected),
            "qualifiers": sum(len(f.qualifiers) for f in facts),
            "gold_survives_with_qualifiers": match(render(facts), gold),
            "gold_survives_bare_triple": match(render(facts, with_qualifiers=False), gold),
            "words": len(render(facts).split()),
            "units_truncated": cut,
            # Gravados por linha porque um arm rodado com outro orcamento NAO e'
            # comparavel em silencio. O nome do arquivo de results nao carrega o
            # orcamento, entao sem isto duas runs diferentes ficariam
            # indistinguiveis depois de escritas.
            "num_predict": NUM_PREDICT,
            "unit_chars": UNIT_CHARS,
        })
        elapsed = time.time() - started
        print(f"  [{index}/{len(todo)}] {qid} facts={len(facts)} rej={len(rejected)} "
              f"gold={'Y' if rows[-1]['gold_survives_with_qualifiers'] else 'n'} "
              f"cut={cut}/{len(top)} cached={hits}/{len(top)} {elapsed/60:.1f}min", flush=True)

    # O sufixo .think no NOME do results, nao so' no cache: sem ele a run com
    # raciocinio sobrescreveria a run sem, e as duas ficariam indistinguiveis
    # depois de escritas. Mesmo defeito que a forma "--x y" causava no baseline.
    # k TAMBEM entra no nome. Quarta vez que um parametro que muda a saida ficou
    # fora da identidade dela (depois de num_predict, do nome do modulo de prompt
    # e de think): a run --k=0 sobrescreveu o results do top-5 em silencio.
    _tag = (".think" if client.think else "") + ("" if k == 5 else f".k{k}")
    out = HERE / (f"results-{_PROMPT}-"
                  f"{model.replace(':', '_').replace('/', '_')}{_tag}.json")
    out.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    nine = [r for r in rows if r["in_target_9"]]
    print(f"\nas 9 perdidas no baseline -> recuperadas: "
          f"{sum(r['gold_survives_with_qualifiers'] for r in nine)}/{len(nine)}")
    seen_ssa = [r for r in rows if r["id"] in set(ssa)]
    if seen_ssa:
        # A quebra 9-vs-resto vem ANTES do total, porque o total e' enganoso: as 9
        # alvo SAO, por definicao, os ids que o pipeline congelado perde
        # (baseline_12_alvo.ids_que_perdem). Um arm que as recupera sobe o total
        # sem ter melhorado nada nas perguntas que ninguem escolheu a dedo.
        alvo = set(lost)
        vies = [r for r in seen_ssa if r["id"] in alvo]
        limpo = [r for r in seen_ssa if r["id"] not in alvo]
        g = lambda rs: sum(r["gold_survives_with_qualifiers"] for r in rs)  # noqa: E731
        print(f"SSA: gold sobrevive {g(seen_ssa)}/{len(seen_ssa)}")
        print(f"  nas {len(vies)} ALVO (escolhidas por terem falhado): {g(vies)}/{len(vies)}"
              f"   <- enviesado por construcao, nao e' estimativa")
        print(f"  nas {len(limpo)} restantes (nao enviesadas):          {g(limpo)}/{len(limpo)}"
              f"   <- o numero que vale")
        # O "baseline 36/53" que esta linha imprimia como comparacao NAO e'
        # reproduzivel: foi escrito a mao em prediction.json sem registrar
        # retriever, top-k nem truncagem, e nenhum script do repo o recalcula.
        # Compara-lo com um arm medido aqui confunde diferenca de extrator com
        # diferenca de arnes — e foi exatamente o que aconteceu em 2026-07-31.
        print("  (o baseline 36/53 do prediction.json NAO e' reproduzivel neste "
              "arnes — nao compare sem re-medi-lo aqui)")
    total_f = sum(r["facts"] for r in rows) or 1
    print(f"taxa de rejeicao: {sum(r['rejected'] for r in rows)}/"
          f"{total_f + sum(r['rejected'] for r in rows)}")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
