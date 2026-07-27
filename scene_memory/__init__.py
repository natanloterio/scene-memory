"""Scene-Layer Memory — MVP + benchmark harness. See spec-scene-memory-mvp.md.

Public API:

- `split_utterance` / `Utterance` — o que um turno AFIRMA e o que ele PERGUNTA.
  Primeiro passo de qualquer consumidor conversacional: ingerir uma pergunta faz
  o extrator inventar fato a partir dela (medido em demo/chat/ACHADOS.md).
- `extract_session_facts` — extração texto->memória, o ativo write-side.
- `Scene` — `Scene.from_multi` monta a cena deconflitada a partir das triplas.

O resto ainda é encanamento do harness de eval, e a lista do que falta sair de
lá está em demo/chat/ACHADOS.md.
"""
from .scene.scene import Scene
from .scene.session_facts import extract_session_facts
from .scene.utterance import Utterance, split_utterance

__all__ = ["Scene", "Utterance", "__version__", "extract_session_facts", "split_utterance"]
__version__ = "0.0.0"
