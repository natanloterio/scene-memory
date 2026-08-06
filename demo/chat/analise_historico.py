"""Módulo para análise do histórico de chat entre usuário e IA.

Este módulo fornece funcionalidades para analisar o histórico de conversas
armazenado na memória de cena, permitindo insights sobre padrões de interação,
tópicos discutidos e eficácia da memória.
"""

from collections import Counter
from typing import List, Dict, Any
from scene_memory import Scene
from scene_memory.scene.canon import canon_subject


class AnalisadorDeHistorico:
    """Analisador de histórico de chat com funcionalidades de análise de padrões."""

    def __init__(self, cena: Scene):
        self.cena = cena

    def contar_turnos_por_falante(self) -> Dict[str, int]:
        """Conta quantos turnos cada falante tem na memória."""
        contador = Counter()
        for slot in self.cena.slots.values():
            for valor in slot.values:
                falante = getattr(valor.unit, 'speaker', 'desconhecido')
                contador[falante] += 1
        return dict(contador)

    def obter_topicos_principais(self, limite: int = 10) -> List[tuple[str, int]]:
        """Obtém os tópicos mais mencionados com base nos sujeitos canônicos."""
        contador = Counter()
        for slot in self.cena.slots.values():
            sujeito_canonico = canon_subject(slot.subject)
            if sujeito_canonico:  # Apenas conta sujeitos não vazios
                contador[sujeito_canonico] += 1
        return contador.most_common(limite)

    def analisar_conflitos(self) -> Dict[str, Any]:
        """Analisa conflitos na memória (slots com múltiplos valores)."""
        slots_conflitantes = self.cena.conflicts()
        return {
            "total_slots_conflitantes": len(slots_conflitantes),
            "slots_conflitantes": [
                {
                    "chave": slot.key,
                    "sujeito": slot.subject,
                    "relacao": slot.relation,
                    "valores": [v.display for v in slot.values]
                }
                for slot in slots_conflitantes[:5]  # Limita a 5 para não sobrecarregar
            ]
        }

    def obter_resumo_estatisticas(self) -> Dict[str, Any]:
        """Obtém um resumo estatístico da memória."""
        stats = self.cena.stats()
        return {
            "total_slots": stats["slots"],
            "slots_com_conflito": stats["conflict_slots"],
            "slots_abertos": stats["open_slots"],
            "turnos_por_falante": self.contar_turnos_por_falante(),
            "topicos_principais": self.obter_topicos_principais(5)
        }

    def buscar_por_palavra_chave(self, palavra_chave: str) -> List[Dict[str, Any]]:
        """Busca slots que contenham uma palavra-chave."""
        resultados = []
        palavra_chave_lower = palavra_chave.lower()

        for slot in self.cena.slots.values():
            # Verifica no sujeito
            if palavra_chave_lower in slot.subject.lower():
                resultados.append({
                    "tipo": "subject",
                    "chave": slot.key,
                    "conteudo": slot.subject,
                    "valores": [v.display for v in slot.values]
                })

            # Verifica na relação
            if palavra_chave_lower in slot.relation.lower():
                resultados.append({
                    "tipo": "relation",
                    "chave": slot.key,
                    "conteudo": slot.relation,
                    "valores": [v.display for v in slot.values]
                })

            # Verifica nos valores
            for valor in slot.values:
                if palavra_chave_lower in valor.display.lower():
                    resultados.append({
                        "tipo": "value",
                        "chave": slot.key,
                        "conteudo": valor.display,
                        "valores": [v.display for v in slot.values]
                    })
                    break  # Evita duplicatas para o mesmo slot

        return resultados

    def analisar_padroes_pergunta_resposta(self) -> Dict[str, Any]:
        """Analisa padrões de perguntas e respostas."""
        perguntas = []
        respostas = []

        for slot in self.cena.slots.values():
            for valor in slot.values:
                texto = valor.display.lower()
                if "?" in texto or any(palavra in texto for palavra in ["qual", "quem", "onde", "quando", "como", "por que"]):
                    perguntas.append({
                        "slot": slot.key,
                        "texto": valor.display,
                        "timestamp": valor.unit.ts
                    })
                else:
                    respostas.append({
                        "slot": slot.key,
                        "texto": valor.display,
                        "timestamp": valor.unit.ts
                    })

        return {
            "total_perguntas": len(perguntas),
            "total_respostas": len(respostas),
            "perguntas_recentes": sorted(perguntas, key=lambda x: x["timestamp"], reverse=True)[:5],
            "respostas_recentes": sorted(respostas, key=lambda x: x["timestamp"], reverse=True)[:5]
        }


def formatar_relatorio(analise: Dict[str, Any]) -> str:
    """Formata uma análise em um relatório legível."""
    linhas = []
    linhas.append("=" * 50)
    linhas.append("CHAT HISTORY ANALYSIS REPORT")
    linhas.append("=" * 50)

    if "total_slots" in analise:
        linhas.append("\nOverall statistics:")
        linhas.append(f"  Total slots: {analise['total_slots']}")
        linhas.append(f"  Slots in conflict: {analise['slots_com_conflito']}")
        linhas.append(f"  Open slots: {analise['slots_abertos']}")

        linhas.append("\nTurns per speaker:")
        for falante, count in analise['turnos_por_falante'].items():
            linhas.append(f"  {falante}: {count} {'turn' if count == 1 else 'turns'}")

        linhas.append("\nMain topics:")
        for topico, count in analise['topicos_principais']:
            linhas.append(f"  {topico}: {count} {'mention' if count == 1 else 'mentions'}")

    if "total_perguntas" in analise:
        linhas.append("\nQuestion/answer patterns:")
        linhas.append(f"  Total questions: {analise['total_perguntas']}")
        linhas.append(f"  Total answers: {analise['total_respostas']}")

    linhas.append("\n" + "=" * 50)
    return "\n".join(linhas)