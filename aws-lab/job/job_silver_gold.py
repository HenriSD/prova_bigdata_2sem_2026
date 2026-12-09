"""Job PySpark da MercadoFacil: raw -> silver -> gold.

Roda igual no AWS Glue 4.0 (glueetl) e localmente (Docker), só mudando os caminhos:

    # local (entrada e saída em disco)
    python aws-lab/job/job_silver_gold.py --input data/amostra --output saida/lab_local

    # Glue (argumentos do job)
    --input s3://<bucket>/raw   --output s3://<bucket>

Entrada (`--input`): pasta/prefixo com `events.jsonl` e `products.json`.
Saída (`--output`), sob a raiz informada:
    silver/events, silver/products           Parquet tipado e validado
    quarentena/events, quarentena/products   registros rejeitados, com a coluna `motivo`
    gold/receita_por_categoria               mesma regra do estágio `sql`
    gold/eventos_por_dia                     Parquet particionado por `ano`
    metricas/rejeitados_por_motivo           contagem de rejeitados por tabela e motivo
    gold_alt/...                             (opcional, `--layout-alternativo sim`) mesma tabela
                                             em outras organizações físicas, para comparar no Athena

As regras de validação estão documentadas em aws-lab/REGRAS_SILVER.md.
"""
import argparse

from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql.types import StringType, StructField, StructType

DOMINIO_EVENT_TYPE = ["view", "add_to_cart", "purchase"]
COLS_EVENTO = ["event_id", "user_id", "product_id", "event_type", "price", "ts"]
COLS_PRODUTO = ["product_id", "category", "brand", "price", "title"]
RE_INTEIRO = r"^[0-9]+$"                                  # ids e ts: inteiros não negativos
RE_NUMERO = r"^-?[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]+)?$"    # preços: decimal simples (sem NaN/Infinity)


def caminho(base: str, *partes: str) -> str:
    return "/".join([base.rstrip("/"), *partes])


def criar_spark(local: bool) -> SparkSession:
    builder = SparkSession.builder.appName("mercadofacil-silver-gold")
    if local:  # fora do Glue (caminhos em disco): Spark local, sem depender de rede
        builder = (
            builder.master("local[*]")
            .config("spark.ui.enabled", "false")
            .config("spark.driver.bindAddress", "127.0.0.1")
            .config("spark.driver.host", "127.0.0.1")
        )
    spark = builder.getOrCreate()
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    spark.sparkContext.setLogLevel("WARN")
    return spark


def aparado(coluna: str):
    return F.trim(F.col(coluna))


# --------------------------------------------------------------------------- eventos
def ler_eventos(spark: SparkSession, entrada: str):
    """Lê tudo como texto, para decidir os tipos nós mesmos e não perder o valor original."""
    schema = StructType(
        [StructField(c, StringType()) for c in COLS_EVENTO] + [StructField("_corrupt_record", StringType())]
    )
    return (
        spark.read.schema(schema)
        .option("mode", "PERMISSIVE")
        .option("columnNameOfCorruptRecord", "_corrupt_record")
        .json(caminho(entrada, "events.jsonl"))
        .cache()
    )


def classificar_eventos(raw):
    """Devolve (silver, quarentena). Cada linha rejeitada recebe UM motivo, o primeiro que falhar."""
    ausente = F.lit(False)
    for c in COLS_EVENTO:
        ausente = ausente | F.col(c).isNull() | (aparado(c) == "")
    tipo_invalido = (
        ~aparado("user_id").rlike(RE_INTEIRO)
        | ~aparado("product_id").rlike(RE_INTEIRO)
        | ~aparado("ts").rlike(RE_INTEIRO)
        | ~aparado("price").rlike(RE_NUMERO)
    )
    motivo = (
        F.when(F.col("_corrupt_record").isNotNull(), "json_invalido")
        .when(ausente, "campo_obrigatorio_ausente")
        .when(tipo_invalido, "tipo_invalido")
        .when(~aparado("event_type").isin(DOMINIO_EVENT_TYPE), "event_type_fora_do_dominio")
        .when(aparado("price").cast("double") <= 0, "preco_nao_positivo")
        .when(aparado("ts").cast("long") <= 0, "ts_invalido")
    )
    marcado = raw.withColumn("motivo", motivo)

    rejeitados_basicos = marcado.filter(F.col("motivo").isNotNull()).select(
        *COLS_EVENTO, F.col("_corrupt_record").alias("registro_bruto"), "motivo"
    )
    tipado = marcado.filter(F.col("motivo").isNull()).select(
        aparado("event_id").alias("event_id"),
        aparado("user_id").cast("long").alias("user_id"),
        aparado("product_id").cast("long").alias("product_id"),
        aparado("event_type").alias("event_type"),
        aparado("price").cast("double").alias("price"),
        aparado("ts").cast("long").alias("ts"),
    )
    return tipado, rejeitados_basicos


