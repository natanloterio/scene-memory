# Nota formal — por que a cena vence rankers lexicais no multi-hop com supersession

Estado: rascunho de teoria (26/07/2026). Companheira do `prereg-mh.md`: os
teoremas reduzem a comparação de arquiteturas a um parâmetro mensurável (a
fidelidade de extração $f$) e provam um teto informacional para a classe dos
baselines. Os números de instanciação vêm do `mh_6k` (dev set — exploratórios).

## 1. Modelo de dados

Um **stream de fatos** é uma sequência $F = (x_1, \dots, x_n)$ com
$x_i = (s_i, r_i, o_i, t_i)$: sujeito, relação, objeto e tempo lógico
($t_i = i$). Um **slot** é uma classe de equivalência $\sigma = (s, r)$ sob
canonicalização; $\mathrm{cur}(\sigma) = o_j$ com
$j = \arg\max\{t_i : (s_i, r_i) = \sigma\}$ (*latest-wins*, a semântica do
próprio benchmark). Um slot é de **conflito** se tem $k \ge 2$ valores
distintos ao longo do stream.

Uma **pergunta de $h$ hops** é um caminho
$q = (\sigma_1, \dots, \sigma_h)$ com $s_1$ nomeado na pergunta (âncora) e
$s_{j+1} = \mathrm{cur}(\sigma_j)$ — cada hop parte do valor *atual* do
anterior. A resposta gold é $\mathrm{cur}(\sigma_h)$.

Medido no mh_6k: 96/96 caminhos gold cruzam $\ge 1$ slot de conflito; 55% dos
slots têm update — o regime de conflito não é caso raro, é o caso típico.

## 2. Duas classes de arquitetura

**Classe $\mathcal{L}$ (rankers lexicais stateless).** Pontuadores
$\rho(q, x_i) = g(\phi(q, x_i))$ onde $\phi$ extrai estatísticas de
sobreposição termo-a-termo e comprimento (BM25, grep, tf-idf; embeddings
médios de bag-of-words entram com a mesma estrutura). Crucialmente, $\rho$
**não é função de $t_i$** nem de qualquer estado entre fatos.

**Classe $\mathcal{S}$ (índice estrutural-temporal).** A cena: agrupa por slot
canônico, resolve $\mathrm{cur}(\cdot)$ por $\max(t)$, atravessa por
`by_subject`. Conserva exatamente a feature que $\mathcal{L}$ descarta: a
ordem.

## 3. Teorema 1 — teto informacional de $\mathcal{L}$ em slots de conflito

**Teorema.** Seja um slot de conflito com $k$ versões
$x^{(1)}, \dots, x^{(k)}$ cujos valores têm o mesmo comprimento em tokens e
não ocorrem na pergunta (a pergunta nunca contém a resposta). Então todo
$\rho \in \mathcal{L}$ atribui a mesma pontuação às $k$ versões, e qualquer
desempate independente de $t$ acerta $\mathrm{cur}$ com probabilidade
$\le 1/k$ sob permutação uniforme da ordem das versões.

*Prova.* As versões diferem apenas no valor $o^{(j)}$. Como nenhum token de
$o^{(j)}$ ocorre em $q$, as estatísticas de sobreposição $\phi(q, x^{(j)})$
são idênticas para todo $j$; com comprimentos iguais, a normalização de
comprimento também coincide. Logo $\rho(q, x^{(1)}) = \dots = \rho(q, x^{(k)})$
— empate exato. Um desempate que não lê $t$ é uma função da identidade dos
empatados; sob permutação uniforme das posições, seleciona $\mathrm{cur}$ com
probabilidade $1/k$. $\square$

*Observações.* (i) Com comprimentos distintos, o desempate por comprimento de
BM25 é **não-informativo** sobre validade — o teto vale em esperança sob troca
de valores. (ii) O resultado é sobre o subconjunto de conflito, que no mh_6k é
o caminho inteiro. (iii) Instanciação: bm25_top1 mediu **1/96** — abaixo até
de $1/k$ porque no multi-hop o fato final nem sobrepõe lexicalmente com a
pergunta (colapso composicional: all-hops@10 = 0 em $h \ge 3$).

## 4. Teorema 2 — corretude condicional da travessia

Um extrator produz $\hat{x}_i$; um fato é **fiel** se, após canonicalização,
$(\hat{s}_i, \hat{r}_i)$ cai no slot certo e $\hat{o}_i$ preserva o valor.
Seja $f = \Pr[\text{fato fiel}]$ (i.i.d. como aproximação; ver §7).

