# Planejamento — Plataforma de dados da MercadoFacil


## 1. Problema de negócio

A MercadoFacil é um marketplace que gera milhões de eventos de navegação e compra
(`view`, `add_to_cart`, `purchase`). Hoje a equipe não tem uma visão confiável e rápida de
**quais categorias geram mais receita**, **como os clientes avaliam os produtos** e
**quais eventos levam à conversão**. Os dados chegam em formatos diferentes (JSONL,
JSON, Parquet, texto) e crescem rápido, então planilhas e consultas pontuais não escalam.

Perguntas que a plataforma deve responder:
1. Quais são as 5 categorias com maior receita e qual a participação de cada uma?
2. Quanto cada usuário comprador gerou de receita?
3. É possível prever se um evento termina em compra? Com que qualidade?
4. Qual o sentimento das avaliações e ele concorda com a nota (`rating`)?

## 2. Objetivos (mensuráveis)

| # | Objetivo | Critério de sucesso |
|---|---|---|
| O1 | Executar os 11 estágios via `./run.sh` | Todos terminam com código 0 sobre `data/amostra` |
| O2 | Reproduzir o ambiente | `docker build` + testes passam no container, sem rede |
| O3 | Garantir regras de formato | Ordenação, 2 casas decimais e cabeçalhos validados por testes automáticos |
| O4 | Processar o dataset em escala na AWS | Glue Job `SUCCEEDED` sobre 5.000.000 eventos |
| O5 | Qualidade de dados | Registros inválidos isolados em `quarentena/` com motivo; taxa de rejeição reportada |
| O6 | Consulta analítica | Receita por categoria consultável no Athena em menos de 5 s (medido: 0,41 s de execução) |
| O7 | Custo | Estimativa de ponta a ponta para 1 TB por base, com premissas e fontes |
| O8 | Documentação | Todos os documentos da seção 2 do enunciado entregues |

## 3. Dados e fontes

| Dado | Formato | Uso |
|---|---|---|
| `events` | JSONL / Parquet | Contagem por tipo, receita por usuário e por categoria |
| `products` | JSON / Parquet | Catálogo (NoSQL), junção com eventos |
| `reviews` | JSONL | Análise de sentimento |
| `titles` | TXT | Contagem de palavras (MapReduce) |
| `features` | Parquet | Modelo de conversão |

Fonte: `gerar_dados.py` (determinístico, semente 42). Amostra: 60 eventos, 10 produtos, 15 reviews, 10 títulos e 60 linhas de features.
Escala: 5 milhões de eventos, 250 mil produtos e 1,25 milhão de reviews (cerca de 0,9 GiB somando todos os arquivos).

## 4. Ferramentas de Big Data (e por quê)

| Ferramenta | Onde | Por quê |
|---|---|---|
| MapReduce (em Python, fases explícitas) | Local | Mostrar o paradigma de Hadoop: map, shuffle e reduce |
| Spark Structured Streaming | Local | Consumo como fluxo, com estado acumulado entre micro-batches |
| Modelo documento (NoSQL) | Local | Catálogo heterogêneo, consultado por atributos |
| Spark RDD | Local | API de baixo nível: controle explícito de transformações e ações |
| Spark SQL / DataFrames | Local e Glue | Junção e agregação otimizadas (Catalyst) sobre Parquet |
| scikit-learn | Local | Árvore de decisão com configuração reproduzível |
| Docker | Local | Mesmo ambiente na prova e na correção |
| S3 (raw/silver/gold) | Nuvem | Armazenamento barato e durável; camadas separam bruto, limpo e negócio |
| AWS Glue (PySpark) | Nuvem | Spark gerenciado, sem cluster para administrar |
| Glue Crawler + Data Catalog | Nuvem | Descobre o esquema da gold e permite consulta SQL |
| Athena | Nuvem | SQL serverless sobre o S3; paga-se pelo volume escaneado |
| Terraform | Nuvem | Infra reproduzível e destruível ao fim de cada sessão |
| API HTTP local | Local | Expõe os resultados somente para leitura |

## 5. Arquitetura

![Arquitetura](img/arquitetura.png)

**Decisões de desenho**
- **Duas zonas.** A parte local (Docker) valida a lógica sobre a amostra, sem rede nem credenciais. A nuvem repete a lógica em escala. Assim a nota-base não depende do Learner Lab.
- **Camadas raw → silver → gold.** *Raw* guarda o dado intacto, para reprocessar. *Silver* aplica tipos e validações, e o rejeitado vai para `quarentena/` com o motivo. *Gold* guarda tabelas de negócio prontas para consulta.
- **Parquet nas camadas processadas.** Formato colunar e comprimido: o Athena lê só as colunas usadas e escaneia menos bytes.
- **Glue em vez de cluster próprio.** O Learner Lab limita serviços e tempo; o Glue elimina a administração do Spark.
- **API só de leitura.** Lê os arquivos na inicialização e nunca escreve, o que dispensa travas entre threads.

**O que mudou em relação ao planejado e por quê**
- **Bucket:** o plano previa testar `awscc`, `null_resource` com a AWS CLI ou um módulo; a `null_resource` funcionou de primeira e foi a escolhida.
- **Job local:** o primeiro teste em escala estourou a memória do Spark local (200 partições de shuffle). Passei a usar 16 partições e 4 GB no modo local; o Glue não foi afetado.
- **Organização física:** além da tabela que o crawler cataloga, criei duas tabelas no Athena (Parquet sem partição e CSV) para a comparação do `nuvem.md`.
- **Qualidade de dados:** o dataset em escala não tem registros inválidos (rejeição de 0%); as regras da silver foram validadas com um dataset sintético sujo.
- **Stream:** a amostra passou a ser fatiada em mais micro-batches (mínimo de 5 linhas por arquivo) para o estágio exibir vários lotes.

## 6. Riscos

| Risco | Probabilidade | Impacto | Mitigação |
|---|---|---|---|
| Sessão do Learner Lab expira (cerca de 4 h) | Alta | Alto | Planejar sessões curtas; `terraform destroy` ao fim de cada uma; nota-base independe da AWS |
| SCP bloqueia recursos (ex.: `aws_s3_bucket`) | Alta | Médio | Recurso alternativo documentado em `nuvem.md` |
| Falha de build do Docker | Média | Alto | Testar o build cedo e rodar os testes dentro do container |
| Divergência de formato nas saídas | Média | Alto | Testes automáticos de ordem, casas decimais e cabeçalho |
| Custo/tempo de execução do Glue em escala | Média | Médio | Rodar primeiro com volume pequeno |
| Vazamento de credenciais | Baixa | Alto | `.gitignore` para `tfvars`, estado e credenciais; revisar antes de cada commit |
| Dados pessoais (`user_id`, avaliações) | Média | Alto | Pseudonimização e minimização (LGPD); detalhar em `fundamentos.md` |

## 7. Cronograma

| Etapa | Entregável | Prazo |
|---|---|---|
| 1 | `planejamento.md`, arquitetura, Dockerfile e `run.sh` | [07/12/2026] |
| 2 | Estágios locais (wordcount a api) com testes | [07/12/2026] |
| 3 | Terraform validado (`fmt`, `validate`, `plan`) e job Glue rodando localmente | [07/12/2026] |
| 4 | Documentos de análise, fundamentos, modelo dimensional e visualização | [08/12/2026] |
| 5 | Sessão no Learner Lab: execução, evidências e `destroy` | [08/12/2026] |
| 6 | Revisão final, relatório de uso de IA, PR de entrega | [08/12/2026] |