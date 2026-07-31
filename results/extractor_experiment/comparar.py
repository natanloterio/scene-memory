#!/usr/bin/env python3
"""Compara os arms POR ID, nunca so' pelo agregado.

Existe por causa de um erro que eu cometi duas vezes seguidas: conferir "5 vs 5"
e concluir que dois arms resolvem as mesmas perguntas. Nao resolvem — o empate
entre v1 e v3 escondia uma troca 1-por-1 (`5809eb10` so' na v3, `8752c811` so'
na v1). Agregado igual nao e' extracao igual, e essa distincao nao pode depender
de eu olhar com atencao na hora certa.

Tambem imprime a truncagem por arm em primeiro lugar. Numero de arm truncado nao
e' comparavel com nada, e um arm com cut>0 vale ZERO como evidencia — foi assim
que tres conclusoes entraram num relatorio e tiveram de ser retratadas.

Uso: /home/loterio/anaconda3/bin/python3 results/extractor_experiment/comparar.py
"""
from __future__ import annotations

import glob
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHAVE = "gold_survives_with_qualifiers"


def rotular(stem: str) -> str:
    """'extract_qwen-ollama_gemma4_12b' -> 'qwen/gemma4_12b'.

    Truncar o nome cru em N caracteres colapsava arms distintos no MESMO rotulo:
    'extract_qwen-ollama_gemma4_12b' e 'extract_qwen-ollama_qwen3.5_27b' viravam
    os dois 'extract_qwen-o'. Uma tabela que mostra dois arms com o mesmo nome e'
    pior que nenhuma tabela — e este script existe para impedir leitura errada.
    """
    prompt, _, modelo = stem.removeprefix("results-").partition("-")
    prompt = prompt.removeprefix("extract_")
    for provedor in ("ollama_", "vertex_", "openai_"):
        modelo = modelo.removeprefix(provedor)
    return f"{prompt}/{modelo}"


def carregar() -> dict[str, list[dict]]:
    arms: dict[str, list[dict]] = {}
    for caminho in sorted(glob.glob(str(HERE / "results-*.json"))):
        nome = rotular(Path(caminho).stem)
        if nome in arms:                      # dois arquivos, um rotulo: aborta
            raise SystemExit(f"rotulo ambiguo {nome!r} — dois results-*.json "
                             f"colidem. Renomeie antes de comparar.")
        arms[nome] = json.loads(Path(caminho).read_text(encoding="utf-8"))
    return arms


