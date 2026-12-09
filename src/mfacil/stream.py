"""Contagem por event_type consumindo os eventos como FLUXO (Structured Streaming).

O arquivo é fatiado em pedaços numa pasta de "chegada"; a fonte de arquivos do
Spark entrega um pedaço por micro-batch (maxFilesPerTrigger=1) e o estado
(contagens) é acumulado entre batches (outputMode=complete)."""
import shutil
import tempfile
from pathlib import Path

from pyspark.sql.types import StringType, StructField, StructType

from mfacil.io_utils import resolve_input, write_csv
from mfacil.spark_session import get_spark


def _write_chunks(src, dest, target_chunks=20, min_lines=1000):
    with open(src, encoding="utf-8") as f:
        total = sum(1 for line in f if line.strip())
    size = max(min_lines, -(-total // target_chunks))
    idx = count = 0
    out = None
    with open(src, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            if count % size == 0:
                if out:
                    out.close()
                out = open(dest / f"part-{idx:05d}.jsonl", "w", encoding="utf-8")
                idx += 1
            out.write(line if line.endswith("\n") else line + "\n")
            count += 1
    if out:
        out.close()
    return idx


def run(inp: str, out: str) -> None:
    src = resolve_input(inp, "events.jsonl")
    spark = get_spark()
    tmp = Path(tempfile.mkdtemp(prefix="stream_"))
    try:
        incoming = tmp / "incoming"
        incoming.mkdir()
        _write_chunks(src, incoming)

        schema = StructType([StructField("event_type", StringType())])
        events = (
            spark.readStream.schema(schema)
            .option("maxFilesPerTrigger", 1)
            .json(str(incoming))
        )
        counts = events.where("event_type IS NOT NULL").groupBy("event_type").count()

        query = (
            counts.writeStream.outputMode("complete")
            .format("memory")
            .queryName("event_counts")
            .trigger(availableNow=True)  # consome tudo o que há e encerra
            .start()
        )
        query.awaitTermination()
        rows = spark.sql(
            "SELECT event_type, `count` FROM event_counts ORDER BY event_type"
        ).collect()
        write_csv(out, ["event_type", "count"], [(r[0], int(r[1])) for r in rows])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
