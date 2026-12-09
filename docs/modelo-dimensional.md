# Modelo dimensional — MercadoFacil

## 1. Processo de negócio e perguntas

O processo modelado é a **jornada de navegação e compra** do marketplace: o usuário visualiza um produto, adiciona ao carrinho e compra. As perguntas que o modelo precisa responder, vindas do planejamento:

1. Quais categorias geram mais receita, e em que período?
2. Qual a taxa de conversão (compras por visualização) por categoria e por mês?
3. Como os clientes avaliam cada produto, e a avaliação acompanha o sentimento do texto?

## 2. Grão

- **`fato_evento`: uma linha por evento** (`event_id`). É o grão mais fino disponível nos dados. Escolhi o grão atômico porque permite responder qualquer pergunta por agregação (receita, funil, conversão) e não obriga a decidir agora quais agregações serão úteis. Um grão mais alto, como "uma linha por compra", perderia as visualizações e os carrinhos, que são necessários para a taxa de conversão.
- **`fato_avaliacao`: uma linha por avaliação** (`review_id`).

## 3. Esquema (estrela, com duas tabelas fato)

```
 dim_data ────────┐
 dim_usuario ─────┼──── fato_evento ──── dim_produto ──── fato_avaliacao
 dim_tipo_evento ─┘                      (compartilhada pelos dois fatos)
```

| Tabela | Tipo | Grão / conteúdo | Chave primária | Origem nos dados |
|---|---|---|---|---|
| `fato_evento` | fato | um evento | `event_id` (dimensão degenerada) | `events` |
| `fato_avaliacao` | fato | uma avaliação | `review_id` (dimensão degenerada) | `reviews` + sentimento calculado |
| `dim_data` | dimensão | um dia | `data_sk` (AAAAMMDD) | derivada de `events.ts` |
| `dim_usuario` | dimensão | um usuário | `usuario_sk` | `events.user_id` |
| `dim_produto` | dimensão | uma versão de produto | `produto_sk` | `products` |
| `dim_tipo_evento` | dimensão | um tipo de evento | `tipo_evento_sk` | `events.event_type` |

### Medidas

| Medida | Tabela | Tipo de aditividade | Observação |
|---|---|---|---|
| `qtd_evento` | `fato_evento` | aditiva | Sempre 1; somar dá a contagem de eventos |
| `preco_evento` | `fato_evento` | **não aditiva entre tipos de evento** | Somar preços de visualização e de compra não faz sentido; vale como atributo do evento |
| `receita` | `fato_evento` | aditiva | `preco_evento` quando o evento é `purchase`, 0 nos demais. Resolve o risco de somar preço de `view` por engano |
| `rating` | `fato_avaliacao` | média, não soma | Usar `AVG`; somar notas não tem sentido |
| `qtd_tokens` | `fato_avaliacao` | aditiva | Tamanho do texto |
| `sentimento` | `fato_avaliacao` | atributo | `pos`, `neu` ou `neg` |

A coluna `receita` no fato é a mesma regra do estágio `sql` (soma do preço dos eventos `purchase`), então a soma por categoria deve bater com a saída `revenue_by_category.csv`. Isso serve de teste de consistência do modelo.

### Chaves

- **Chaves substitutas** (`usuario_sk`, `produto_sk`, `tipo_evento_sk`) em vez de usar `user_id` e `product_id` direto. Motivo: o catálogo muda com o tempo (marca, categoria, preço) e a dimensão de produto guarda o histórico. Com a chave natural isso seria impossível, porque o mesmo `product_id` precisa de mais de uma linha.
- **`data_sk` no formato AAAAMMDD:** legível, ordena corretamente e permite particionar a tabela fato por data.
- **`event_id` e `review_id` como dimensões degeneradas:** são identificadores sem atributos próprios, guardados no fato.
- **Chave de produto única entre os dois fatos:** `dim_produto` é compartilhada por `fato_evento` e `fato_avaliacao`, o que permite cruzar receita com avaliação do mesmo produto.

## 4. Decisões de modelagem e alternativas

