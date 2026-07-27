"""Bancada de replay offline do loop melhoria-leitor.

Serve à fase de HIPÓTESES: medir um candidato write-side contra a escolha REAL
do seletor antes de implementá-lo. A alternativa — inferir da lente de portador
("o gold passou a existir em algum valor da cena") — já enganou o loop duas
vezes: o l3c1 previu 17 portadores e recuperou 4, e uma variante do l3c2 media
+12 por portador e −4 contra o seletor real.

Duas peças, com custos muito diferentes:

- `carrega_cenas()` reconstrói as 422 cenas 100% do cache, sem LLM nenhum. O
  cliente usado levanta exceção em cache miss, então um resultado silenciosamente
  degradado é impossível.
- `replay_seletor()` é a parte cara: chama o gemma4:12b uma vez por pergunta.
  Persiste por semente; rode com pelo menos duas antes de acreditar num efeito.

`valida_bancada()` não é opcional: compara o replay com as rows oficiais e diz
em quantos ids a bancada reproduz o pipeline. Abaixo de ~0.95 as medições não
são evidência de nada.

Acoplamento conhecido: o cache de cenas é um pickle de objetos Scene/Slot. Se
essas classes mudarem, apague data/bancada/ (ou passe reconstruir=True).
"""
import json
import pickle
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, NamedTuple

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from scene_memory.datasets.base import load as load_dataset            # noqa: E402
from scene_memory.eval.e2e import (_val_tokens, obj_match,             # noqa: E402
                                   substring_match_relaxed)
from scene_memory.eval.sq_shared import _retrieve_scene                # noqa: E402
from scene_memory.reader.clients import OllamaClient                   # noqa: E402
from scene_memory.retrieve.base import make as make_retriever          # noqa: E402
from scene_memory.scene.query import (merged_pool, pick_from_pool,     # noqa: E402
                                      resolve_query_merged, select_slot_llm)
from scene_memory.scene.scene import Scene, Slot, SlotValue            # noqa: E402

# Protocolo congelado do lote — mudar qualquer um destes invalida a comparação
# pareada com a baseline, não só o cache.
DATASET = "lme_heldout_s"
RETRIEVER = "bm25"
K = 5
VERSION = "v4"
PASSES = 2
ASSISTANT = "a1"
MERGE_SIM = 0.5
MODELO = "gemma4:12b"

BANCADA_DIR = RAIZ / "data" / "bancada"
WORKERS_PADRAO = 6
CONCORDANCIA_MINIMA = 0.95


class Escolha(NamedTuple):
    """Uma decisão do seletor real para uma pergunta."""
    id_questao: str
    slot_key: str | None
    none_explicito: bool
    n_slots: int


class Efeito(NamedTuple):
    """Efeito medido de um candidato contra a escolha real do seletor."""
    ganhos: list[str]
    perdas: list[str]

    @property
    def net(self) -> int:
        return len(self.ganhos) - len(self.perdas)


class ClienteSoCache:
    """Cliente que se recusa a chamar o LLM: garante que a reconstrução das
    cenas é leitura de cache pura. Um miss vira erro, nunca extração silenciosa
    (que levaria horas e mudaria o que está sendo medido)."""
    model = MODELO
    name = f"ollama:{MODELO}"
    seed = 42

    def complete(self, system: str, user: str) -> str:
        raise RuntimeError("cache miss: a bancada não extrai, só lê o cache")


def _caminho_cenas() -> Path:
    assinatura = f"{DATASET}.{RETRIEVER}k{K}.{VERSION}x{PASSES}.{ASSISTANT}"
    return BANCADA_DIR / f"cenas.{assinatura}.pkl"


