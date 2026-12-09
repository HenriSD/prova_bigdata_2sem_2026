# Decisões técnicas


## Ambiente (Dockerfile)
- **Problema:** a correção constrói a imagem a partir do meu `Dockerfile` e executa `./run.sh` sem rede, então o ambiente precisa ser idêntico ao pedido (Python 3.10, JDK 17, versões do `requirements.txt`).
- **Escolha:** `python:3.10-slim-bookworm` + `openjdk-17-jre-headless` + `procps`, depois `pip install -r requirements.txt` (o pyspark 3.5.1 já traz o Spark embutido). `JAVA_HOME` aponta para um link estável, e `COPY requirements.txt` vem antes do `COPY .` para aproveitar o cache de camadas.
- **Alternativas consideradas:** `eclipse-temurin:17` com Python 3.10 instalado por cima; instalar um Spark standalone separado.
- **Por que a escolha:** a imagem oficial do Python já fixa a 3.10, e o bookworm traz o JDK 17 em pacote; o pyspark do `pip` dispensa um Spark separado e mantém a versão presa ao `requirements.txt`. O `procps` é necessário porque o launcher do Spark usa `ps`. Os 20 testes passaram dentro do container construído por mim. Tamanho da imagem: 1,81 GB em disco (588 MB de conteúdo comprimido, medido com `docker images`).
- **Limitações e riscos:** o *build* precisa de internet; a execução não. Se o `apt` mudar o nome do diretório do JDK, o `ln -s` com curinga falha.
- **O que mudaria em outro cenário:** com várias versões de Python no mesmo projeto, usaria imagem multi-estágio ou `pyenv`.

## wordcount
- **Problema:** contar palavras de `titles.txt` seguindo o paradigma de Hadoop/MapReduce, com as etapas visíveis no código. Na amostra, 10 títulos; as palavras mais frequentes são `premium` e `umbrella` (4 ocorrências cada), seguidas de `camiseta`, `livro` e `tenis` (3 cada).
- **Escolha:** Python puro com as fases em funções separadas: *input split* (blocos de 10 mil linhas), `map` (emite `(palavra, 1)`), `combine` (pré-agregação local), `shuffle & sort` (ordena e agrupa por chave) e `reduce` (soma). A ordenação final é por `count` decrescente e `word` crescente.
- **Alternativas consideradas:** `reduceByKey` do Spark; `collections.Counter` direto.
- **Por que a escolha:** o enunciado cobra as fases do paradigma explícitas. `reduceByKey` e `Counter` escondem o shuffle. O *combiner* mostra a economia de dados enviados ao shuffle: títulos repetem muitas palavras (marca, categoria), então a pré-agregação por split reduz bastante os pares.
- **Limitações e riscos:** o shuffle ordena os pares em memória de um único processo, sem paralelismo real; não escalaria para o texto completo de milhões de produtos.
- **O que mudaria em outro cenário:** com `titles.txt` de GBs, usaria Hadoop Streaming ou Spark, com o mesmo desenho map/combine/reduce.

## stream
- **Problema:** contar eventos por `event_type` consumindo `events.jsonl` como fluxo, não como lote.
- **Escolha:** Spark Structured Streaming com fonte de arquivos. O arquivo é fatiado em pedaços numa pasta temporária (no máximo 20, com no mínimo 5 linhas cada: 12 pedaços na amostra de 60 eventos e 20 em escala) e `maxFilesPerTrigger=1` faz cada micro-batch consumir um pedaço. `groupBy("event_type").count()` com `outputMode("complete")` acumula o estado, `trigger(availableNow=True)` encerra ao consumir tudo e o resultado sai de um sink de memória.
- **Alternativas consideradas:** Kafka + Spark Structured Streaming; DStreams (API legada).
- **Por que a escolha:** o container roda sem rede e sem broker, então Kafka não cabe na correção. A fonte de arquivos preserva o que importa no tema: micro-batches e estado acumulado. O esquema lê só `event_type`, o que evita custo de *parsing* de campos que a contagem não usa. Na amostra, 12 micro-batches acumulam o estado até o resultado final: `add_to_cart` 14, `purchase` 6 e `view` 40 (60 eventos).
- **Limitações e riscos:** não exercita offsets, partições nem tolerância a falhas do Kafka; o sink de memória não é durável.
- **O que mudaria em outro cenário:** com eventos chegando em tempo real, leria de um tópico Kafka, com checkpoint em disco e um sink durável.

