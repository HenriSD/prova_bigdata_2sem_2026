# Regras da camada silver

Implementadas em `aws-lab/job/job_silver_gold.py` e testadas em `tests/test_job_silver_gold.py`
(um dataset sintético sujo com um caso para cada motivo abaixo). Nada é descartado em silêncio:
todo registro rejeitado vai para `quarentena/` com a coluna `motivo`, e o job grava a contagem por
motivo em `metricas/rejeitados_por_motivo`.

## Princípio

A entrada (`raw/`) é lida **toda como texto**. Os tipos são decididos pelas regras abaixo, e não
inferidos pelo leitor de JSON, para que um valor mal formado seja rejeitado com motivo e não
vire `null` sem rastro. Cada registro rejeitado recebe **um único motivo**, o primeiro que falhar,
na ordem da tabela.

## Eventos (`events.jsonl`)

| # | Motivo na quarentena | Regra | Por que |
|---|---|---|---|
| 1 | `json_invalido` | a linha não é um JSON válido | linha truncada ou corrompida não pode ser interpretada |
| 2 | `campo_obrigatorio_ausente` | `event_id`, `user_id`, `product_id`, `event_type`, `price` ou `ts` nulo ou vazio | sem esses campos o evento não entra em nenhuma agregação |
| 3 | `tipo_invalido` | `user_id`, `product_id` ou `ts` não é inteiro não negativo; `price` não é número decimal | impede que `cast` produza `null` silencioso |
| 4 | `event_type_fora_do_dominio` | `event_type` não é `view`, `add_to_cart` ou `purchase` | domínio fechado definido no enunciado |
| 5 | `preco_nao_positivo` | `price <= 0` | receita e preço de evento só fazem sentido positivos |
| 6 | `ts_invalido` | `ts <= 0` | epoch inválido gera data de 1970 |
| 7 | `event_id_duplicado` | segundo registro (ou posteriores) com o mesmo `event_id` | uma linha por evento; mantém o de **menor `ts`**, com desempate determinístico pelas demais colunas |
| 8 | `produto_inexistente` | `product_id` não existe na silver de produtos | evita eventos sem categoria, que sumiriam da receita por categoria |

Conversões aplicadas aos válidos: `user_id`, `product_id` e `ts` viram `bigint`; `price` vira `double`;
`ts` (epoch em segundos, UTC) gera `evento_ts` (timestamp) e `data` (date). Textos recebem `trim`.

## Produtos (`products.json`)

| Motivo na quarentena | Regra |
|---|---|
| `campo_obrigatorio_ausente` | `product_id` ou `category` nulo ou vazio |
| `tipo_invalido` | `product_id` não é inteiro não negativo |
| `preco_catalogo_invalido` | `price` presente, mas não numérico ou negativo |
| `product_id_duplicado` | repetição do mesmo `product_id` (mantém um, com critério determinístico) |

## Resultado no dataset de escala

Execução local sobre `aws-lab/data/escala` (seed 42):

| Tabela | Lidos | Silver | Rejeitados | Taxa de rejeição |
|---|---:|---:|---:|---:|
| events | 5.000.000 | 5.000.000 | 0 | 0,00% |
| products | 250.000 | 250.000 | 0 | 0,00% |

O dataset gerado é limpo: não há duplicados, nulos, tipos inválidos nem `event_type` fora do
domínio. Por isso a quarentena sai vazia em escala, e a taxa de rejeição de **0%** é o resultado real
da medição, não uma ausência de regras. A eficácia de cada regra é demonstrada pelos testes
sintéticos, em que cada motivo rejeita exatamente um registro e `silver + quarentena` soma o total lido.

Conferência cruzada: a `gold/receita_por_categoria` do job coincide, categoria a categoria e até o
centavo, com a saída do estágio `sql` sobre o mesmo dataset.

## Decisões e limites

- Regras 2 a 6 olham só o próprio registro; 7 e 8 dependem do conjunto (por isso vêm depois).
- A tolerância é zero: qualquer violação rejeita o registro, e não há correção automática de valores.
- `price` do evento é validado, mas a receita usa o preço do próprio evento,
  e não o preço do catálogo (o resultado coincide com o estágio `sql`, o que confirma a mesma regra).
- Registros com `price` positivo e absurdamente alto não são rejeitados, porque o negócio não
  definiu um teto. Seria o próximo critério a combinar.