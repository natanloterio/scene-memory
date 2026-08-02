#!/usr/bin/env python3
"""Embedding DE VERDADE contra o BM25, so' na COBERTURA. Zero chamada de leitor.

`scene_memory/retrieve/vector.py` e' um HashingEmbedder: projecao estavel de
token, isto e', lexico disfarcado de semantico. Ele nao ataca o casamento de
vocabulario, que e' a hipotese: a sessao de ouro diz "consulta" e "clinica"
onde a pergunta diz "medico".

Aqui roda um modelo de embedding real (local, na GPU) sobre o TEXTO CRU das
sessoes e mede a UNICA coisa que interessa nesta etapa: em quantas das 113
perguntas de contagem o top-k contem TODAS as sessoes de ouro. Acerto nao e'
medido — cobertura e' pre-requisito dele e custa uma fracao.

Linha de base do BM25 (reproduzida por este mesmo script): 51 / 61 / 79 / 88.

DUAS GRANULARIDADES, porque a sessao media tem 1.593 palavras e a evidencia de
uma pergunta de contagem e' UMA frase dentro dela:

  sessao   o documento inteiro num vetor so' (truncado no teto do modelo)
  trecho   janelas de 200 palavras com passo 150; a sessao pontua pelo MELHOR
           trecho. E' a "granularidade abaixo do documento" que o VERTEX.md ja'
           identificou como o que a memoria precisa.

Uso: /home/loterio/anaconda3/bin/python3 .../cobertura_embeddings.py
"""
from __future__ import annotations

import hashlib
import json
import statistics
import sys
import time
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from alvos_acervo import carregar_tudo  # noqa: E402
from sonda_enumerar import AGREGACAO  # noqa: E402

from scene_memory.retrieve.base import make as make_retriever  # noqa: E402

CATEGORIA = "multi-session"
KS = (3, 5, 10, 20)
JANELA, PASSO = 200, 150          # palavras por trecho, e o passo entre trechos
CACHE = HERE / "cache-embeddings"

# (apelido, id no hub, pooling, teto de tokens, instrucao de consulta)
MODELOS = {
    "qwen3-0.6b": ("Qwen/Qwen3-Embedding-0.6B", "ultimo", 4096,
                   "Instruct: Given a question about past conversations, "
                   "retrieve the conversation sessions that answer it\nQuery: "),
    "bge-m3": ("BAAI/bge-m3", "cls", 8192, ""),
}
GRANULARIDADES = ("sessao", "trecho")


# ---------------------------------------------------------------- embeddings

