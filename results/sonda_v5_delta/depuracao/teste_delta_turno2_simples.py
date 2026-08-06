#!/usr/bin/env python3
"""
Script de teste MUITO simples para verificar conectividade com o Ollama e emissão de tool_calls.
"""

import json
import urllib.request

# --- Configurações ---
URL = "http://localhost:11434/api/chat"
MODELO = "gemma4:12b"

# --- Definição da Tool ---
TOOL_UPDATE = {
    "type": "function",
    "function": {
        "name": "update_slot",
        "description": "Ferramenta de teste para operações delta.",
        "parameters": {
            "type": "object",
            "properties": {
                "subject": {"type": "string"},
                "relation": {"type": "string"},
                "operation": {"type": "string", "enum": ["add", "subtract"]},
                "amount": {"type": "string"},
            },
            "required": ["subject", "relation", "operation", "amount"],
        },
    },
}

# --- Função para chamar o modelo ---
def chama_modelo_simples():
    """Chama o modelo com um prompt muito simples."""
    corpo = {
        "model": MODELO,
        "stream": False,
        "messages": [
            {"role": "system", "content": "Você é um assistente que soma 5 a um número. Use a ferramenta update_slot para isso. Exemplo: se o número for 10, chame update_slot(subject='teste', relation='valor', operation='add', amount='5'). Responda apenas com a chamada da ferramenta ou 'none'."},
            {"role": "user", "content": "O número é 10. Some 5 a ele usando update_slot."}
        ],
        "tools": [TOOL_UPDATE],
        "options": {"seed": 42, "temperature": 0}
    }

    requisicao = urllib.request.Request(
        URL,
        json.dumps(corpo).encode("utf-8"),
        {"Content-Type": "application/json"}
    )

    try:
        with urllib.request.urlopen(requisicao, timeout=120) as resposta:
            return json.loads(resposta.read())
    except Exception as e:
        print(f"Erro na requisição: {e}")
        return None

# --- Execução do Teste ---
if __name__ == "__main__":
    print(f"Testando {MODELO} com um prompt MUITO simples...")
    resposta = chama_modelo_simples()

    if resposta:
        print("Resposta completa do modelo:")
        print(json.dumps(resposta, indent=2, ensure_ascii=False))

        message = resposta.get("message", {})
        tool_calls = message.get("tool_calls")

        if tool_calls:
            print("\n--- TOOL CALLS DETECTADAS ---")
            for i, call in enumerate(tool_calls):
                print(f"Tool Call {i+1}:")
                print(json.dumps(call, indent=2, ensure_ascii=False))
        else:
            print("\n--- NENHUMA TOOL CALL FOI DETECTADA ---")
            print(f"Content da resposta: {message.get('content', 'N/A')}")
    else:
        print("Falha ao obter resposta do modelo.")