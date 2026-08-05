# Portão da citação — resultado

Data: 2026-08-05. **PASSOU.** Pedir citação ao leitor não custa acurácia.

## O experimento limpo

Dois braços rodados no MESMO dia, com o MESMO cache e as MESMAS cenas
(1286,6 palavras nos dois), variando só o prompt. Pareado por pergunta, n=422,
`lme_heldout_s`.

| braço | acertos | acurácia |
|---|---|---|
| controle (`SYSTEM`) | 120/422 | 0.2844 |
| citado (`SYSTEM_CITED`) | 122/422 | 0.2891 |

Delta **+2 perguntas** (+0.0047). Discordantes: 4 acerto→erro, 6 erro→acerto.
McNemar exato **p = 0.754** — indistinguível de nenhuma mudança. O efeito
mínimo detectável declarado no prereg é de 4 a 5 pontos; o observado é 0,47.

Por categoria, nada se move além do ruído: multi-session +2, preference +1,
user 0, assistant 0, temporal-reasoning −1 (em 133).

O risco que justificava este portão era o registrado em `scene/answer.py`:
empilhar instruções já custou −15 em 156. Não se repetiu aqui.

## Uma armadilha que este portão quase caiu

A primeira comparação foi contra a base congelada
(`results/frozen_sceneread_rows.json`) e deu o mesmo +2 — mas as cenas de hoje
têm 1286 palavras contra as 596 de quando aquela base foi medida. Aquele
pareamento variava DUAS coisas, prompt e cena, e não podia atribuir nada ao
prompt. Daí o braço de controle.

O desfecho valida as duas coisas: o controle de hoje reproduz **exatamente** o
0.2844 congelado. Ou seja, a cena dobrou de tamanho e a acurácia não se moveu —
e a base congelada segue válida como referência.

Evidência do isolamento: contra a base congelada havia 34 pares discordantes
(16+18); entre os dois braços de hoje há 10 (4+6). Os 24 extras vieram da
diferença de cena, não do prompt.

## Arquivos

- `portao_controle_422.json` — braço sem citação, hoje
- `portao_citado_422.json` — braço com citação, hoje
- `portao_citado_150.json` — pré-checagem (não cobre temporal nem assistant)
- `compara_portao.py` — comparação pareada com McNemar exato
- `controle_sem_citacao.py` — driver do controle (troca só a constante do prompt)