## NoSQL
- **Problema:** responder "quantos produtos por categoria" sobre o catálogo, com um parser e um printer que preservam `parse(print(parse(x))) == parse(x)`.
- **Escolha:** modelo documento (um documento por produto, com os campos `product_id`, `category`, `brand`, `price`, `title`). A consulta é uma agregação no estilo `$group` (`{"_id": "$category", "n": {"$sum": 1}}`) sobre uma coleção. O parser normaliza `product_id` para `int` e `price` para `float`, e mantém a ordem dos campos; o printer usa `json.dumps` sem reordenar chaves.
- **Alternativas consideradas:** chave-valor; colunar; grafo.
- **Por que a escolha:** o catálogo é consultado por atributos (categoria, marca), o que exclui chave-valor puro. Colunar compensa em escrita massiva e agregações sobre milhares de colunas, o que não é o caso (5 campos). Grafo exigiria relações entre produtos, que os dados não trazem. Documento casa com a forma natural do dado (JSON) e com a consulta pedida. Na amostra, 10 produtos em 3 categorias (`eletronicos` 4, `livros` 3, `moda` 3).
- **Limitações e riscos:** o *document store* é um mini-motor em Python, sem índices, persistência nem concorrência; categorias nulas ou com variações de grafia viram grupos distintos.
- **O que mudaria em outro cenário:** com catálogo de milhões de itens, usaria MongoDB ou DynamoDB, com índice em `category`.

## RDD
- **Problema:** somar o `price` das compras por usuário, usando a API de mais baixo nível do Spark.
- **Escolha:** `textFile → filter → map(json.loads) → filter(purchase) → map((user_id, price)) → reduceByKey → sortByKey → collect`, com `user_id` convertido para `int` para ordenar numericamente.
- **Alternativas consideradas:** DataFrame com `groupBy().sum()`; `groupByKey` seguido de soma.
- **Por que a escolha:** o RDD é a abstração distribuída básica pedida. `reduceByKey` combina valores dentro de cada partição antes do shuffle; `groupByKey` enviaria todos os preços pela rede. Na amostra, 6 usuários têm compra, com 6 eventos `purchase` no total (uma compra por usuário).
- **Limitações e riscos:** sem o otimizador Catalyst nem o formato colunar, o RDD é mais lento e mais verboso; a soma em `float` pode acumular erro de arredondamento.
- **O que mudaria em outro cenário:** em produção usaria DataFrames, e `DECIMAL` para valores monetários.

## SQL
- **Problema:** calcular a receita por categoria juntando `events` e `products` por `product_id`.
- **Escolha:** DataFrames lidos de Parquet, registrados como *temp views*, com `spark.sql` fazendo `JOIN`, filtro `event_type = 'purchase'`, `GROUP BY p.category` e `ORDER BY`. O preço vem de `events.price` (o `products.price` é outra coluna, então uso alias para não confundir).
- **Alternativas consideradas:** a mesma lógica com a API de colunas do DataFrame (`join`, `groupBy`, `agg`); RDD com *join* manual.
- **Por que a escolha:** o enunciado pede a API estruturada e a agregação em SQL. O Catalyst otimiza o plano, e o Parquet permite ler só as colunas usadas (`product_id`, `event_type`, `price`, `category`). Esta é a mesma regra que a camada gold usa em escala.
- **Limitações e riscos:** um `product_id` ausente do catálogo some do `JOIN` interno; `SUM` em `double` pode ter erro de arredondamento.
- **O que mudaria em outro cenário:** se `products` crescesse muito, avaliaria o *broadcast join* ou o particionamento por `product_id`; para dinheiro, usaria `DECIMAL(18,2)`.

