# Fundamentos de Big Data — MercadoFacil

## 1. Características de Big Data no problema da MercadoFacil

Escolhi quatro dos cinco "Vs" e comento o quinto. Escolhi pelo que os dados sustentam com número, e não pela lista decorada. Um ponto de honestidade: **o volume atual, sozinho, não exige Big Data**. Os 624 MiB do arquivo de eventos cabem na memória de um notebook. O argumento está no ritmo de crescimento e na variedade, e o cenário de 1 TB por base pedido na parte de nuvem mostra por quê.

| Característica | Métrica extraída dos dados | Leitura |
|---|---|---|
| **Volume** | 5.000.000 eventos (624 MiB em JSONL, 85 MiB em Parquet), 250.000 produtos (34 MiB), 1.250.000 reviews (144 MiB), 5 MiB de títulos. Cerca de **131 bytes por evento** em JSONL. | Hoje cabe numa máquina. Projetando 1 TB (10¹² bytes) de eventos no mesmo formato, seriam cerca de **7,6 bilhões de eventos**, um volume que não cabe em memória nem em disco de uma máquina comum. |
| **Variedade** | 4 formatos (JSONL, JSON, Parquet, texto) e 3 níveis de estrutura: eventos tabulares, avaliações em texto livre e catálogo semiestruturado. | Cada fonte exige uma técnica distinta: contagem e agregação (eventos), NLP (reviews) e modelo documento (catálogo). |
| **Veracidade** | No Parquet de eventos: **0** `event_id` duplicado, **0** nulos, **0** preços ≤ 0. | O Parquet chegou limpo, mas isso não vale como garantia. O job da camada silver aplica as regras e registra rejeitados em quarentena; a taxa de rejeição do JSONL será reportada em `REGRAS_SILVER.md`. |
| **Valor** | Compras são **10,0%** dos eventos (500.338 de 5.000.000), `add_to_cart` 29,9% e `view` 60,0%. Receita por categoria entre 5 categorias de cerca de 50 mil produtos cada. | O funil view → carrinho → compra e a receita por categoria respondem às perguntas de negócio do planejamento. |
| **Velocidade** | Os eventos têm `ts` em epoch, mas o dataset é sintético: 5 milhões de eventos espalhados por 3.472 dias (cerca de 1.440 por dia). | Não há fluxo real a medir. A velocidade entra como requisito de projeto: o estágio `stream` mostra como tratar eventos que chegam continuamente. |

**Limitações do próprio dataset (importante para não superestimar conclusões):**
- Só há **50 usuários distintos** para 5.000.000 eventos (100 mil eventos por usuário), o que não corresponde a um marketplace real. Servem para testar escala, não para tirar conclusões de comportamento.
- Os timestamps vão de 2024-01-01 a cerca de 2033, ou seja, incluem datas futuras.
- As notas de `rating` têm distribuição quase uniforme (cerca de 208 mil para cada nota, exceto a nota 3, com 416.760), típica de dado gerado.

## 2. Estratégia de escalabilidade

**Escolha: escalabilidade horizontal (*scale-out*) com processamento distribuído e armazenamento desacoplado.** O processamento roda em Spark (no Glue, na nuvem) sobre arquivos colunares particionados no S3. Para crescer, adicionam-se workers (DPUs), sem trocar de máquina.

**Por que não escalar na vertical (máquina maior):**
- Com 1 TB por base, uma máquina única precisaria de memória e disco enormes, e o custo sobe mais que linearmente com o tamanho da máquina.
- Uma máquina é ponto único de falha, e a execução ficaria sequencial.
- A vertical é válida só no volume atual (624 MiB), onde um processo local resolve em segundos.

**Por que desacoplar armazenamento e processamento (S3 + Glue, em vez de HDFS fixo):** o armazenamento cresce e é cobrado separadamente da computação, e o cluster pode ser desligado entre execuções, o que importa no Learner Lab.

**Trade-offs assumidos:**
- **Custo de coordenação:** o *shuffle* (reagrupar dados por chave entre workers) usa rede e disco; agregações como a receita por categoria pagam esse custo.
- **Arquivos pequenos:** muito particionamento gera milhares de arquivos pequenos, que deixam a leitura lenta.
- **Latência:** o Glue leva minutos para iniciar, o que penaliza volumes pequenos.
- **Complexidade operacional e custo mínimo:** há mais componentes (catálogo, crawler, IAM) do que num script local.
- **Perda de localidade de dados:** diferentemente do HDFS, o S3 não leva a computação até o dado; a leitura passa pela rede.

## 3. HDFS: blocos e replicação

**Dados da conta:**
- Arquivo: `events.jsonl` em escala, **≈ 624 MiB** (`du -h`).
- Tamanho de bloco: 128 MB (no HDFS, 128 MiB = 134.217.728 bytes).
- Fator de replicação: 3.

**Cálculo:**

