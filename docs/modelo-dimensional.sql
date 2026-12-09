-- Modelo dimensional da MercadoFacil (esquema em estrela, com duas tabelas fato)
-- SQL padrão (sintaxe PostgreSQL). Em Athena/Redshift/BigQuery, as restrições
-- (PRIMARY KEY, FOREIGN KEY, CHECK) são informativas ou removidas, e a integridade
-- é garantida pelo job da camada silver.

-- =====================================================================
-- DIMENSÕES
-- =====================================================================

-- Dimensão de data: 1 linha por dia. Deve cobrir o intervalo dos dados
-- (os timestamps do dataset sintético vão de 2024-01-01 até cerca de 2033).
CREATE TABLE dim_data (
    data_sk          INTEGER      PRIMARY KEY,          -- chave inteligente AAAAMMDD, ex.: 20240131
    data             DATE         NOT NULL UNIQUE,
    ano              SMALLINT     NOT NULL,
    trimestre        SMALLINT     NOT NULL CHECK (trimestre BETWEEN 1 AND 4),
    mes              SMALLINT     NOT NULL CHECK (mes BETWEEN 1 AND 12),
    nome_mes         VARCHAR(12)  NOT NULL,
    dia              SMALLINT     NOT NULL CHECK (dia BETWEEN 1 AND 31),
    dia_semana       SMALLINT     NOT NULL CHECK (dia_semana BETWEEN 1 AND 7),
    nome_dia_semana  VARCHAR(15)  NOT NULL,
    fim_de_semana    BOOLEAN      NOT NULL
);

-- Dimensão de usuário: só o identificador, sem dados pessoais.
-- Em produção, user_id deve ser substituído por um hash salgado (pseudonimização, LGPD).
CREATE TABLE dim_usuario (
    usuario_sk  BIGINT  PRIMARY KEY,                    -- chave substituta
    user_id     BIGINT  NOT NULL UNIQUE                 -- chave natural (origem)
);

-- Dimensão de produto, com histórico (SCD tipo 2): cada mudança de marca,
-- categoria ou preço de catálogo gera uma nova linha.
CREATE TABLE dim_produto (
    produto_sk       BIGINT        PRIMARY KEY,         -- chave substituta (uma por versão)
    product_id       BIGINT        NOT NULL,            -- chave natural (origem)
    titulo           VARCHAR(255),
    marca            VARCHAR(100),
    categoria        VARCHAR(50)   NOT NULL,
    preco_catalogo   NUMERIC(12,2),
    vigente_de       DATE          NOT NULL,
    vigente_ate      DATE,                              -- NULL = versão vigente
    versao_atual     BOOLEAN       NOT NULL DEFAULT TRUE,
    UNIQUE (product_id, vigente_de)
);

-- Dimensão de tipo de evento: pequena, mas carrega a etapa do funil.
CREATE TABLE dim_tipo_evento (
    tipo_evento_sk  SMALLINT     PRIMARY KEY,
    event_type      VARCHAR(20)  NOT NULL UNIQUE
                    CHECK (event_type IN ('view', 'add_to_cart', 'purchase')),
    etapa_funil     SMALLINT     NOT NULL               -- 1 = view, 2 = add_to_cart, 3 = purchase
);

-- =====================================================================
-- TABELAS FATO
-- =====================================================================

-- Fato de eventos. GRÃO: um evento de navegação ou compra (uma linha por event_id).
CREATE TABLE fato_evento (
    event_id        VARCHAR(64)    PRIMARY KEY,         -- dimensão degenerada (identifica o evento)
    data_sk         INTEGER        NOT NULL REFERENCES dim_data (data_sk),
    usuario_sk      BIGINT         NOT NULL REFERENCES dim_usuario (usuario_sk),
    produto_sk      BIGINT         NOT NULL REFERENCES dim_produto (produto_sk),
    tipo_evento_sk  SMALLINT       NOT NULL REFERENCES dim_tipo_evento (tipo_evento_sk),
    evento_ts       TIMESTAMP      NOT NULL,            -- instante exato (derivado do epoch ts)
    -- medidas
    qtd_evento      SMALLINT       NOT NULL DEFAULT 1 CHECK (qtd_evento = 1),   -- aditiva
    preco_evento    NUMERIC(12,2)  NOT NULL CHECK (preco_evento > 0),           -- NÃO aditiva entre tipos de evento
    receita         NUMERIC(12,2)  NOT NULL DEFAULT 0 CHECK (receita >= 0)      -- aditiva: = preco_evento se purchase, senão 0
);

-- Fato de avaliações. GRÃO: uma avaliação de produto (uma linha por review_id).
CREATE TABLE fato_avaliacao (
    review_id    VARCHAR(64)  PRIMARY KEY,              -- dimensão degenerada
    produto_sk   BIGINT       NOT NULL REFERENCES dim_produto (produto_sk),
    -- medidas
    rating       SMALLINT     NOT NULL CHECK (rating BETWEEN 1 AND 5),
    qtd_tokens   INTEGER      NOT NULL CHECK (qtd_tokens >= 0),
    sentimento   CHAR(3)      NOT NULL CHECK (sentimento IN ('pos', 'neu', 'neg'))
);

-- Índices de apoio (em armazéns colunares, o equivalente é particionar por data_sk).
CREATE INDEX ix_fato_evento_data    ON fato_evento (data_sk);
CREATE INDEX ix_fato_evento_produto ON fato_evento (produto_sk);
CREATE INDEX ix_fato_evento_usuario ON fato_evento (usuario_sk);
CREATE INDEX ix_fato_aval_produto   ON fato_avaliacao (produto_sk);

-- =====================================================================
-- CONSULTA ANALÍTICA
-- Pergunta de negócio: "Em cada mês, qual a taxa de conversão (compras por
-- visualização) e a receita de cada categoria, e quais categorias convertem melhor?"
-- =====================================================================
SELECT
    d.ano,
    d.mes,
    p.categoria,
    SUM(CASE WHEN t.event_type = 'view'        THEN f.qtd_evento ELSE 0 END) AS visualizacoes,
    SUM(CASE WHEN t.event_type = 'add_to_cart' THEN f.qtd_evento ELSE 0 END) AS adicoes_ao_carrinho,
    SUM(CASE WHEN t.event_type = 'purchase'    THEN f.qtd_evento ELSE 0 END) AS compras,
    ROUND(
        100.0 * SUM(CASE WHEN t.event_type = 'purchase' THEN f.qtd_evento ELSE 0 END)
              / NULLIF(SUM(CASE WHEN t.event_type = 'view' THEN f.qtd_evento ELSE 0 END), 0),
        2
    )                                                                         AS taxa_conversao_pct,
    SUM(f.receita)                                                            AS receita
FROM fato_evento      f
JOIN dim_data         d ON d.data_sk        = f.data_sk
JOIN dim_produto      p ON p.produto_sk     = f.produto_sk
JOIN dim_tipo_evento  t ON t.tipo_evento_sk = f.tipo_evento_sk
GROUP BY d.ano, d.mes, p.categoria
ORDER BY d.ano, d.mes, taxa_conversao_pct DESC;