def main() -> None:
    arms = carregar()
    if not arms:
        raise SystemExit("nenhum results-*.json encontrado")

    # -- truncagem primeiro: define o que pode ser comparado ------------------
    print("=== truncagem (arm com cut>0 nao e' evidencia de nada) ===")
    limpos = []
    orcamentos: dict[str, set] = {}
    for nome, linhas in arms.items():
        cortadas = sum(linha["units_truncated"] for linha in linhas)
        orcamentos[nome] = {linha.get("num_predict") for linha in linhas}
        orcamento = "/".join(str(v) if v is not None else "?"
                             for v in sorted(orcamentos[nome], key=str))
        marca = "LIMPO" if cortadas == 0 else f"*** {cortadas} UNIDADES CORTADAS ***"
        print(f"  {nome:<32} np={orcamento:<8} {marca}")
        if cortadas == 0:
            limpos.append(nome)
    sujos = [n for n in arms if n not in limpos]
    if sujos:
        print(f"\n  EXCLUIDOS da comparacao abaixo: {', '.join(sujos)}")

    # Orcamento diferente entre arms nao invalida a comparacao — um arm truncado
    # mede o orcamento e nao o extrator, entao subi-lo e' correto. Mas tem de
    # ficar VISIVEL, senao vira o confound silencioso da proxima retratacao.
    distintos = {v for nome in limpos for v in orcamentos[nome]}
    if len(distintos) > 1:
        print(f"\n  ATENCAO: arms limpos rodaram em orcamentos DIFERENTES "
              f"({sorted(distintos, key=str)}). Nao invalida a comparacao — um arm "
              f"truncado mediria o orcamento — mas diga isso ao citar os numeros.")
    if None in distintos:
        print("  ('?' = results escrito antes de o orcamento ser gravado por linha)")

    # -- so' as 9 alvo, que e' o conjunto onde todos os arms coincidem --------
    alvo = sorted({linha["id"] for nome in limpos for linha in arms[nome]
                   if linha["in_target_9"]})
    resolve = {nome: {linha["id"] for linha in arms[nome]
                      if linha["in_target_9"] and linha[CHAVE]}
               for nome in limpos}

    print(f"\n=== matriz por id ({len(alvo)} perguntas alvo) ===")
    # Coluna dimensionada pelo rotulo INTEIRO. Nada de cortar em N caracteres:
    # foi assim que dois arms passaram a exibir o mesmo nome.
    larguras = {n: max(len(n), 3) + 2 for n in limpos}
    print(" " * 10 + "".join(f"{n:>{larguras[n]}}" for n in limpos))
    for qid in alvo:
        celulas = "".join(f"{('Y' if qid in resolve[n] else '.'):>{larguras[n]}}"
                          for n in limpos)
        print(f"  {qid}{celulas}")
    print(" " * 10 + "".join(f"{len(resolve[n]):>{larguras[n]}}" for n in limpos)
          + "   <- total")

    # -- o que o agregado esconde --------------------------------------------
    print("\n=== diferencas par a par (o que o total esconde) ===")
    nomes = list(limpos)
    for i, a in enumerate(nomes):
        for b in nomes[i + 1:]:
            so_a, so_b = resolve[a] - resolve[b], resolve[b] - resolve[a]
            if not so_a and not so_b:
                print(f"  {a} == {b}: MESMOS ids ({len(resolve[a])})")
                continue
            print(f"  {a} ({len(resolve[a])}) vs {b} ({len(resolve[b])}):")
            print(f"      so' em {a}: {sorted(so_a) or '-'}")
            print(f"      so' em {b}: {sorted(so_b) or '-'}")

    ninguem = [q for q in alvo if not any(q in resolve[n] for n in limpos)]
    todos = [q for q in alvo if all(q in resolve[n] for n in limpos)]
    print(f"\n  resolvidas por TODOS os arms limpos: {todos or '-'}")
    print(f"  resolvidas por NENHUM arm limpo:     {ninguem or '-'}")
    if ninguem:
        print("      ^ candidatas a teto do experimento: se nem um modelo de")
        print("        fronteira as resolve, o limite e' o matcher/gold, nao o extrator")

    # -- as 44 nao enviesadas: a unica comparacao que estima alguma coisa -----
    completos = [n for n in limpos if len(arms[n]) > len(alvo)]
    if completos:
        print(f"\n=== fora das {len(alvo)} alvo: as perguntas NAO escolhidas a dedo ===")
        print("  As 9 alvo SAO, por definicao, os ids que o pipeline congelado")
        print("  perde. Um arm que as recupera sobe o total sem ter melhorado nada")
        print("  onde ninguem escolheu. Este bloco tira o vies.")
        print(f"\n  {'arm':<32}{'alvo':>10}{'nao-enviesadas':>17}{'total':>10}")
        for nome in completos:
            linhas = arms[nome]
            no_alvo = [linha for linha in linhas if linha["id"] in set(alvo)]
            fora = [linha for linha in linhas if linha["id"] not in set(alvo)]
            def _g(rs):
                return sum(r[CHAVE] for r in rs)
            print(f"  {nome:<32}{_g(no_alvo):>6}/{len(no_alvo):<3}"
                  f"{_g(fora):>13}/{len(fora):<3}{_g(linhas):>6}/{len(linhas):<3}")
        # Diferencas par a par SO' nas nao enviesadas.
        if len(completos) > 1:
            print("\n  diferencas nas nao enviesadas (id a id):")
            resolve_fora = {n: {r["id"] for r in arms[n]
                                if r["id"] not in set(alvo) and r[CHAVE]}
                            for n in completos}
            for i, a in enumerate(completos):
                for b in completos[i + 1:]:
                    so_a = sorted(resolve_fora[a] - resolve_fora[b])
                    so_b = sorted(resolve_fora[b] - resolve_fora[a])
                    print(f"    {a} ({len(resolve_fora[a])}) vs {b} ({len(resolve_fora[b])}):")
                    print(f"        so' em {a}: {so_a or '-'}")
                    print(f"        so' em {b}: {so_b or '-'}")

    # -- eficiencia, com o rotulo correto ------------------------------------
    print("\n=== custo e eficiencia (so' arms limpos, so' as 9 alvo) ===")
    print(f"  {'arm':<44}{'gold/9':>8}{'palavras':>10}{'rejeicao':>10}{'efic.':>8}")
    for nome in limpos:
        linhas = [linha for linha in arms[nome] if linha["in_target_9"]]
        palavras = sum(linha["words"] for linha in linhas) / max(len(linhas), 1)
        fatos = sum(linha["facts"] for linha in linhas)
        recusados = sum(linha["rejected"] for linha in linhas)
        taxa = recusados / (fatos + recusados) if fatos + recusados else 0.0
        # (gold/9) por MIL PALAVRAS de cena. O rotulo importa: "gold/1k" com
        # numerador total e denominador medio nao e' citavel, e foi publicado.
        efic = (len(resolve[nome]) / len(alvo)) / (palavras / 1000) if palavras else 0.0
        print(f"  {nome:<44}{len(resolve[nome]):>8}{palavras:>10.0f}"
              f"{taxa:>9.1%}{efic:>8.2f}")


