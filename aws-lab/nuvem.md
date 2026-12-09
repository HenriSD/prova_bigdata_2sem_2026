# Nuvem (AWS Learner Lab): pipeline raw, silver e gold da MercadoFacil

Tudo foi executado no AWS Academy Learner Lab, região `us-east-1`, com a `LabRole`. O número da conta
aparece como `<conta>` neste documento e está coberto nos prints de `evidencias/`.

## 1. Reprodução

Na raiz do repositório, em ordem:

```bash
# 1. Dados em escala (ver `python gerar_dados.py --help` para usar um volume menor antes do completo)
python gerar_dados.py --modo escala --seed 42 --saida aws-lab/data/escala

# 2. Imagem e teste do job, sem AWS (entrada e saída em disco)
docker build -t mercadofacil .
docker run --rm -v "$PWD":/app mercadofacil python -m pytest tests/test_job_silver_gold.py -q
docker run --rm -m 6g -v "$PWD":/app mercadofacil python aws-lab/job/job_silver_gold.py \
  --input aws-lab/data/escala --output saida/lab_escala --layout-alternativo sim

# 3. Credenciais do Learner Lab: AWS Details > Show, colar em ~/.aws/credentials (nunca versionar)
aws sts get-caller-identity                       # confere a sessão voclabs / LabRole

# 4. Infraestrutura
cd aws-lab/infra
cat > terraform.tfvars <<'E'
lab_role_arn = "arn:aws:iam::<conta>:role/LabRole"
E
terraform init
terraform fmt -check && terraform validate
terraform plan
terraform apply -auto-approve
cd ../..

# 5. Dados, job, crawler e consulta (o nome do bucket está em `terraform output bucket`)
B=$(terraform -chdir=aws-lab/infra output -raw bucket)
aws-lab/scripts/enviar_raw.sh "$B"
aws-lab/scripts/rodar_job.sh mercadofacil-silver-gold
aws-lab/scripts/rodar_crawler.sh mercadofacil-gold
aws-lab/scripts/consulta_athena.sh "$B" "SELECT category, receita, compras FROM receita_por_categoria ORDER BY receita DESC"

# Tabelas extras da comparação de organização física (seção 3)
COLS="data date, category string, event_type string, qtd_eventos bigint, receita decimal(18,2), ano int"
aws-lab/scripts/consulta_athena.sh "$B" "CREATE EXTERNAL TABLE IF NOT EXISTS eventos_por_dia_sem_particao ($COLS) STORED AS PARQUET LOCATION 's3://$B/gold_alt/eventos_por_dia_sem_particao/'"
aws-lab/scripts/consulta_athena.sh "$B" "CREATE EXTERNAL TABLE IF NOT EXISTS eventos_por_dia_csv ($COLS) ROW FORMAT DELIMITED FIELDS TERMINATED BY ',' STORED AS TEXTFILE LOCATION 's3://$B/gold_alt/eventos_por_dia_csv/' TBLPROPERTIES ('skip.header.line.count'='1')"

# 6. Ao fim de cada sessão de trabalho
terraform -chdir=aws-lab/infra destroy -auto-approve
```

O `destroy` esvazia o bucket (`aws s3 rm --recursive`) e o remove. Remover o banco `mercadofacil` do
catálogo apaga também as tabelas criadas pelo crawler e pelos `CREATE EXTERNAL TABLE` do passo 5.

### O que a infraestrutura cria

| Recurso | Para quê |
|---|---|
| Bucket S3 (via AWS CLI, ver seção 5) | `raw/`, `silver/`, `quarentena/`, `gold/`, `metricas/`, `scripts/`, `athena-resultados/` |
| `aws_glue_catalog_database` `mercadofacil` | banco do Data Catalog |
| `aws_glue_job` `mercadofacil-silver-gold` | `glueetl`, Glue 4.0, 5 workers G.1X, lê `raw/` e grava silver e gold |
| `aws_glue_crawler` `mercadofacil-gold` | cataloga as tabelas Parquet de `gold/` |

Outputs: `bucket`, `raw_uri`, `glue_job`, `glue_crawler` e `glue_database`.

## 2. Custo e dimensionamento

### Medições feitas no Learner Lab (09/12/2026)

| Item | Valor medido |
|---|---|
| Entrada em `raw/` | 657,3 MiB (`events.jsonl` 623,7 MiB e `products.json` 33,6 MiB; 5.000.000 de eventos e 250.000 produtos) |
| Job Glue (5 workers G.1X) | `SUCCEEDED`, 153 s, **765 DPU-segundos** (5 DPU × 153 s) |
| Silver (Parquet snappy) | 131,3 MiB, cerca de 20% do tamanho do raw |
| Gold | 727,8 KiB em 161 objetos |
| Quarentena | 0 registros (o dataset é limpo; ver `REGRAS_SILVER.md`) |