## ML
- **Problema:** prever se um evento é uma compra (`converteu`), com a configuração fixa do enunciado.
- **Escolha:** `DecisionTreeClassifier(random_state=42)` com as features `price`, `price_ratio` e `user_bucket`, `train_test_split(test_size=0.3, random_state=42, shuffle=True)` e acurácia arredondada em 4 casas.
- **Alternativas consideradas:** regressão logística; floresta aleatória.
- **Por que a escolha:** é o modelo exigido pelo enunciado, para o resultado ser reproduzível. `event_type_idx` fica de fora porque é derivada do mesmo evento que gera o rótulo (`converteu = 1` quando o evento é `purchase`), o que é vazamento de dados: o modelo "acertaria" lendo a resposta. Acurácia obtida na amostra: 0,9444 (17 acertos em 18 exemplos de teste). Linha de base ("sempre não converteu"): cerca de 0,90, porque 54 dos 60 eventos não são compra. O ganho é de 1 acerto em 18 e, portanto, instável. Em escala (1,5 milhão de exemplos de teste) a acurácia cai para 0,8112, abaixo da linha de base de 0,90, compatível com ausência de sinal (0,9² + 0,1² = 0,82); ver `analise.md`.
- **Limitações e riscos:** com classes desbalanceadas, a acurácia engana (quem prevê sempre "não comprou" já acerta a maioria); uma árvore sem poda tende ao sobreajuste.
- **O que mudaria em outro cenário:** usaria precisão, revocação e AUC, validação cruzada e limite de profundidade.

## NLP
- **Problema:** classificar o sentimento de cada avaliação e contar os tokens, seguindo o léxico do enunciado.
- **Escolha:** `text.split()` para os tokens; conta tokens que estão nos conjuntos de positivos e de negativos (comparação exata); mais positivos dá `pos`, mais negativos dá `neg`, empate (inclusive 0 a 0) dá `neu`. Conjuntos (`set`) tornam cada consulta O(1).
- **Alternativas consideradas:** modelo treinado (TF-IDF + regressão logística); normalizar caixa e pontuação antes de comparar.
- **Por que a escolha:** o contrato é literal e pede o léxico exato. Sem rótulos externos, um modelo treinado só teria o `rating` como proxy. Concordância entre sentimento e `rating`: 100% nos 1.250.000 reviews em escala (notas 1-2 `neg`, 3 `neu`, 4-5 `pos`), o que indica texto gerado a partir da nota.
- **Limitações e riscos:** não trata negação ("não gostei" conta um positivo e um negativo), ironia, nem variações de grafia ou acento; o léxico é pequeno.
- **O que mudaria em outro cenário:** com mais texto e rótulos, treinaria um classificador e normalizaria o texto.

## DW
- **Problema:** obter as 5 categorias de maior receita, com `rank`.
- **Escolha:** leitura do CSV do estágio `sql`, ordenação por receita decrescente e `category` crescente (desempate) e corte nas 5 primeiras. A receita é lida como `Decimal` para comparar sem erro de ponto flutuante.
- **Alternativas consideradas:** `ROW_NUMBER()` / `RANK()` em SQL; `pandas.nlargest`.
- **Por que a escolha:** a entrada é pequena (uma linha por categoria), então ordenar em memória é suficiente e deixa o desempate explícito. `RANK()` daria a mesma posição a empates, e o enunciado pede ranks sequenciais.
- **Limitações e riscos:** na amostra só há 3 categorias (`livros` 885,52; `eletronicos` 679,58; `moda` 251,16), então o corte em 5 devolve todas; não escalaria se a dimensão tivesse milhões de linhas; categoria nula não é tratada.
- **O que mudaria em outro cenário:** com muitas categorias, calcularia o *top N* no próprio engine SQL.

