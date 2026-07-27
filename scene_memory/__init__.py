"""Scene-Layer Memory — MVP + benchmark harness. See spec-scene-memory-mvp.md.

Public API: `extract_session_facts` (text->memory extraction, the write-side
asset) and `Scene` (`Scene.from_multi` builds the deconflicted scene from the
extracted triples). Everything else is eval-harness plumbing.
"""
from .scene.scene import Scene
from .scene.session_facts import extract_session_facts

__all__ = ["Scene", "__version__", "extract_session_facts"]
__version__ = "0.0.0"
