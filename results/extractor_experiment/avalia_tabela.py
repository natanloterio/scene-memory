import sys, json, threading, importlib, re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0,'.'); sys.path.insert(0,'results/extractor_experiment')
sys.argv=['x']
import curva_orcamento as C
from cache_paths import caminho, cliente_de
from extract_qwen import Extracted, render
from aterrar_aparado import aparar
from tabela_para_triplas import triplas
from leitor import responder, corrigir, cliente_leitor
from scene_memory import datasets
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
mod=importlib.import_module('extract_uniao')
d=next(H.glob('cache-extract_uniao.*-vertex_gemini-3-flash-preview'))
so_fatos={}; com_tab={}; com_tabela=set()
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
    so_fatos[q]=render(fs).split("\n")
    tt=[]
    for u in tops[q]: tt+=triplas(u.text[:24000])
    if tt: com_tabela.add(q)
    com_tab[q]=so_fatos[q]+[f"{s} {rr}: {o}" for s,rr,o,_ in tt]
local=threading.local()
def _cli():
    if not hasattr(local,'c'): local.c=cliente_leitor()
    return local.c
def rodar(nome, mapa):
    mems={q: C.selecionar(mapa[q], str(ex[q].query), 600) for q in ids}
    with ThreadPoolExecutor(16) as p:
        resp=list(p.map(lambda q: responder(mems[q], str(ex[q].query), _cli()), ids))
    with ThreadPoolExecutor(16) as p:
        notas=list(p.map(lambda t: corrigir(str(ex[t[0]].query), str(ex[t[0]].gold_answer),
                                            t[1], _cli()), list(zip(ids,resp))))
    ok={q for q,n in zip(ids,notas) if n is True}
    nas_tab=len(ok & com_tabela)
    print(f"  {nome:<28} {len(ok)}/44   nas {len(com_tabela)} com tabela: {nas_tab}", flush=True)
    return ok, {q:a for q,a in zip(ids,resp)}
print(f"perguntas cujo contexto tem tabela: {sorted(com_tabela)}", flush=True)
a,ra=rodar("so fatos", so_fatos)
b,rb=rodar("fatos + tabela em triplas", com_tab)
print(f"\n  ganhou: {sorted(b-a)}   perdeu: {sorted(a-b)}")
for q in sorted((b-a)|(a-b)):
    print(f"    {q}\n       gabarito: {str(ex[q].gold_answer)[:95]}")
    print(f"       so fatos: {ra[q][:95]}")
    print(f"       c/ tabela: {rb[q][:95]}")