| Decisão | Alternativa | Por que a escolha |
|---|---|---|
| **Estrela** (categoria e marca dentro de `dim_produto`) | *Snowflake* (tabelas `dim_categoria` e `dim_marca` separadas) | Há apenas 5 categorias; normalizar adicionaria joins sem poupar espaço relevante. Na estrela, a consulta de receita por categoria tem 1 join a menos. O custo é repetir o texto da categoria em cada produto (250 mil linhas). |
| **Duas tabelas fato** (eventos e avaliações) | Uma tabela única com tudo | Os grãos são diferentes (um evento contra uma avaliação) e as avaliações não têm usuário nem data. Misturar geraria colunas nulas e somas duplicadas. |
| **`dim_produto` com SCD tipo 2** | Tipo 1 (sobrescrever) | O preço e a categoria podem mudar, e uma venda deve ficar ligada às características do produto *na data da venda*. O custo é uma dimensão maior e um ETL mais complexo. |
| **`dim_tipo_evento` como dimensão** | Coluna de texto no fato | A dimensão carrega a etapa do funil (1, 2, 3), útil para ordenar e para calcular conversão por etapa. Tem só 3 linhas. |
| **`receita` como coluna pré-calculada** | Calcular na consulta com `CASE` | Evita erro de somar preço de `view`. Troca um pouco de armazenamento por consultas mais seguras. |
| **`dim_usuario` sem atributos pessoais** | Guardar dados cadastrais | O dataset só tem o identificador. Em produção, `user_id` seria um hash salgado (ver `fundamentos.md`), mantendo a dimensão fora do escopo de dado pessoal direto. |

## 5. Consulta analítica

**Pergunta de negócio:** *em cada mês, qual a taxa de conversão (compras por visualização) e a receita de cada categoria, e quais categorias convertem melhor?*

```sql
SELECT
    d.ano, d.mes, p.categoria,
    SUM(CASE WHEN t.event_type = 'view'        THEN f.qtd_evento ELSE 0 END) AS visualizacoes,
    SUM(CASE WHEN t.event_type = 'add_to_cart' THEN f.qtd_evento ELSE 0 END) AS adicoes_ao_carrinho,
    SUM(CASE WHEN t.event_type = 'purchase'    THEN f.qtd_evento ELSE 0 END) AS compras,
    ROUND(100.0 * SUM(CASE WHEN t.event_type = 'purchase' THEN f.qtd_evento ELSE 0 END)
          / NULLIF(SUM(CASE WHEN t.event_type = 'view' THEN f.qtd_evento ELSE 0 END), 0), 2)
                                                                              AS taxa_conversao_pct,
    SUM(f.receita)                                                            AS receita
FROM fato_evento f
JOIN dim_data        d ON d.data_sk        = f.data_sk
JOIN dim_produto     p ON p.produto_sk     = f.produto_sk
JOIN dim_tipo_evento t ON t.tipo_evento_sk = f.tipo_evento_sk
GROUP BY d.ano, d.mes, p.categoria
ORDER BY d.ano, d.mes, taxa_conversao_pct DESC;
```

**Como ler:** cada linha é um mês numa categoria. `taxa_conversao_pct` divide compras por visualizações, e `NULLIF` evita divisão por zero. A ordenação coloca primeiro as categorias que mais convertem no mês. Esta consulta usa as quatro dimensões do fato de eventos, o que mostra o ganho do modelo: sem a dimensão de data e de produto, a mesma pergunta exigiria extrair o mês do timestamp e juntar tabelas a cada consulta.

**Consistência com os dados:** se tirarmos `d.ano, d.mes` e agruparmos só por `p.categoria`, a soma de `receita` deve reproduzir a saída do estágio `sql`. Nos dados em escala, os eventos de compra são 10,0% do total (500.338 de 5.000.000), o que dá a ordem de grandeza da taxa de conversão compra/total; a taxa por visualização é cerca de 16,7% (500.338 ÷ 3.002.011).

## 6. Limitações

- A tabela de avaliações não tem usuário nem data, então não dá para analisar a avaliação ao longo do tempo nem por cliente.
- O dataset é sintético e tem só 50 usuários; um modelo real precisaria de uma dimensão de usuário com atributos de análise (região, tempo de cadastro), tratados sob a LGPD.
- Não há dimensão de preço de catálogo no tempo além do SCD tipo 2; promoções e descontos precisariam de uma tabela própria.
- A dimensão de data deve cobrir todo o intervalo dos dados (2024 até cerca de 2033, no dataset sintético).
- Em um armazém colunar (Athena, Redshift, BigQuery), as chaves e os índices do DDL são informativos; a organização física, por partição de data e formato Parquet, tem efeito maior (ver comparação no Athena em `nuvem.md`).