def custo() -> None:
    """Tokens realmente gastos, do `usage` gravado por unidade.

    Os tokens de PENSAMENTO entram na conta e sao faceis de esquecer: eles nao
    aparecem na resposta, nao viram fato nenhum, e sao cobrados como saida. Um
    modelo que nao deixa desliga-los (gemini-2.5-pro) paga isso em toda unidade.
    """
    import collections
    por_arm = collections.defaultdict(lambda: [0, 0, 0, 0])
    for diretorio in HERE.glob("cache-*"):
        prompt, _, modelo = diretorio.name.removeprefix("cache-").partition("-")
        rotulo = (prompt.removeprefix("extract_").split(".")[0] + "/"
                  + modelo.removeprefix("ollama_").removeprefix("vertex_"))
        for caminho in diretorio.glob("*.json"):
            uso = json.loads(caminho.read_text(encoding="utf-8")).get("usage") or {}
            if not uso:
                continue                      # Ollama nao reporta; fica de fora
            acc = por_arm[rotulo]
            acc[0] += 1
            acc[1] += uso.get("promptTokenCount", 0)
            acc[2] += uso.get("candidatesTokenCount", 0)
            acc[3] += uso.get("thoughtsTokenCount", 0)
    if not por_arm:
        return
    print("\n=== tokens medidos (so' provedores que reportam usage) ===")
    print(f"  {'arm':<32}{'unid.':>7}{'entrada':>11}{'saida':>10}"
          f"{'pensam.':>10}{'pensam./unid.':>15}")
    for nome, (n, entrada, saida, pensou) in sorted(por_arm.items()):
        print(f"  {nome:<32}{n:>7}{entrada:>11,}{saida:>10,}{pensou:>10,}"
              f"{pensou / max(n, 1):>15,.0f}")
    print("  pensamento e' cobrado como saida e NAO vira fato: um modelo que nao")
    print("  deixa desliga-lo paga esse pedagio em toda unidade.")


if __name__ == "__main__":
    main()
    custo()
