"""Top 5 categorias por receita (ranking)."""
from decimal import Decimal

from mfacil.io_utils import read_csv, write_csv

TOP_N = 5


def run(inp: str, out: str) -> None:
    from pathlib import Path
    p = Path(inp)
    if p.is_dir():
        p = p / "revenue_by_category.csv"
    items = [(r["category"], Decimal(r["revenue"])) for r in read_csv(p)]
    items.sort(key=lambda t: (-t[1], t[0]))  # receita desc, categoria asc
    rows = [(c, f"{rev:.2f}", i) for i, (c, rev) in enumerate(items[:TOP_N], start=1)]
    write_csv(out, ["category", "revenue", "rank"], rows)
