"""Receita por usuário com a API de baixo nível do Spark (RDD)."""
import json

from mfacil.io_utils import money, resolve_input, write_csv
from mfacil.spark_session import get_spark


def run(inp: str, out: str) -> None:
    src = resolve_input(inp, "events.jsonl")
    sc = get_spark().sparkContext
    revenue = (
        sc.textFile(str(src))                                   # RDD[str]
        .filter(lambda line: line.strip() != "")                # transformação
        .map(json.loads)                                        # transformação
        .filter(lambda e: e.get("event_type") == "purchase"
                and e.get("price") is not None)                 # transformação
        .map(lambda e: (int(e["user_id"]), float(e["price"])))  # pares (k, v)
        .reduceByKey(lambda a, b: a + b)                        # agrega por chave
        .sortByKey()                                            # ordem numérica
    )
    rows = revenue.collect()                                    # ação
    write_csv(out, ["user_id", "revenue"], [(u, money(r)) for u, r in rows])
