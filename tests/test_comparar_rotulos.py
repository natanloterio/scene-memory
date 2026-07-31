"""O rotulo de um arm tem de identificar o arm.

A primeira versao de comparar.py cortava o nome do arquivo em 14 caracteres, e
'extract_qwen-ollama_gemma4_12b' e 'extract_qwen-ollama_qwen3.5_27b' apareciam
os dois como 'extract_qwen-o'. Uma tabela com duas colunas de mesmo nome e' pior
que nenhuma tabela — e comparar.py existe exatamente para impedir leitura errada
entre arms, que ja custou quatro retratacoes neste experimento.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "results" / "extractor_experiment"))

from comparar import rotular  # noqa: E402


def test_prompt_e_modelo_ficam_ambos_visiveis():
    assert rotular("results-extract_qwen-ollama_gemma4_12b") == "qwen/gemma4_12b"


def test_arms_de_mesmo_prompt_e_modelos_diferentes_nao_colidem():
    """A regressao concreta: os dois viravam 'extract_qwen-o'."""
    a = rotular("results-extract_qwen-ollama_gemma4_12b")
    b = rotular("results-extract_qwen-ollama_qwen3.5_27b")
    assert a != b


def test_arms_de_mesmo_modelo_e_prompts_diferentes_nao_colidem():
    assert (rotular("results-extract_v2-ollama_gemma4_12b")
            != rotular("results-extract_v3-ollama_gemma4_12b"))


@pytest.mark.parametrize("provedor,esperado", [
    ("ollama_gemma4_12b", "qwen/gemma4_12b"),
    ("vertex_gemini-3-flash-preview", "qwen/gemini-3-flash-preview"),
    ("openai_gpt-4o-mini", "qwen/gpt-4o-mini"),
])
def test_prefixo_do_provedor_sai_mas_o_modelo_fica_inteiro(provedor, esperado):
    assert rotular(f"results-extract_qwen-{provedor}") == esperado


def test_hifen_no_nome_do_modelo_nao_e_confundido_com_o_separador():
    """O separador prompt/modelo e' o PRIMEIRO hifen; o resto pertence ao modelo."""
    assert rotular("results-extract_v3-vertex_gemini-2.5-pro") == "v3/gemini-2.5-pro"