1. Número de blocos: ⌈624 ÷ 128⌉ = ⌈4,875⌉ = **5 blocos**: 4 blocos cheios de 128 MiB (512 MiB) e 1 bloco de 112 MiB (624 − 512). O HDFS não preenche o último bloco: ele ocupa só os 112 MiB que tem.
2. Réplicas de bloco: 5 blocos × 3 = **15 réplicas** distribuídas entre DataNodes.
3. Espaço bruto: 624 MiB × 3 = **1.872 MiB ≈ 1,83 GiB**.

O resultado de 5 blocos vale para qualquer tamanho entre 512 e 640 MiB, então a pequena diferença entre `du` e o tamanho exato em bytes não muda o cálculo.

**O que cada parâmetro garante:**
- **Bloco grande (128 MB):** reduz o número de blocos que o NameNode precisa guardar em memória (metadado por bloco, e não por byte), e a leitura fica majoritariamente sequencial, que é o ponto forte de disco. Cada bloco vira uma tarefa de *map* independente (aqui, 5 tarefas em paralelo), o que dá o paralelismo do MapReduce. Blocos pequenos aumentariam metadados e tarefas curtas demais.
- **Replicação 3:** tolera a falha de até 2 DataNodes que tenham a mesma réplica sem perder dado; o NameNode recria as réplicas que faltam. Réplicas em racks diferentes também sobrevivem à falha de um rack inteiro. Além disso, permite que a tarefa rode **perto de uma réplica** (localidade de dados). O preço é gastar **3× o espaço**.

**Projeção para 1 TB de eventos:** 10¹² ÷ 134.217.728 ≈ 7.451 blocos, 22.353 réplicas e cerca de **3 TB de espaço bruto**.

## 4. Riscos éticos e de privacidade

**Norma de referência:** Lei Geral de Proteção de Dados Pessoais (LGPD, Lei nº 13.709/2018).

**Dados que exigem cuidado:**

| Dado | Por que exige cuidado |
|---|---|
| `user_id` | É um identificador. Mesmo sendo número, é dado pessoal (art. 5º, I) se permitir identificar a pessoa de forma direta ou combinado com outros dados. Neste dataset há só 50 usuários, então qualquer agregação por usuário é praticamente individual, e a reidentificação é trivial. |
| Histórico de eventos (`event_type`, `product_id`, `ts`) | Revela comportamento e hábitos de consumo. Pode permitir inferir dados sensíveis (saúde, orientação, religião, a depender dos produtos), que têm proteção reforçada (art. 5º, II). |
| Texto de `reviews` | É texto livre e pode conter nome, telefone, endereço ou dados de saúde digitados pelo cliente. Não dá para presumir que não há dado pessoal. |
| Saídas de modelos (`ml`, `nlp`) | Prever conversão e sentimento por usuário é *profiling*; decisões automatizadas que afetem o titular têm direito a revisão (art. 20). |

**Princípios da LGPD que orientam as medidas (art. 6º):** finalidade, adequação, **necessidade (minimização)**, segurança e prevenção. A base legal do tratamento (art. 7º) deve ser definida e registrada: por exemplo, execução de contrato para operar as compras, e legítimo interesse (com teste de balanceamento) para análises, ou consentimento para usos adicionais.

**Medidas que eu adotaria:**
1. **Pseudonimização do `user_id`** (art. 13, §4º) com *hash* salgado, com o sal guardado fora do dataset, antes de a informação chegar à camada silver. A chave de reidentificação fica separada e com acesso restrito.
2. **Minimização por camada:** a camada gold guarda tabelas agregadas **sem** `user_id` (por exemplo, receita por categoria). Só a camada que precisar do identificador o mantém.
3. **Agregação segura:** não publicar agregados por usuário (ou por grupo muito pequeno) em dashboards e na API. Com 50 usuários, exigiria um limite mínimo de tamanho de grupo antes de exibir.
4. **Tratamento do texto das reviews:** detectar e mascarar padrões de dados pessoais (CPF, telefone, e-mail) antes de armazenar na silver e antes do NLP.
5. **Segurança (art. 46):** bucket privado, bloqueio de acesso público, criptografia em repouso e em trânsito, IAM de menor privilégio e logs de acesso. A quarentena também guarda dado e merece os mesmos controles.
6. **Retenção e direitos do titular (art. 18):** política de retenção com expiração automática do `raw/` após um prazo definido, e processo para atender pedido de eliminação ou acesso. Um `raw/` imutável dificulta a eliminação, então ele precisa de prazo de vida curto ou de chaves de criptografia por titular.
7. **Governança:** registro das operações de tratamento, relatório de impacto à proteção de dados (art. 38) para o *profiling* de conversão e sentimento, e avaliação de viés do modelo (ver `analise.md`).
8. **Transparência:** informar os usuários, na política de privacidade, o que é coletado e para que, e oferecer revisão humana para decisões automatizadas relevantes.