class Embedder:
    def __init__(self, apelido: str):
        hub, self.pooling, self.teto, self.instrucao = MODELOS[apelido]
        self.apelido = apelido
        self.tok = AutoTokenizer.from_pretrained(
            hub, padding_side="left" if self.pooling == "ultimo" else "right")
        self.mod = AutoModel.from_pretrained(hub, dtype=torch.float16).cuda().eval()

    @torch.no_grad()
    def _lote(self, textos: list[str]) -> np.ndarray:
        b = self.tok(textos, padding=True, truncation=True, max_length=self.teto,
                     return_tensors="pt").to("cuda")
        saida = self.mod(**b).last_hidden_state
        if self.pooling == "cls":
            v = saida[:, 0]
        else:                                  # ultimo token real (padding a esquerda)
            v = saida[:, -1]
        v = torch.nn.functional.normalize(v.float(), dim=-1)
        return v.cpu().numpy().astype(np.float32)

    def embed(self, textos: list[str], tokens_por_lote: int = 32768) -> np.ndarray:
        """Lotes por ORCAMENTO DE TOKENS, nao por numero de textos: um lote de
        trechos curtos cabe grande, um de sessoes inteiras nao."""
        ordem = sorted(range(len(textos)), key=lambda i: len(textos[i]))
        saida = np.zeros((len(textos), self.mod.config.hidden_size), dtype=np.float32)
        lote: list[int] = []
        t0 = time.time()
        feitos = 0

        def descarrega(lote):
            if lote:
                saida[lote] = self._lote([textos[i] for i in lote])

        for i in ordem:
            aprox = min(len(textos[i]) // 3 + 8, self.teto)   # ~3 chars por token
            maior = max(aprox, max((min(len(textos[j]) // 3 + 8, self.teto)
                                    for j in lote), default=0))
            if lote and maior * (len(lote) + 1) > tokens_por_lote:
                descarrega(lote)
                feitos += len(lote)
                if feitos % 5000 < len(lote):
                    print(f"      {feitos}/{len(textos)} em {time.time()-t0:.0f}s",
                          flush=True)
                lote = []
            lote.append(i)
        descarrega(lote)
        return saida


def _digesto(t: str) -> str:
    return hashlib.md5(t.encode("utf-8")).hexdigest()


def embeddings_cacheadas(emb: Embedder, chave: str, textos: list[str]) -> dict[str, np.ndarray]:
    """text-hash -> vetor. Deduplica: 5.601 unidades sao 4.979 textos distintos."""
    CACHE.mkdir(exist_ok=True)
    arq = CACHE / f"{emb.apelido}-{chave}.npz"
    if arq.exists():
        z = np.load(arq, allow_pickle=False)
        return dict(zip(z["chaves"].tolist(), z["vetores"]))
    unicos: dict[str, str] = {}
    for t in textos:
        unicos.setdefault(_digesto(t), t)
    chaves = sorted(unicos)
    print(f"    {len(chaves)} textos unicos ({len(textos)} pedidos)", flush=True)
    vetores = emb.embed([unicos[c] for c in chaves])
    np.savez(arq, chaves=np.array(chaves), vetores=vetores)
    return dict(zip(chaves, vetores))


def trechos(texto: str) -> list[str]:
    """Janelas de JANELA palavras com passo PASSO. A sobreposicao existe para a
    frase que responde nao cair partida na fronteira de duas janelas."""
    p = texto.split()
    if len(p) <= JANELA:
        return [texto]
    saida: list[str] = []
    for i in range(0, len(p), PASSO):
        janela = p[i:i + JANELA]
        if len(janela) < 40 and saida:    # cauda ja' coberta pela sobreposicao
            break
        saida.append(" ".join(janela))
    return saida


# ---------------------------------------------------------------- medicao

def main() -> None:
    exemplos, bruto = carregar_tudo()
    alvos = [q for q in sorted(exemplos)
             if exemplos[q].category == CATEGORIA
             and AGREGACAO.search(str(exemplos[q].query))]
    print(f"{len(alvos)} perguntas de contagem, "
          f"{sum(len(exemplos[q].units) for q in alvos)} unidades\n", flush=True)

    ouro = {q: set(bruto[q].get("answer_session_ids", [])) for q in alvos}
    palavras10: dict[str, list[float]] = {}
    resultado: dict[str, dict[int, int]] = {}
    ordens: dict[str, dict[str, list[str]]] = {}   # config -> qid -> session_ids top-20

    def registra(nome: str, ordem_por_q: dict[str, list[int]]) -> None:
        acerto = {k: 0 for k in KS}
        p10 = []
        sess = {}
        for q in alvos:
            unidades = exemplos[q].units
            idx = ordem_por_q[q]
            ids = [unidades[i].session_id for i in idx]
            sess[q] = ids[:20]
            for k in KS:
                acerto[k] += ouro[q].issubset(set(ids[:k]))
            p10.append(sum(len(unidades[i].text.split()) for i in idx[:10]))
        resultado[nome] = acerto
        palavras10[nome] = p10
        ordens[nome] = sess
        n = len(alvos)
        print(f"  {nome:<22}" + "".join(f"{acerto[k]/n:>8.0%}" for k in KS)
              + f"{statistics.mean(p10):>12.0f}", flush=True)

    print(f"  {'config':<22}" + "".join(f"{'top-'+str(k):>8}" for k in KS)
          + f"{'palavras top-10':>12}\n")

    # --- linha de base, reproduzida aqui mesmo -----------------------------
    r = make_retriever("bm25")
    ordem_bm25 = {}
    for q in alvos:
        unidades = exemplos[q].units
        pos = {u.id: i for i, u in enumerate(unidades)}
        ordem_bm25[q] = [pos[x.unit_id]
                         for x in r.retrieve(unidades, exemplos[q].query, 20)]
    registra("bm25 (linha de base)", ordem_bm25)

    # --- embeddings --------------------------------------------------------
    for apelido in MODELOS:
        emb = Embedder(apelido)
        for gran in GRANULARIDADES:
            t0 = time.time()
            pedidos: list[str] = []
            mapa: dict[str, list[list[str]]] = {}
            for q in alvos:
                por_unidade = [[u.text] if gran == "sessao" else trechos(u.text)
                               for u in exemplos[q].units]
                mapa[q] = por_unidade
                pedidos.extend(t for lista in por_unidade for t in lista)
            print(f"  -- {apelido}/{gran}", flush=True)
            vetores = embeddings_cacheadas(emb, gran, pedidos)
            consultas = embeddings_cacheadas(
                emb, f"consulta-{gran}",
                [emb.instrucao + str(exemplos[q].query) for q in alvos])

            ordem = {}
            for q in alvos:
                cv = consultas[_digesto(emb.instrucao + str(exemplos[q].query))]
                pontos = []
                for lista in mapa[q]:
                    m = np.stack([vetores[_digesto(t)] for t in lista])
                    pontos.append(float((m @ cv).max()))   # sessao = melhor trecho
                ordem[q] = sorted(range(len(pontos)),
                                  key=lambda i: (-pontos[i], i))[:20]
            registra(f"{apelido}/{gran}", ordem)
            print(f"     ({time.time()-t0:.0f}s)", flush=True)
        del emb
        torch.cuda.empty_cache()

    # --- exploratorio, declarado antes: fusao RRF com o BM25 ---------------
    for nome in [n for n in list(resultado) if n != "bm25 (linha de base)"]:
        fund = {}
        for q in alvos:
            r1 = {i: p for p, i in enumerate(ordem_bm25[q])}
            base = ordens[nome][q]
            unidades = exemplos[q].units
            pos_sid = {}
            for i, u in enumerate(unidades):
                pos_sid.setdefault(u.session_id, i)
            r2 = {pos_sid[s]: p for p, s in enumerate(base)}
            todos = set(r1) | set(r2)
            pontos = {i: 1.0 / (60 + r1.get(i, 999)) + 1.0 / (60 + r2.get(i, 999))
                      for i in todos}
            fund[q] = sorted(todos, key=lambda i: (-pontos[i], i))[:20]
        registra(f"RRF bm25+{nome.split('/')[0]}/{nome.split('/')[1]}", fund)

    n = len(alvos)
    saida = {
        "n": n,
        "categoria": CATEGORIA,
        "ks": list(KS),
        "janela_palavras": JANELA,
        "passo_palavras": PASSO,
        "chamadas_de_leitor": 0,
        "cobertura": {nome: {str(k): v[k] / n for k in KS}
                      for nome, v in resultado.items()},
        "acertos_absolutos": {nome: {str(k): v[k] for k in KS}
                              for nome, v in resultado.items()},
        "palavras_cruas_top10": {nome: statistics.mean(v)
                                 for nome, v in palavras10.items()},
    }
    (HERE / "resultados_cobertura_embeddings.json").write_text(
        json.dumps(saida, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nescrito resultados_cobertura_embeddings.json")


if __name__ == "__main__":
    main()
