import sys, json, threading, importlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0,'.'); sys.path.insert(0,'results/extractor_experiment')
sys.argv=['x']
import curva_orcamento as C
from varredura_cota import montar
from cache_paths import caminho, cliente_de
from extract_qwen import Extracted, render
from aterrar_aparado import aparar
from leitor import responder, corrigir, cliente_leitor
from scene_memory import datasets
from scene_memory.eval.e2e import substring_match_relaxed as match
from scene_memory.retrieve.base import make as mk
from scene_memory.scene.answer import wants_assistant_facts
import scene_memory.reader.vertex
H=Path('results/extractor_experiment')
cli=cliente_de('vertex:gemini-3-flash-preview',32768,False)
ex={e.id:e for e in datasets.load('lme_heldout_s')}
alvo=set(json.loads((H/'prediction.json').read_text())['baseline_12_alvo']['ids_que_perdem'])
ids=sorted(i for i,e in ex.items() if e.category=='single-session-assistant'
           and wants_assistant_facts(e.query) and i not in alvo)
r=mk('bm25')
tops={q:[{u.id:u for u in ex[q].units}[h.unit_id]
         for h in r.retrieve(ex[q].units,ex[q].query,5)] for q in ids}
fontes={q:[l for u in tops[q] for l in u.text[:24000].split('\n')] for q in ids}
mod=importlib.import_module('extract_uniao')
d=next(H.glob('cache-extract_uniao.*-vertex_gemini-3-flash-preview'))
fatos={}
for q in ids:
    fs=[]
    for u in tops[q]:
        b=json.loads(caminho(d,q,u,cli,mod.SYSTEM,mod.build_user).read_text())
        fonte=u.text[:24000]
        fs+=[Extracted(**{**f,"qualifiers":tuple(tuple(x) for x in f["qualifiers"])})
             for f in b['facts']]
        for item,motivo in b['rejected']:
            if motivo!='quote not found verbatim in the source': continue
            res=aparar(str(item.get('quote','')), fonte, str(item.get('object','')))
            if not res: continue
            jan,pos=res
            fs.append(Extracted(speaker='',subject=str(item.get('subject','')),
              relation=str(item.get('relation','')),object=str(item.get('object','')),
              quote=jan,start=pos,end=pos+len(jan),qualifiers=()))
    fatos[q]=render(fs).split("\n")

local=threading.local()
def _cli():
    if not hasattr(local,'c'): local.c=cliente_leitor()
    return local.c

def rodar(nome, memoria_de):
    mems={q: memoria_de(q) for q in ids}
    with ThreadPoolExecutor(16) as p:
        resp=list(p.map(lambda q: responder(mems[q], str(ex[q].query), _cli()), ids))
    with ThreadPoolExecutor(16) as p:
        notas=list(p.map(lambda t: corrigir(str(ex[t[0]].query), str(ex[t[0]].gold_answer),
                                            t[1], _cli()), list(zip(ids,resp))))
    lex=sum(match(a, str(ex[q].gold_answer)) for q,a in zip(ids,resp))
    llm=sum(1 for n in notas if n is True)
    ab=sum(1 for n in notas if n is None)
    print(f"  {nome:<34} matcher {lex}/44 | corretor {llm}/44"
          + (f" ({ab} abst.)" if ab else ""), flush=True)
    return {q:(a,n) for q,a,n in zip(ids,resp,notas)}

print("O LEITOR ACERTA? (write-side dizia 43/44 disponivel)", flush=True)
r600=rodar("fatos da uniao, 600 palavras",
           lambda q: C.selecionar(fatos[q], str(ex[q].query), 600))
rodar("texto original, 600 palavras",
      lambda q: C.selecionar(fontes[q], str(ex[q].query), 600))
rodar("texto original das 5 sessoes, inteiro",
      lambda q: "\n".join(fontes[q]))
errou=[q for q,(a,n) in r600.items() if n is not True]
print(f"\n  o leitor erra com fatos/600 em {len(errou)}: {errou}", flush=True)
json.dump({q:{'resposta':a,'certo':n} for q,(a,n) in r600.items()},
          open('/tmp/claude-1000/-media-loterio-workspace-workspace-research-scene-memory/eb73bc5d-dede-42d1-9a39-8c5165602307/scratchpad/leitor600.json','w'), ensure_ascii=False)
