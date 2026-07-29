"""Configuração do pipeline, com o protocolo congelado como default.

Existe porque a API de hoje pede seis parâmetros soltos em duas assinaturas
diferentes (`version`, `passes`, `assistant_version` na extração; `merge_sim`,
`prev_aware`, `strict` na resolução), e nenhum consumidor de fora tem como
saber o que é 'v4' ou 'a1'. Aqui eles viram um objeto só, com os valores do
protocolo congelado da pesquisa — quem não souber o que está fazendo não
precisa escolher nada.

Isto é código de DEMO propondo uma forma, não API da biblioteca. Se a forma
provar valer, ela sobe para scene_memory (ver ACHADOS.md, achado 5).
"""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Protocolo:
    """Os parâmetros que definem o comportamento do pipeline ponta a ponta.

    Os defaults são o protocolo congelado do prereg-heldout: mudá-los torna
    qualquer medição incomparável com a pesquisa, então mudança é decisão
    explícita de quem chama, não conveniência.
    """
    modelo: str = "gemma4:12b"
    host: str = "http://localhost:11434"

    # --- escrita (extração texto -> triplas) ---
    versao_extrator: str = "v1"          # precision-leaning instead of recall-leaning
    passadas: int = 1                    # single extraction pass for more accuracy
    versao_assistente: str = "a1"        # composição por falante

    # --- leitura (pergunta -> slot -> valor) ---
    similaridade_de_merge: float = 0.5   # Jaccard entre relações irmãs
    consciente_do_anterior: bool = True  # pergunta por estado anterior devolve o superseded
    abstencao_estrita: bool = True       # -1 do seletor é abstenção, sem fallback

    # --- geração da resposta em linguagem natural ---
    tokens_da_resposta: int = 160        # o cliente de extração usa 32: trunca uma frase

    def com(self, **mudancas) -> "Protocolo":
        """Cópia com campos trocados — nunca muta o protocolo em uso."""
        campos_validos = {campo for campo in self.__dataclass_fields__}
        desconhecidos = set(mudancas) - campos_validos
        if desconhecidos:
            raise ValueError(f"campos desconhecidos no protocolo: {sorted(desconhecidos)}")
        return replace(self, **mudancas)


PROTOCOLO_CONGELADO = Protocolo()
