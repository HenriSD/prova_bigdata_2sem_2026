"""Sentimento por léxico (contagem de tokens positivos x negativos)."""
import json

from mfacil.io_utils import resolve_input, write_csv

POS = set("excelente adorei recomendo otima rapida satisfeito perfeito funcionou bem gostei muito bastante super qualidade".split())
NEG = set("pessimo quebrou nao ruim defeito horrivel decepcionado fraco perda".split())


def classify(text: str) -> tuple[int, str]:
    tokens = text.split()
    pos = sum(t in POS for t in tokens)
    neg = sum(t in NEG for t in tokens)
    label = "pos" if pos > neg else "neg" if neg > pos else "neu"
    return len(tokens), label


def _sort_key(rid):
    s = str(rid)
    return (0, int(s), "") if s.lstrip("-").isdigit() else (1, 0, s)


def run(inp: str, out: str) -> None:
    rows = []
    with open(resolve_input(inp, "reviews.jsonl"), encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            n, label = classify(r.get("text") or "")
            rows.append((r["review_id"], n, label))
    rows.sort(key=lambda t: _sort_key(t[0]))
    write_csv(out, ["review_id", "tokens", "sentiment"], rows)
