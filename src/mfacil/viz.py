"""Dataset do dashboard: acrescenta a participação percentual (pct_share)."""
from pathlib import Path

from mfacil.io_utils import money, read_csv, write_csv


def run(inp: str, out: str) -> None:
    p = Path(inp)
    if p.is_dir():
        p = p / "top_categories.csv"
    rows = sorted(read_csv(p), key=lambda r: int(r["rank"]))
    total = sum(float(r["revenue"]) for r in rows)
    result = []
    for r in rows:
        rev = float(r["revenue"])
        pct = rev / total * 100 if total else 0.0
        result.append((r["category"], money(rev), int(r["rank"]), f"{pct:.2f}"))
    write_csv(out, ["category", "revenue", "rank", "pct_share"], result)
