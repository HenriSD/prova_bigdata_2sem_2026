import csv
import json
from pathlib import Path


def resolve_input(path: str, filename: str) -> Path:
    """Aceita o arquivo direto ou um diretório que o contenha."""
    p = Path(path)
    return p / filename if p.is_dir() else p


def write_csv(path: str, header: list[str], rows: list) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def read_csv(path: str) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_json(path: str, obj: object) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, sort_keys=True, ensure_ascii=False, indent=2)
        f.write("\n")


def money(x: float) -> str:
    return f"{float(x):.2f}"