def deduplicar_eventos(tipado):
    """Mantém um registro por event_id: o de menor ts (desempate determinístico pelas demais colunas)."""
    janela = Window.partitionBy("event_id").orderBy(
        "ts", "user_id", "product_id", "event_type", "price"
    )
    numerado = tipado.withColumn("_rn", F.row_number().over(janela))
    return numerado.filter("_rn = 1").drop("_rn"), numerado.filter("_rn > 1").drop("_rn")


def como_quarentena(df, motivo: str):
    """Leva um DataFrame tipado ao formato da quarentena (tudo texto + motivo)."""
    return df.select(
        *[F.col(c).cast("string").alias(c) for c in COLS_EVENTO],
        F.lit(None).cast("string").alias("registro_bruto"),
        F.lit(motivo).alias("motivo"),
    )


# --------------------------------------------------------------------------- produtos
def ler_produtos(spark: SparkSession, entrada: str):
    schema = StructType([StructField(c, StringType()) for c in COLS_PRODUTO])
    return (
        spark.read.schema(schema)
        .option("multiLine", True)  # products.json é um array JSON
        .json(caminho(entrada, "products.json"))
        .cache()
    )


def classificar_produtos(raw):
    ausente = (
        F.col("product_id").isNull() | (aparado("product_id") == "")
        | F.col("category").isNull() | (aparado("category") == "")
    )
    preco_invalido = F.col("price").isNotNull() & (
        ~aparado("price").rlike(RE_NUMERO) | (aparado("price").cast("double") < 0)
    )
    motivo = (
        F.when(ausente, "campo_obrigatorio_ausente")
        .when(~aparado("product_id").rlike(RE_INTEIRO), "tipo_invalido")
        .when(preco_invalido, "preco_catalogo_invalido")
    )
    marcado = raw.withColumn("motivo", motivo)
    rejeitados = marcado.filter(F.col("motivo").isNotNull()).select(*COLS_PRODUTO, "motivo")
    tipado = marcado.filter(F.col("motivo").isNull()).select(
        aparado("product_id").cast("long").alias("product_id"),
        aparado("category").alias("category"),
        aparado("brand").alias("brand"),
        aparado("price").cast("double").alias("price"),
        aparado("title").alias("title"),
    )
    janela = Window.partitionBy("product_id").orderBy("category", "brand", "price", "title")
    numerado = tipado.withColumn("_rn", F.row_number().over(janela))
    duplicados = numerado.filter("_rn > 1").select(
        *[F.col(c).cast("string").alias(c) for c in COLS_PRODUTO],
        F.lit("product_id_duplicado").alias("motivo"),
    )
    return numerado.filter("_rn = 1").drop("_rn"), rejeitados.unionByName(duplicados)