## visualização
- **Problema:** gerar o dataset do dashboard com a participação percentual de cada categoria (`pct_share`).
- **Escolha:** `pct_share = revenue / soma das revenue do arquivo × 100`, 2 casas decimais, ordenado por `rank`; se a soma for zero, devolve 0,00 em vez de dividir por zero.
- **Alternativas consideradas:** calcular o percentual sobre a receita total de todas as categorias, e não só das 5 do arquivo.
- **Por que a escolha:** o contrato define a soma do próprio arquivo de entrada. Por isso a soma dos percentuais dá ~100% e o gráfico de composição fecha. Gráficos: barras horizontais da receita por categoria (comparar magnitudes) e barras em sequência do funil de conversão (visualização, carrinho, compra), com a participação percentual nos rótulos das barras; detalhes em `visualizacao.md`.
- **Limitações e riscos:** o percentual refere-se ao top 5, não ao total da empresa; arredondar cada linha pode desviar a soma de 100%: na amostra, 48,76 + 37,42 + 13,83 = 100,01%.
- **O que mudaria em outro cenário:** mostraria também "Outras categorias" para fechar 100% do faturamento.

## pipeline integrado
- **Problema:** executar os estágios em cadeia e resumir os resultados em `pipeline_summary.json`.
- **Escolha:** `pipeline.py` chama as funções dos estágios, em ordem de dependência (`sql → dw`), gravando os intermediários numa pasta temporária que é removida no final, e lê as saídas para montar o resumo (as 7 chaves exigidas, com `sentiment_counts` sempre com `neg`, `neu` e `pos`).
- **Alternativas consideradas:** chamar `./run.sh` como subprocesso para cada estágio; reimplementar a lógica no pipeline.
- **Por que a escolha:** reaproveitar as funções garante que pipeline e estágios isolados dão o mesmo resultado. Subprocessos pagariam a partida da JVM do Spark várias vezes.
- **Limitações e riscos:** uma falha em qualquer estágio derruba o pipeline inteiro; o pipeline é sequencial, mesmo havendo estágios independentes.
- **O que mudaria em outro cenário:** em produção, usaria um orquestrador (Airflow, Step Functions) com *retries* e paralelismo.

## api
- **Problema:** expor os resultados por HTTP, somente leitura, atendendo clientes concorrentes, sem rede nem AWS.
- **Escolha:** `ThreadingHTTPServer` da biblioteca padrão: serviço HTTP real, em processo próprio, uma thread por requisição, escutando em `0.0.0.0`. Os 4 arquivos são lidos uma vez na inicialização e nunca escritos. Respostas JSON em UTF-8 com chaves ordenadas; `404` e `405` com `{"erro": ...}`; o corpo de requisições com método não permitido é descartado e o `SIGTERM` encerra o servidor.
- **Alternativas consideradas:** FastAPI + Uvicorn; Flask + Gunicorn.
- **Por que a escolha:** não depende de pacote fora do `requirements.txt`, sobe em menos de 1 s (o limite é 30 s) e, como os dados são imutáveis em memória, as threads concorrentes não precisam de travas. Foi testada com 200 requisições concorrentes e como processo real via `run.sh`.
- **Limitações e riscos:** sem TLS, autenticação ou HTTP/2; uma thread por requisição não escala para milhares de conexões simultâneas; os dados só mudam reiniciando o serviço.
- **O que mudaria em outro cenário:** com tráfego alto ou dados que se atualizam, usaria Uvicorn/Gunicorn atrás de um proxy, com cache e recarga dos dados.

## Nuvem (AWS)

> Esta seção registra as decisões tomadas e os números medidos no Learner Lab em 09/12/2026.

