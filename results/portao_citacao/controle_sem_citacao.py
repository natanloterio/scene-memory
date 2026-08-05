"""Braço de CONTROLE do portão: hoje, mesmas cenas, prompt SEM citação.

O run das 422 comparou contra a base congelada e deu +2 perguntas (p=0.86) —
mas as cenas de hoje têm 1286 palavras contra as 596 de quando a base foi
medida. Ou seja, aquele pareamento variava DUAS coisas: o prompt e a cena.

Este driver isola o prompt. Roda o MESMO código, o MESMO cache e as MESMAS
cenas de hoje, trocando apenas a constante que `answer()` usa: no lugar do
`SYSTEM_CITED`, o `SYSTEM` original. Assim o par (controle de hoje, citado de
hoje) difere em uma variável só.

A troca funciona porque `answer()` resolve `SYSTEM_LEITOR_CITADO` do dicionário
do módulo em tempo de chamada, não o captura na definição.
"""
import runpy
import sys

import scene_memory.memory as memoria
from scene_memory.scene.answer import SYSTEM, SYSTEM_CITED

assert memoria.SYSTEM_LEITOR_CITADO is SYSTEM_CITED, (
    "esperava que answer() estivesse usando o prompt citado antes da troca")
memoria.SYSTEM_LEITOR_CITADO = SYSTEM
assert memoria.SYSTEM_LEITOR_CITADO is SYSTEM

print("CONTROLE: answer() vai usar o SYSTEM original, sem pedir citação.")
print(f"  prompt em uso termina em: ...{SYSTEM[-60:]!r}")
print()

SAIDA = ("/tmp/claude-1000/-media-loterio-workspace-workspace-research-scene-memory"
         "/d6e6e6dd-b821-4651-9485-49f9c3b89b2d/scratchpad/portao_controle_422.json")
sys.argv = ["scene_memory.cli", "scene-read",
            "--dataset", "lme_heldout_s",
            "--resolver-model", "ollama:gemma4:12b",
            "--reader-model", "ollama:gemma4:12b",
            "--version", "v4", "--extract-passes", "2",
            "--out", SAIDA]
runpy.run_module("scene_memory.cli", run_name="__main__")