### Tipo e número de workers

Usei workers **G.1X** (1 DPU, 4 vCPU e 16 GB cada). O job é de agregação e janela, sem processamento
pesado em memória por registro, e o dataset da prova cabe com folga em 5 workers. O que o número de
workers muda é o **tempo**, não o custo: o Glue cobra DPU-hora, então o custo é proporcional ao
trabalho total, e mais workers apenas dividem o mesmo trabalho em menos tempo. Para o cenário de 4 TB
abaixo, o dimensionamento é por janela de tempo desejada: com 200 workers G.1X, o processamento
extrapolado leva cerca de 6,8 h. Para uma janela noturna menor, dobraria os workers, desde que as
partições (e a distribuição das chaves) mantenham o paralelismo útil.

### Cenário: cada base (eventos, produtos, reviews e features) com 1 TB, ou seja, 4 TB

**Premissas**
- Um reprocessamento **completo por mês** (batch mensal). Cada base tem o mesmo custo de
  processamento por MiB que o medido.
- Tempo de processamento extrapolado **linearmente** das medições: 765 DPU-s para 657,3 MiB dão
  1,164 DPU-s por MiB. É um limite superior, porque a medição inclui custos fixos (partida do Spark)
  que diluem em volumes maiores.
- Armazenamento: `raw/` completo (4 TB) e `silver/` em Parquet com a razão medida (20% do raw), sem
  versionamento e sem camada de quarentena relevante (0% de rejeição medido). A gold depende da
  cardinalidade das agregações, não do volume de entrada, e fica abaixo de 1 GB (727,8 KiB medidos
  para 5 milhões de eventos).
- Catálogo: 2 tabelas e dezenas de partições, muito abaixo do nível gratuito.
- Consultas: 1.000 consultas por mês de dashboard sobre a gold (cada uma cobrada pelo mínimo de
  10 MB) e 20 consultas ad hoc por mês, cada uma varrendo 0,1 TB da silver.
- Fora da conta: tráfego de saída da rede, logs do CloudWatch (o job liga o log contínuo; o preço
  não foi consultado) e eventuais reexecuções por falha.

**Preços unitários (us-east-1, consulta em 09/12/2026)**