def carrega_cenas(reconstruir: bool = False) -> list[tuple]:
    """As 422 (exemplo, cena) do protocolo congelado, do cache e persistidas.

    Reconstruir custa minutos; dentro de um lote as cenas não mudam, então os
    ciclos seguintes devem reaproveitar o pickle."""
    caminho = _caminho_cenas()
    if caminho.exists() and not reconstruir:
        with caminho.open("rb") as arquivo:
            return pickle.load(arquivo)

    exemplos = load_dataset(DATASET)
    retriever = make_retriever(RETRIEVER)
    cliente = ClienteSoCache()
    cenas = []
    for exemplo in exemplos:
        _top, scene = _retrieve_scene(retriever, exemplo, K, cliente, VERSION,
                                      passes=PASSES, assistant_version=ASSISTANT)
        cenas.append((exemplo, scene))

    BANCADA_DIR.mkdir(parents=True, exist_ok=True)
    with caminho.open("wb") as arquivo:
        pickle.dump(cenas, arquivo)
    return cenas


def cena_transformada(scene: Scene, transforma: Callable[[str, str, str], str]) -> Scene:
    """Cena nova com os objetos reescritos por transforma(subject, relation, obj).

    Chaves de slot intactas — esta é a família 'corrigir o valor dentro de um
    slot que o seletor já escolhe'. Não muta a cena original: candidatos
    concorrentes precisam partir do mesmo estado."""
    nova = Scene()
    for chave, slot in scene.slots.items():
        nova.slots[chave] = Slot(
            subject=slot.subject,
            relation=slot.relation,
            key=chave,
            values=[SlotValue(obj=transforma(slot.subject, slot.relation, valor.obj),
                              unit=valor.unit)
                    for valor in slot.values],
        )
    return nova


def replay_seletor(cenas: list[tuple], semente: int,
                   workers: int = WORKERS_PADRAO,
                   reconstruir: bool = False) -> list[Escolha]:
    """Escolha real do seletor (gemma4:12b, strict) para cada pergunta.

    A parte cara da bancada — persistida por semente. Um efeito que só aparece
    numa semente é ruído do seletor (flip rate medido em ~6.5%), não mecanismo."""
    caminho = BANCADA_DIR / f"escolhas.seed{semente}.json"
    ids_pedidos = [exemplo.id for exemplo, _scene in cenas]
    if caminho.exists() and not reconstruir:
        salvo = json.loads(caminho.read_text())
        # Um replay parcial (subconjunto, ou interrompido) não pode passar por
        # completo: relê os ids gravados e só reaproveita se cobrirem o pedido.
        if salvo.get("ids") == ids_pedidos:
            return [Escolha(**registro) for registro in salvo["escolhas"]]
        print(f"replay salvo da semente {semente} não cobre estas {len(ids_pedidos)} "
              f"perguntas ({len(salvo.get('ids', []))} gravadas); refazendo")

    escolhas: list[Escolha | None] = [None] * len(cenas)
    inicio = time.time()

    def processa(indices: list[int]) -> None:
        seletor = OllamaClient(model=MODELO, seed=semente)
        for indice in indices:
            exemplo, scene = cenas[indice]
            slot, none_explicito = select_slot_llm(scene, exemplo.query, seletor)
            escolhas[indice] = Escolha(id_questao=exemplo.id,
                                       slot_key=slot.key if slot else None,
                                       none_explicito=none_explicito,
                                       n_slots=len(scene.slots))

    fatias = [list(range(len(cenas)))[inicio_fatia::workers] for inicio_fatia in range(workers)]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(processa, fatias))

    faltando = [indice for indice, escolha in enumerate(escolhas) if escolha is None]
    if faltando:
        raise RuntimeError(f"replay incompleto: {len(faltando)} perguntas sem escolha")

    BANCADA_DIR.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(
        {"ids": ids_pedidos,
         "escolhas": [escolha._asdict() for escolha in escolhas]},
        ensure_ascii=False))
    print(f"replay semente {semente}: {len(escolhas)} escolhas em {time.time() - inicio:.0f}s")
    return [escolha for escolha in escolhas if escolha is not None]