# --------------------------------------------------------------------------- principal
def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--layout-alternativo", default="nao", choices=["sim", "nao"])
    args, _ = parser.parse_known_args()  # o Glue acrescenta argumentos próprios (--JOB_NAME etc.)

    spark = criar_spark(local=not args.input.startswith("s3"))
    saida = args.output

    # ---- silver de produtos (o catálogo valida as chaves dos eventos)
    produtos_silver, produtos_quarentena = classificar_produtos(ler_produtos(spark, args.input))
    produtos_silver = produtos_silver.cache()
    produtos_quarentena = produtos_quarentena.cache()

    # ---- silver de eventos
    raw_eventos = ler_eventos(spark, args.input)
    tipado, rejeitados_basicos = classificar_eventos(raw_eventos)
    unicos, duplicados = deduplicar_eventos(tipado)
    ids_catalogo = F.broadcast(produtos_silver.select("product_id").distinct())
    validos = unicos.join(ids_catalogo, "product_id", "left_semi")
    sem_produto = unicos.join(ids_catalogo, "product_id", "left_anti")

    eventos_silver = (
        validos.withColumn("evento_ts", F.timestamp_seconds("ts"))
        .withColumn("data", F.to_date("evento_ts"))
        .cache()
    )
    eventos_quarentena = (
        rejeitados_basicos.unionByName(como_quarentena(duplicados, "event_id_duplicado"))
        .unionByName(como_quarentena(sem_produto, "produto_inexistente"))
        .cache()
    )

    eventos_silver.coalesce(4).write.mode("overwrite").parquet(caminho(saida, "silver", "events"))
    produtos_silver.coalesce(1).write.mode("overwrite").parquet(caminho(saida, "silver", "products"))
    eventos_quarentena.coalesce(1).write.mode("overwrite").parquet(caminho(saida, "quarentena", "events"))
    produtos_quarentena.coalesce(1).write.mode("overwrite").parquet(caminho(saida, "quarentena", "products"))

    # ---- métricas de qualidade
    total_eventos = raw_eventos.count()
    total_produtos = ler_produtos(spark, args.input).count()
    linhas = [("events", "_total_lido", total_eventos), ("events", "_total_silver", eventos_silver.count()),
              ("products", "_total_lido", total_produtos), ("products", "_total_silver", produtos_silver.count())]
    for tabela, df in (("events", eventos_quarentena), ("products", produtos_quarentena)):
        for r in df.groupBy("motivo").count().collect():
            linhas.append((tabela, r["motivo"], r["count"]))
    metricas = spark.createDataFrame(linhas, ["tabela", "motivo", "quantidade"]).orderBy("tabela", "motivo")
    metricas.coalesce(1).write.mode("overwrite").json(caminho(saida, "metricas", "rejeitados_por_motivo"))
    for t, m, q in metricas.collect():
        print(f"[metricas] {t:9s} {m:32s} {q}")

    # ---- gold
    catalogo = produtos_silver.select("product_id", "category")

    receita_por_categoria = (
        eventos_silver.filter(F.col("event_type") == "purchase")
        .join(catalogo, "product_id")
        .groupBy("category")
        .agg(
            F.round(F.sum("price"), 2).cast("decimal(18,2)").alias("receita"),
            F.count("*").alias("compras"),
        )
        .orderBy("category")
    )
    receita_por_categoria.coalesce(1).write.mode("overwrite").parquet(
        caminho(saida, "gold", "receita_por_categoria")
    )

    eventos_por_dia = (
        eventos_silver.join(catalogo, "product_id")
        .groupBy("data", "category", "event_type")
        .agg(
            F.count("*").alias("qtd_eventos"),
            F.round(
                F.sum(F.when(F.col("event_type") == "purchase", F.col("price")).otherwise(F.lit(0.0))), 2
            ).cast("decimal(18,2)").alias("receita"),
        )
        .withColumn("ano", F.year("data"))
        .cache()
    )
    eventos_por_dia.write.mode("overwrite").partitionBy("ano").parquet(
        caminho(saida, "gold", "eventos_por_dia")
    )

    if args.layout_alternativo == "sim":
        # mesma tabela, outras organizações físicas, para comparar bytes lidos e tempo no Athena
        eventos_por_dia.coalesce(1).write.mode("overwrite").parquet(
            caminho(saida, "gold_alt", "eventos_por_dia_sem_particao")
        )
        eventos_por_dia.coalesce(1).write.mode("overwrite").option("header", True).csv(
            caminho(saida, "gold_alt", "eventos_por_dia_csv")
        )

    print("[job] concluído")
    spark.stop()


if __name__ == "__main__":
    main()