### Alternativa ao recurso bloqueado para criar o bucket
- **Problema:** o recurso nativo `aws_s3_bucket` é bloqueado por uma SCP do Learner Lab, mas o bucket precisa existir, ser privado e ser esvaziado e removido no `destroy`.
- **Escolha:** `null_resource` com `local-exec` chamando a AWS CLI (`create-bucket`, bloqueio de acesso público e criptografia AES256), com um `provisioner` de `destroy` que esvazia e remove o bucket.
- **Alternativas consideradas:** provider `awscc` (`awscc_s3_bucket`, via Cloud Control); `null_resource` com `local-exec` chamando a AWS CLI; módulo da comunidade. Testei apenas a `null_resource` com a AWS CLI, que funcionou na primeira tentativa; por isso não testei o `awscc` nem o módulo da comunidade. Também não testei o `aws_s3_bucket` nativo, que o enunciado informa estar bloqueado.
- **Por que a escolha:** no Lab, `create-bucket`, `put-public-access-block` e `put-bucket-encryption` pela CLI funcionaram com a `LabRole`, e a solução exige só o provider `null` além do `aws` 5.31.0. O `destroy` precisa esvaziar o bucket antes de removê-lo: o `provisioner` roda `aws s3 rm --recursive` (inclusive `athena-resultados/`) e depois `delete-bucket`. O `terraform destroy` removeu os 5 recursos e o bucket deixou de existir (conferido com `aws s3 ls`).
- **Limitações e riscos:** recursos fora do provider `aws` 5.31.0 têm outro ciclo de vida, e o `destroy` pode falhar com objetos remanescentes.
- **O que mudaria em outro cenário:** fora do Learner Lab, usaria `aws_s3_bucket` com `force_destroy = true` e *versioning*.

### Definição e propósito de cada camada
- **Problema:** separar dado bruto, dado confiável e dado de negócio, para poder reprocessar e consultar com custo baixo.
- **Escolha:** `raw/` guarda os arquivos exatamente como chegaram (reprocessável, trilha de auditoria); `silver/` guarda Parquet tipado e validado, uma linha por `event_id` válido; `quarentena/` guarda os rejeitados com o motivo; `gold/` guarda tabelas agregadas prontas para consulta.
- **Alternativas consideradas:** uma única camada processada; sem `raw`, gravando só o resultado limpo.
- **Por que a escolha:** guardar o `raw` permite refazer a silver quando a regra mudar sem pedir de novo ao sistema de origem. Separar a gold evita que o Athena escaneie o evento a evento para responder uma pergunta agregada. Volume por camada (`aws s3 ls --summarize`): `raw/` 657,3 MiB (2 objetos), `silver/` 131,3 MiB (5 objetos), `gold/` 727,8 KiB (161 objetos) e `quarentena/` sem registros.
- **Limitações e riscos:** três cópias do dado custam armazenamento; o `raw` pode conter dados pessoais (`user_id`) e exige controle de acesso.
- **O que mudaria em outro cenário:** com dados sensíveis, aplicaria ciclo de vida (expirar o `raw` após N dias) e criptografia com chave própria.

### Regras de validação da silver e tratamento dos rejeitados
- **Problema:** garantir tipos corretos e eliminar registros inválidos sem perder rastro deles.
- **Escolha:** conversão de tipos (`ts` epoch para timestamp, `price` para decimal); descarte de `event_id` duplicado (mantém um); rejeição de nulos em campos obrigatórios, de `event_type` fora de `view/add_to_cart/purchase` e de `price` não positivo ou nulo. Cada rejeitado vai para `quarentena/` com uma coluna `motivo`. As regras ficam documentadas em `aws-lab/REGRAS_SILVER.md`. Taxa de rejeição medida em escala: 0% (0 de 5.000.000 de eventos e 0 de 250.000 produtos), porque o dataset gerado é limpo; cada regra foi validada em `tests/test_job_silver_gold.py` com um dataset sintético sujo (um registro por motivo, e `silver + quarentena` soma o total lido).
- **Alternativas consideradas:** descartar os inválidos sem registro; corrigi-los (imputar preço).
- **Por que a escolha:** descartar sem registro esconde problemas de qualidade na origem. Imputar preço inventaria receita. A quarentena permite auditar e reprocessar.
- **Limitações e riscos:** a regra "preço inválido" depende da definição de negócio (preço zero em brinde?); a deduplicação por `event_id` mantém um registro arbitrário se os duplicados diferirem.
- **O que mudaria em outro cenário:** definiria com o negócio quais preços são válidos e qual duplicado vence (o mais recente por `ts`).

