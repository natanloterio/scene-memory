# Tabela de eventos datados — veredito: não construir

Investigação de uma das três propostas para temporal-reasoning. Só análise local
sobre resultados e cache já gravados; zero chamada de modelo.

**Barra declarada antes:** líquido ≥ +3 em temporal, sem perder nas outras rotas.

**Veredito:** líquido esperado **0 a +2**, faixa −2 a +3, por **~11 mil chamadas**
de extração. Encosta na barra pelo lado de baixo no melhor caso, com −3 já medido
do outro lado.

## Duas premissas minhas que estavam erradas

**1. A lista das seis estava desatualizada.** Eu incluí *"com qual companhia aérea
voei mais em março e abril"*, que **está certa hoje** — ela consta como errada só
em `resultados_benchmark_completo.json`, de 31/07, que vale 223/422, outra
configuração. A sexta real é `d01c6aa8` (*"que idade eu tinha quando me mudei
para os EUA"*).

**2. O apoio que citei de knowledge-update era +7 e é +1.** Eu usei "fatos +
acervo deu 76 contra 69 do acervo sozinho" como precedente. Errado: o 76 vem de
`c9578d3`, que é licença + recência sobre a base B — mecanismos de prompt. A
contribuição isolada do bloco datado ao lado do texto cru é **69 → 70**, dentro
do ruído.

## As perguntas, uma a uma

| pergunta | rota | resolve? | por quê |
|---|---|---|---|
| bicicleta | tronco | **sim** | mas o prefixo de data, de graça, já resolve — e a rota pagou −3 por ele |
| Valentine's | tronco | **sim** | idem |
| idade | tronco | não | é 32 − 5, não há evento datado |
| marco de negócio | temporal | **piora** | "quatro semanas antes" cai exatamente na sessão do distrator |
| streaming | temporal | tem a resposta, a consulta óbvia erra | precisa de `início = when − duration` |
| museus | temporal | não | mesmo erro em três condições de memória |

## O caso dos museus fecha uma família inteira

As datas de sessão dão a ordem de ouro **exata**. O erro é uma recitação: em
15/01 o usuário diz *"I actually attended a lecture series at the MoCA
**recently**"* e em 22/01 *"I **just came back from** a lecture series at the
MoCA"* — mesmo evento, mesmo palestrante. O leitor lê "attended recently" como
anterior a "just came back".

E o mesmo swap aparece em **três condições de memória**: acervo BM25, ordem
cronológica do acervo inteiro, e seletor de foco. **Não é falta de estrutura nem
de pureza — é leitura.**

## Onde a data mora

Três das seis precisam de data que **não está no cabeçalho da sessão**. E isso
generaliza: **86 das 133 temporais têm ≥50% das sessões num mesmo dia, mediana
77%**; três dos sete alvos têm 100% numa data só. Para essas, a coluna de data de
sessão é constante.

## O que NÃO é gargalo, medido

O extrator já entrega duração, fonte, lugar e modalidade. E a resolução de
expressão temporal acerta **639 de 651** casos mecanicamente checáveis (98%):
"hoje" 99%, "N semanas atrás" 100%, "mês passado" 98%, "ontem" 98%.

Nem a captura da expressão temporal nem a aritmética dela são o problema.

## Custo

O cache de extração datada cobre **2.700 de 25.112** pares (pergunta, sessão) =
10,8%. Faltam **10.636 chamadas** para cobrir o acervo só de temporal e **44.824**
para as 500.

## O teste barato que deve vir antes de qualquer extração

A curva de `k` é monotônica na rota inteira — 104, 109, 114, 118 — mas **nunca foi
isolada só nas 11 erradas**. Esse recorte custa uma releitura, zero extração, e
decide entre "pureza resolve" e "é o leitor". Se der zero como o seletor de foco
deu, a tabela também não tem por onde ganhar.