def resposta_da_escolha(scene: Scene, escolha: Escolha, query: str,
                        strict: bool = True) -> str | None:
    """O objeto que o pipeline responderia, dada a escolha do seletor.
    None = abstenção (o `cur is None` do eval real, que não pode acertar).

    Replica resolve_query_llm_select passo a passo: com slot escolhido, merge de
    irmãos ao redor dele; SEM slot, só o -1 explícito abstém sob strict — falha
    de parse cai no resolvedor heurístico, não em resposta vazia. Modelar isso
    errado inventaria abstenções que o pipeline não faz."""
    if escolha.slot_key is not None:
        slot = scene.slots.get(escolha.slot_key)
        if slot is None:
            raise KeyError(
                f"slot {escolha.slot_key!r} sumiu da cena de {escolha.id_questao}: a bancada "
                "só modela transformações que PRESERVAM as chaves de slot (mudar o valor "
                "dentro do slot). Mecanismo que cria ou renomeia slot muda a própria escolha "
                "do seletor e não pode ser medido por replay.")
        escolhido = pick_from_pool(merged_pool(scene, slot, MERGE_SIM), query, prev_aware=True)
        return escolhido.obj if escolhido else None
    if strict and escolha.none_explicito:
        return None
    escolhido = resolve_query_merged(scene, query, merge_sim=MERGE_SIM, prev_aware=True)
    return escolhido.obj if escolhido else None


def acertos_da_bancada(cenas: list[tuple], escolhas: list[Escolha],
                       transforma: Callable[[str, str, str], str] | None = None) -> dict[str, bool]:
    """Acerto por id sob a transformação (None = baseline reproduzida)."""
    escolha_por_id = {escolha.id_questao: escolha for escolha in escolhas}
    acertos = {}
    for exemplo, scene in cenas:
        escolha = escolha_por_id.get(exemplo.id)
        if escolha is None:
            continue
        cena_alvo = scene if transforma is None else cena_transformada(scene, transforma)
        resposta = resposta_da_escolha(cena_alvo, escolha, exemplo.query)
        acertos[exemplo.id] = (resposta is not None
                               and obj_match(resposta, exemplo.gold_answer or ""))
    return acertos


def valida_bancada(acertos_replay: dict[str, bool], rows_oficiais: Path) -> float:
    """Concordância id a id entre a bancada e as rows oficiais da baseline.

    Sem isto a bancada é uma simulação não auditada: o l3c2 só pôde propor com
    confiança porque mediu 417/422 de concordância antes."""
    oficial = json.loads(rows_oficiais.read_text(encoding="utf-8"))
    acerto_oficial = {row["id"]: bool(row["obj_hit"]) for row in oficial["rows"]}
    comuns = sorted(set(acertos_replay) & set(acerto_oficial))
    if not comuns:
        raise ValueError(f"nenhum id em comum entre a bancada e {rows_oficiais}")
    concordantes = sum(1 for id_questao in comuns
                       if acertos_replay[id_questao] == acerto_oficial[id_questao])
    return concordantes / len(comuns)


def mede_candidato(cenas: list[tuple], escolhas: list[Escolha],
                   acertos_base: dict[str, bool],
                   transforma: Callable[[str, str, str], str]) -> Efeito:
    """Ganhos e perdas do candidato contra a baseline, na mesma semente."""
    acertos_novos = acertos_da_bancada(cenas, escolhas, transforma)
    ganhos = sorted(id_questao for id_questao, acertou in acertos_novos.items()
                    if acertou and not acertos_base.get(id_questao, False))
    perdas = sorted(id_questao for id_questao, acertou in acertos_novos.items()
                    if not acertou and acertos_base.get(id_questao, False))
    return Efeito(ganhos=ganhos, perdas=perdas)


def caminho_match(pred: str, gold: str) -> str:
    """Qual cláusula do obj_match creditou o acerto.

    Existe para separar regressão real de perda de crédito indevido: acertos que
    só vivem pela cláusula pred⊆gold ('$75' contra gold '$0.75') caem quando o
    valor do slot fica mais completo, e isso não é o mecanismo piorando."""
    if not obj_match(pred, gold):
        return "nenhum"
    if substring_match_relaxed(pred, gold):
        return "substring"
    tokens_pred, tokens_gold = _val_tokens(pred), _val_tokens(gold)
    numeros = {token for token in tokens_gold if any(char.isdigit() for char in token)}
    if numeros and numeros <= tokens_pred:
        return "numerico"
    if tokens_gold <= tokens_pred:
        return "gold_em_pred"
    return "pred_em_gold"
