"""Modelos de raciocínio precisam de `think: false` ou devolvem resposta VAZIA.

O default era `False if think is None and model.startswith("gemma")`, ou seja,
só cobria o gemma. Qualquer outro modelo de raciocínio — inclusive o `gpt-oss`,
que o próprio comentário ao lado citava como exemplo — gastava todo o
`num_predict` pensando e devolvia conteúdo vazio, sem erro e sem aviso.
Custou ~40 min de diagnóstico no experimento do extrator de 2026-07-30, onde
`qwen3.5:27b` retornava string vazia em 39s.

O default passa a ser `False` para todos. Medido contra o Ollama antes de
mudar: enviar `think:false` para `qwen2.5:0.5b` e `qwen2.5-coder:14b` — ambos
sem raciocínio — produz resposta IDÊNTICA a omitir o campo, sem erro. Então
ligar o default para todo mundo conserta os que pensam e não mexe nos que não
pensam.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.reader.clients import OllamaClient  # noqa: E402


def test_modelo_de_raciocinio_nao_gemma_tem_think_desligado():
    """A regressão concreta: qwen3.5 devolvia string vazia."""
    assert OllamaClient(model="qwen3.5:27b").think is False


def test_gpt_oss_tambem_o_exemplo_citado_no_proprio_comentario():
    assert OllamaClient(model="gpt-oss:20b").think is False


def test_gemma_continua_desligado():
    assert OllamaClient(model="gemma4:12b").think is False


def test_modelo_sem_raciocinio_tambem_recebe_o_campo():
    """Inócuo, e medido: think:false devolve a mesma resposta que omitir."""
    assert OllamaClient(model="qwen2.5:0.5b").think is False


def test_um_pedido_explicito_de_think_true_e_respeitado():
    """O default não pode sequestrar quem pediu raciocínio de propósito."""
    assert OllamaClient(model="qwen3.5:27b", think=True).think is True


def test_o_campo_entra_no_payload():
    client = OllamaClient(model="qwen3.5:27b")
    assert client._build_payload("s", "u")["think"] is False


def test_think_true_entra_no_payload_como_true():
    client = OllamaClient(model="qwen3.5:27b", think=True)
    assert client._build_payload("s", "u")["think"] is True
