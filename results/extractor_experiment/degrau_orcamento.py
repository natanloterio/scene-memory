"""Degrau D com a extracao nova: quanto sobrevive sob orcamento fixo?

A extracao subiu de 34 para 43. O numero do degrau seguinte foi medido ANTES
disso, entao nao descreve mais o sistema.
"""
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
from scene_memory import datasets
from scene_memory.retrieve.base import make as mk
from scene_memory.scene.answer import wants_assistant_facts
import scene_memory.reader.vertex
from juiz import julgar, _cliente_local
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
        p=caminho(d,q,u,cli,mod.SYSTEM,mod.build_user)
        b=json.loads(p.read_text()); fonte=u.text[:24000]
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
def julga(t):
    with ThreadPoolExecutor(20) as p:
        vs=list(p.map(lambda q: julgar(str(ex[q].query),str(ex[q].gold_answer),
                                       t[q],_cliente_local(local)), ids))
    return sum(1 for v in vs if v['suficiente'] is True)
ORC=(150,300,600,1200)
print(f"{'memoria de':<22}" + "".join(f"{o:>7}" for o in ORC) + f"{'  sem limite':>13}")
for nome, fn in (
  ('so fatos (uniao)', lambda q,b: C.selecionar(fatos[q],str(ex[q].query),b)),
  ('so texto original', lambda q,b: C.selecionar(fontes[q],str(ex[q].query),b)),
  ('misto 50/50',      lambda q,b: montar(fontes[q],fatos[q],str(ex[q].query),b,0.5))):
    cel=[julga({q:fn(q,b) for q in ids}) for b in ORC]
    inteiro=julga({q:fn(q,10**6) for q in ids})
    print(f"{nome:<22}" + "".join(f"{x:>7}" for x in cel) + f"{inteiro:>10}")