**Teorema.** Para uma pergunta de $h$ hops cujo caminho gold cruza $c$ slots
de conflito ($c \le h$), a travessia com resolução $\max(t)$ por hop devolve
$\mathrm{cur}(\sigma_h)$ com probabilidade $\ge f^{\,h + c}$, e no pior caso
de conflito total ($c = h$) $\ge f^{\,2h}$.

*Prova (esboço).* O sucesso requer: os $h$ fatos-corrente do caminho fiéis
(âncora, ponte objeto$\to$sujeito e valor final são funções de
$(\hat{s}, \hat{o})$ desses fatos); e, em cada slot de conflito do caminho, o
fato *superseding* fiel — se ele cair fora do slot, $\max(t)$ devolve o valor
stale. São $h + c$ eventos; sob independência, o produto dá o bound. Falhas
adicionais (regra de parada, empates) só reduzem — daí "$\ge$" ser um lower
bound da probabilidade de *o dado permitir* a resposta, e a acurácia
observada poder excedê-lo quando os eventos são positivamente
correlacionados. $\square$

**Lema (soundness da abstenção).** Se algum hop é irresolúvel (sem âncora,
slot vazio, ponte sem candidato único, empate sem árbitro), a travessia
devolve $\bot$ com o hop de quebra — nunca um valor fabricado. *Prova:*
indução no laço de `resolve_chain`: cada braço ou avança com um `SlotValue`
existente ou retorna $\bot$. $\square$
(A classe $\mathcal{L}$ não tem $\bot$: no mh_6k, bm25 produz 95 erros
*silenciosos* em 96.)

## 5. Corolário — dominância write-side (H-mh1b formal)

$\dfrac{\partial}{\partial f} f^{\,h+c} = (h{+}c)\, f^{\,h+c-1} > 0$, com
ganho **multiplicativo em $h$**: elevar $f$ melhora todas as profundidades de
uma vez, enquanto mecanismos de leitura atacam apenas os termos residuais
(parada, empate). É a forma fechada da tese "o gargalo é escrita, não
leitura".

## 6. Teorema 3 — separação de custo

Com o índice `by_subject` (construção $O(n)$ amortizada uma vez):
travessia $O(h \cdot \bar{d})$ por pergunta, com fan-out médio medido
$\bar{d} \in [1.07, 1.64]$ — efetivamente $O(h)$; menu de desempate
$O(\bar{d})$ tokens, independente de $n$. Na classe $\mathcal{L}$: $O(n)$ por
pergunta, e o menu global correspondente é $O(n)$ tokens (estoura o contexto
do leitor em $n \approx 18{.}332$; truncamento silencioso). A separação
$O(h)$ vs $O(n)$ é estrita e cresce com a escala do benchmark — a claim de
escalabilidade é assintótica, não empírica.

## 7. Instanciação empírica (mh_6k, triplas qwen2.5-coder:14b)

Fidelidade medida contra o ground truth de templates (n=455):

| extração | $f$ completa | $f$ sujeito | $f$ objeto |
|---|---|---|---|
| crua        | 0.796 | 0.873 | 0.980 |
| normalizada (struct_norm) | **0.923** | 0.985 | 1.000 |

Predição do Teorema 2 (bound fraco $f^h$, $f = 0.923$) vs observado
(chain_norm pós-merge):

| $h$ | $f^h$ (predito $\ge$) | observado |
|---|---|---|
| 2 | 0.852 | 0.902 (55/61) |
| 3 | 0.787 | 0.792 (19/24) |
| 4 | 0.726 | 1.000 (11/11) |

O observado respeita o bound em todas as profundidades (a folga em $h{=}4$ é
esperada: os eventos de fidelidade são positivamente correlacionados — fatos
de template raro concentram os erros do extrator fora dos caminhos gold; e
$n{=}11$ é pequeno). O salto de $f$ crua $\to$ normalizada (0.796 $\to$ 0.923)
prevê pelo Corolário §5 o ganho observado da ablação (80.2% $\to$ 88.5%).

## 8. Limites do que está provado

- O Teorema 1 é sobre a classe $\mathcal{L}$ definida em §2 — não cobre
  rankers com features temporais ou re-rankers LLM (estes têm outro modo de
  falha, o *serial-comparison drift*, documentado empiricamente na literatura
  mas não provado aqui).
- O Teorema 2 assume independência entre eventos de fidelidade; a correlação
  real só ajuda o bound inferior, mas invalida usá-lo como *estimativa*.
- Nenhum teorema afirma superioridade universal ("no free lunch"): fora do
  regime com supersession + perguntas em caminho, as garantias não se
  transferem.
- **Prior art (incerteza declarada):** o argumento do Teorema 1 é padrão em
  teoria de recuperação; não verificamos se essa forma exata (impossibilidade
  lexical sob knowledge editing) já foi publicada. Buscar antes de reivindicar
  novidade.
