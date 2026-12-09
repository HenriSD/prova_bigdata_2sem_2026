"""Receita por categoria: API estruturada do Spark + SQL."""
from pathlib import Path

from mfacil.io_utils import money, write_csv
from mfacil.spark_session import get_spark

QUERY = """
SELECT p.category AS category, SUM(e.price) AS revenue
FROM events e
JOIN products p ON e.product_id = p.product_id
WHERE e.event_type = 'purchase'
GROUP BY p.category
ORDER BY p.category
"""


def run(inp: str, out: str) -> None:
    d = Path(inp)
    spark = get_spark()
    spark.read.parquet(str(d / "events.parquet")).createOrReplaceTempView("events")
    spark.read.parquet(str(d / "products.parquet")).createOrReplaceTempView("products")
    rows = spark.sql(QUERY).collect()
    write_csv(out, ["category", "revenue"], [(r["category"], money(r["revenue"])) for r in rows])
