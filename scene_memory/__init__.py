"""Scene-Layer Memory — MVP + benchmark harness. See spec-scene-memory-mvp.md.

Public API:

- `LLMClient` / `make_client` / `register_client` — o contrato do provedor de
  LLM, como obter um por spec ('ollama:gemma4:12b') e como plugar um que a
  biblioteca não conhece.
- `SceneMemory` — memória de uma conversa: entra texto, a cena se atualiza. É o
  ponto de entrada de quem só quer usar a biblioteca; ele monta MemoryUnit,
  cuida do cache, aplica o reparo e separa afirmação de pergunta.
  `SceneMemory.answer(pergunta)` é a LEITURA, e é a única. Havia outros dois
  caminhos públicos — `SceneMemory.ask` (resolvia UM slot) e `FactStore.recall`
  (nem chama modelo) — e nada na assinatura dizia qual escolher. Os números da
  pesquisa saem todos do caminho de `answer`; os outros dois viraram privados.
- `split_utterance` / `Utterance` — o que um turno AFIRMA e o que ele PERGUNTA.
  Primeiro passo de qualquer consumidor conversacional: ingerir uma pergunta faz
  o extrator inventar fato a partir dela (medido em demo/chat/ACHADOS.md).
- `extract_session_facts` — extração texto->memória, o ativo write-side.
- `build_scene` — monta a cena JÁ com os mecanismos write-side que a pesquisa
  aceitou. `Scene.from_multi` continua sendo o construtor cru.
- `Scene` — a cena: slots, valor corrente, histórico supersedido.

O resto ainda é encanamento do harness de eval, e a lista do que falta sair de
lá está em demo/chat/ACHADOS.md.
"""
from .client import LLMClient, check_client
from .memory import Resposta, SceneMemory, Turn
from .reader.clients import make_client, register_client, set_token_budget
from .scene.answer import Alerta, FatoCitado, SceneRow, scene_rows
from .scene.assembly import build_scene
from .scene.scene import Scene
from .scene.session_facts import extract_session_facts
from .scene.utterance import Utterance, split_utterance

__all__ = ["Alerta", "FatoCitado", "LLMClient", "Resposta", "Scene",
           "SceneMemory", "SceneRow", "Turn", "Utterance", "__version__",
           "build_scene", "check_client", "extract_session_facts",
           "make_client", "register_client", "scene_rows", "set_token_budget",
           "split_utterance"]
__version__ = "0.0.0"