| Serviço | Preço | Fonte |
|---|---|---|
| Glue, job ETL | US$ 0,44 por DPU-hora (mínimo de 1 minuto em Glue 2.0+) | [AWS Glue Pricing](https://aws.amazon.com/glue/pricing/) |
| Glue, crawler | US$ 0,44 por DPU-hora | [AWS Glue Pricing](https://aws.amazon.com/glue/pricing/) |
| Glue, Data Catalog | 1 milhão de objetos e 1 milhão de requisições grátis; depois US$ 1,00 por 100 mil objetos | [AWS Glue Pricing](https://aws.amazon.com/glue/pricing/) |
| Athena | US$ 5,00 por TB varrido, mínimo de 10 MB por consulta | [Amazon Athena Pricing](https://aws.amazon.com/athena/pricing/) |
| S3 Standard, armazenamento | US$ 0,023 por GB-mês (primeiros 50 TB) | [Upstash, S3 Pricing 2026](https://upstash.com/blog/aws-s3-pricing-explained-2026) (tabelas de outubro de 2026) |
| S3, PUT/COPY/POST/LIST | US$ 0,005 por 1.000 requisições | mesma fonte |
| S3, GET | US$ 0,0004 por 1.000 requisições | mesma fonte e [AWS S3 Pricing](https://aws.amazon.com/s3/pricing/) |

Limitações das fontes: a página de preços do Glue não rotula a região (diz que o preço varia por
região), e a página de S3 da AWS não carregou a tabela de armazenamento na minha consulta, então os
preços de S3 vêm de um artigo de terceiros que cita a tabela de 2026. Vale conferir esses valores na
[calculadora de preços da AWS](https://calculator.aws/) antes de usá-los para decidir.

**Conta (por mês)**

| Etapa | Cálculo | US$ |
|---|---|---:|
| Glue job (processamento) | 4 TB = 4.194.304 MiB × 1,164 DPU-s/MiB = 4.881.000 DPU-s = 1.356 DPU-h × 0,44 | 596,6 |
| S3, armazenamento | (4.096 GB de raw + 819,2 GB de silver) × 0,023 | 113,1 |
| S3, requisições | raw em partes de 16 MiB: 262.144 PUT × 0,005/1.000 = 1,31; escritas da silver/gold, cerca de 100 mil PUT = 0,50; leitura pelo job, cerca de 32 mil GET = 0,01 | 1,8 |
| Glue, crawler | 1 execução por mês, supondo 2 DPU por 10 min: 0,33 DPU-h × 0,44 | 0,15 |
| Glue, Data Catalog | abaixo do nível gratuito | 0,00 |
| Athena | 1.000 × 10 MB = 0,01 TB; 20 × 0,1 TB = 2 TB; total 2,01 TB × 5 | 10,1 |
| **Total** | | **≈ 722** |

**O que domina e o que eu mudaria**
- **Glue job: 83% do total.** Como o custo escala com os DPU-segundos, reduzi-lo exige processar
  menos dados: trocar o reprocessamento completo mensal por **processamento incremental** (só os
  arquivos novos do mês) cortaria o custo na proporção do que não precisa ser relido. Um
  reprocessamento diário completo, em vez do mensal, multiplicaria esse item por cerca de 30.
- **Armazenamento S3: 16%.** O `raw/` é 4 TB de JSON. Comprimi-lo (por exemplo, `.jsonl.gz`) ou
  movê-lo para uma classe de armazenamento mais barata depois de validado reduz o item; a silver em
  Parquet já é cerca de 5 vezes menor que o raw.
- **Athena: 1,4%.** Já é barato porque a gold é minúscula. O risco está nas consultas ad hoc sobre a
  silver: o item só se mantém baixo se elas filtram por partição e escolhem poucas colunas (seção 3).
- Escrever arquivos maiores (hoje a gold tem 161 objetos para 727,8 KiB) reduz o número de
  requisições e deixa o Athena mais eficiente.

## 3. Organização física dos dados

Mesma tabela (`eventos_por_dia`, 52.095 linhas, 2024 a 2033), três organizações, mesma consulta:

```sql
SELECT category, SUM(receita) AS receita FROM <tabela> WHERE ano = 2026 GROUP BY category ORDER BY category
```

| Organização | Bytes varridos | Tempo de execução |
|---|---:|---:|
| A. Parquet **particionado por `ano`** (`gold/eventos_por_dia`) | 18.703 B (18,3 KiB) | 790 ms |
| B. Parquet sem partição (`gold_alt/eventos_por_dia_sem_particao`) | 166.490 B (162,6 KiB) | 812 ms |
| C. **CSV** (`gold_alt/eventos_por_dia_csv`) | 2.158.972 B (2,06 MiB) | 644 ms |

As duas organizações comparadas são **A (Parquet particionado)** e **C (CSV)**; a B mostra qual parte
da diferença vem da partição e qual vem do formato.

**Por que a diferença ocorre**
- **A contra B (8,9 vezes menos bytes):** os dados têm 10 anos distintos. Com a partição por `ano`, o
  Athena lê só a pasta `ano=2026` e ignora as outras nove (poda de partições), o que bate com a
  razão observada. Sem partição, ele precisa abrir todos os arquivos, mesmo que filtre depois.
- **B contra C (13 vezes menos bytes):** Parquet é **colunar** e comprimido. A consulta usa só
  `category`, `receita` e `ano`, então lê apenas essas três colunas. O CSV é por linhas: para
  achar três campos, o Athena precisa ler e interpretar todas as colunas de todas as linhas, e o
  texto não é comprimido.
- **A contra C (115 vezes menos bytes):** os dois efeitos se somam.

**Por que o tempo não acompanha os bytes.** Com 52 mil linhas e centenas de KiB, o tempo é
dominado pelo custo fixo do Athena (planejamento e fila), e cada organização foi medida uma única vez,
então as diferenças de 644 a 812 ms não são conclusivas (o CSV foi o mais rápido, o que não
se sustentaria em volume real). O que se mede com confiança é o **volume varrido**, que é o que
o Athena cobra (US$ 5 por TB, com mínimo de 10 MB por consulta). Em 4 TB, a mesma razão de 115 vezes
separaria uma consulta de cerca de US$ 0,17 (Parquet particionado) de uma de US$ 20 (CSV, varrendo tudo). Nos volumes desta prova, todas as
três cairiam no mínimo de 10 MB cobrado.

## 4. IAM de menor privilégio (descrição, sem criar nada no Lab)

No Lab, a `LabRole` já existe e é usada pelo job e pelo crawler. Em produção, eu separaria
duas roles, com relação de confiança para `glue.amazonaws.com`, e daria só o necessário:

**Role do job Glue** (`<bucket>` e `<conta>` são placeholders):

```json
{
  "Version": "2012-10-17",
  "Statement": [
    { "Sid": "LerRawEScript", "Effect": "Allow", "Action": "s3:GetObject",
      "Resource": ["arn:aws:s3:::<bucket>/raw/*", "arn:aws:s3:::<bucket>/scripts/*"] },
    { "Sid": "EscreverCamadas", "Effect": "Allow",
      "Action": ["s3:PutObject", "s3:DeleteObject"],
      "Resource": ["arn:aws:s3:::<bucket>/silver/*", "arn:aws:s3:::<bucket>/gold/*",
                   "arn:aws:s3:::<bucket>/quarentena/*", "arn:aws:s3:::<bucket>/metricas/*"] },
    { "Sid": "ListarSoOsPrefixos", "Effect": "Allow", "Action": "s3:ListBucket",
      "Resource": "arn:aws:s3:::<bucket>",
      "Condition": { "StringLike": { "s3:prefix": ["raw/*", "silver/*", "gold/*", "quarentena/*", "metricas/*"] } } },
    { "Sid": "Logs", "Effect": "Allow",
      "Action": ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"],
      "Resource": "arn:aws:logs:us-east-1:<conta>:log-group:/aws-glue/*" }
  ]
}
```

**Role do crawler:** leitura em `gold/*` (`s3:GetObject` e `s3:ListBucket` limitados a esse prefixo),
as mesmas permissões de log e, no catálogo, apenas `glue:GetDatabase`, `glue:GetTable`,
`glue:CreateTable`, `glue:UpdateTable`, `glue:GetPartition`, `glue:BatchCreatePartition` e
`glue:BatchGetPartition` sobre o banco `mercadofacil`.

**Quem consulta no Athena** precisa de leitura em `gold/*`, escrita em `athena-resultados/*` e das
ações `athena:StartQueryExecution`, `athena:GetQueryExecution` e `athena:GetQueryResults`.

Princípios aplicados: nenhum `*` em ação de S3 ou de IAM, escrita apenas nas camadas que o job
produz, **sem escrita em `raw/`** (o dado bruto fica imutável e reprocessável), e `iam:PassRole` só
para quem cria o job, limitado a essas roles. O bucket mantém o bloqueio de acesso público.

## 5. O que precisei contornar no Learner Lab

| Restrição | Como contornei |
|---|---|
| Não é possível criar roles ou políticas IAM | usei a `LabRole` existente, passada por ARN na variável `lab_role_arn`; nenhum recurso IAM é criado |
| O enunciado informa que `aws_s3_bucket` é bloqueado por SCP (não testei o recurso nativo) | o bucket é criado por `null_resource` com `local-exec` chamando a AWS CLI (`create-bucket`, bloqueio de acesso público e criptografia AES256). O `provisioner` de `destroy` esvazia o bucket e o remove. **Funcionou na primeira tentativa**, o que dispensou o provider `awscc` e o módulo da comunidade |
| Credenciais temporárias (cerca de 4 h por sessão) | variáveis de ambiente ou `~/.aws/credentials`, nunca versionadas (`.gitignore` do `aws-lab/` ignora `*.tfvars`, estado e lock). Um `ExpiredToken` aconteceu quando variáveis antigas tinham prioridade sobre o arquivo novo, e foi resolvido com `unset` |
| Região única e serviços limitados | tudo em `us-east-1`; Glue, S3 e Athena estavam ativos |
| Custo abstraído | a estimativa da seção 2 é teórica |
| Memória no job local | no Spark local, o padrão de 200 partições de shuffle estourou a heap; o modo local usa 16 partições e 4 GB. No Glue, o cluster tem memória própria e o ajuste não se aplica |

## 6. Evidências (`evidencias/`)

| Arquivo | O que mostra |
|---|---|
| `01_sts.png` | `aws sts get-caller-identity`, sessão `voclabs` |
| `02_apply.png` | `terraform apply` concluído, 5 recursos criados |
| `03_s3_raw.png` | `aws s3 ls --summarize` do `raw/`: 2 objetos, 657,3 MiB |
| `04_glue_job.png` | job Glue em `SUCCEEDED`, 153 s, 5 workers, 765 DPU-segundos |
| `05_athena.png` | consulta da receita por categoria na gold, no console do Athena em `us-east-1` |
| `06_destroy.png` | `terraform destroy` concluído |

## 7. Limitações

- O dataset de escala é limpo, então a quarentena saiu vazia; a eficácia das regras é demonstrada pelos
  testes com dados sintéticos sujos.
- A gold ficou com muitos arquivos pequenos (161 objetos para 727,8 KiB). Em produção, eu consolidaria
  as escritas (`coalesce` ou `repartition` antes de gravar) para reduzir requisições ao S3.
- O custo de 4 TB é uma extrapolação linear de uma única medição em 657 MiB, e deve ser lido como
  ordem de grandeza.