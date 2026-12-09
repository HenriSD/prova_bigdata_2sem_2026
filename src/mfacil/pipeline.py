"""Pipeline integrado: executa os estágios em cadeia e resume em JSON."""
import tempfile
from pathlib import Path

from mfacil import dw, ml, nlp, nosql, rdd, sql, stream
from mfacil.io_utils import read_csv, write_json
import json


def run(inp: str, out: str) -> None:
    raw = Path(inp)
    with tempfile.TemporaryDirectory(prefix="pipeline_") as tmp:
        t = Path(tmp)
        stream.run(raw / "events.jsonl", t / "event_counts.csv")
        nosql.run(raw / "products.json", t / "catalog_query.json")
        rdd.run(raw / "events.jsonl", t / "revenue_by_user.csv")
        sql.run(raw, t / "revenue_by_category.csv")
        dw.run(t / "revenue_by_category.csv", t / "top_categories.csv")
        ml.run(raw / "features.parquet", t / "ml_metrics.json")
        nlp.run(raw / "reviews.jsonl", t / "sentiment.csv")

        ranked = sorted(read_csv(t / "top_categories.csv"), key=lambda r: int(r["rank"]))
        sentiment = {"neg": 0, "neu": 0, "pos": 0}
        for r in read_csv(t / "sentiment.csv"):
            sentiment[r["sentiment"]] += 1

        summary = {
            "event_counts": {r["event_type"]: int(r["count"]) for r in read_csv(t / "event_counts.csv")},
            "products_por_categoria": json.loads((t / "catalog_query.json").read_text(encoding="utf-8")),
            "usuarios_com_receita": len(read_csv(t / "revenue_by_user.csv")),
            "categorias_ranqueadas": [r["category"] for r in ranked],
            "top_category": ranked[0]["category"] if ranked else None,
            "ml_accuracy": json.loads((t / "ml_metrics.json").read_text())["accuracy"],
            "sentiment_counts": sentiment,
        }
    write_json(out, summary)