### Escolha das tabelas gold
- **Problema:** entregar tabelas de negócio úteis, sendo uma delas a receita por categoria.
- **Escolha:** `receita_por_categoria` (mesma regra do estágio `sql`, em escala) e `eventos_por_dia` (eventos e receita por dia, categoria e tipo de evento), gravada em Parquet particionado por `ano`.
- **Alternativas consideradas:** `receita_por_usuario`, que teria alta cardinalidade e traria `user_id`, dado pessoal (LGPD), para a camada de consumo; e `funil_por_event_type`, que já cabe em `eventos_por_dia`, porque ela traz o `event_type`.
- **Por que a escolha:** responde "como a receita e o volume de eventos evoluem no tempo, por categoria?", e o `event_type` permite montar o funil (`view`, `add_to_cart`, `purchase`). A partição por `ano` também serve de demonstração de poda de partições no Athena.
- **Limitações e riscos:** tabelas agregadas congelam uma visão; perguntas novas exigem recalcular a partir da silver.
- **O que mudaria em outro cenário:** se as consultas variassem muito, manteria a silver particionada como fonte de consulta direta.

### Tipo e número de workers do job
- **Problema:** processar 5 milhões de eventos no Glue com custo e tempo razoáveis.
- **Escolha:** G.1X com 5 workers (5 DPU). O job completo (5.000.000 de eventos e 250.000 produtos) terminou em `SUCCEEDED` em 153 s e 765 DPU-segundos.
- **Alternativas consideradas:** mais workers; G.2X.
- **Por que a escolha:** medi só a execução completa no Glue; a validação com volume pequeno foi local, no container, sem Glue. O Glue cobra DPU-segundos, então mais workers custam aproximadamente o mesmo e só encurtariam uma execução de cerca de 2,5 minutos, em que o custo fixo de partida do Spark já pesa. Mais workers só compensariam em volumes maiores (cálculo para 1 TB por base em `nuvem.md`).
- **Limitações e riscos:** o tempo de partida do Glue (minutos) pesa mais que o processamento em volumes pequenos; poucos workers atrasam a execução em volumes maiores.
- **O que mudaria em outro cenário:** com 1 TB por base, extrapolaria o tempo medido e dimensionaria os workers (cálculo em `nuvem.md`).

### Organização física dos dados comparada no Athena
- **Problema:** mostrar como a organização dos mesmos dados muda o volume escaneado e o tempo de consulta.
- **Escolha:** Parquet particionado por `ano` contra CSV, com o Parquet sem partição como terceira medição, todos sobre a mesma tabela `eventos_por_dia` e a mesma consulta (receita por categoria em 2026).
- **Alternativas consideradas:** o Parquet sem partição, como termo de comparação intermediário. Outras chaves de partição (por categoria, com só 5 valores, ou por dia, com milhares de partições pequenas) não foram medidas.
- **Por que a escolha:** bytes varridos: 18.703 B (Parquet particionado), 166.490 B (Parquet sem partição) e 2.158.972 B (CSV); tempo de execução: 790, 812 e 644 ms (uma medição cada, sem diferença conclusiva neste volume). O Parquet lê só as colunas usadas, e a partição por `ano` evita ler as outras nove pastas; o CSV precisa ler todas as colunas de todas as linhas. Detalhes em `nuvem.md`.
- **Limitações e riscos:** partições demais geram muitos arquivos pequenos, que são lentos; particionar por coluna de alta cardinalidade piora tudo.
- **O que mudaria em outro cenário:** escolheria a chave de partição pela coluna mais filtrada nas consultas reais.