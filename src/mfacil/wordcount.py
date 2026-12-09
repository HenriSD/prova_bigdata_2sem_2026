"""WordCount no paradigma MapReduce, com as fases explícitas:
split -> map -> combine -> shuffle & sort -> reduce."""
from collections import Counter
from itertools import groupby, islice
from operator import itemgetter

from mfacil.io_utils import resolve_input, write_csv

SPLIT_LINES = 10_000  # "input split": cada split é mapeado de forma independente


def read_splits(path: str, size: int = SPLIT_LINES):
    with open(path, encoding="utf-8") as f:
        while True:
            chunk = list(islice(f, size))
            if not chunk:
                return
            yield chunk


def map_phase(lines: list[str]):
    """MAP: cada linha emite pares (palavra, 1)."""
    for line in lines:
        for word in line.split():
            yield word, 1


def combine_phase(pairs):
    """COMBINE: pré-agregação local no mapper (menos dados no shuffle)."""
    local = Counter()
    for word, n in pairs:
        local[word] += n
    return local.items()


def shuffle_phase(pairs):
    """SHUFFLE & SORT: ordena por chave e agrupa valores da mesma chave."""
    ordered = sorted(pairs, key=itemgetter(0))
    for key, group in groupby(ordered, key=itemgetter(0)):
        yield key, [v for _, v in group]


def reduce_phase(grouped):
    """REDUCE: soma os valores de cada chave."""
    for key, values in grouped:
        yield key, sum(values)


def wordcount(path: str) -> list[tuple[str, int]]:
    mapped = []
    for split in read_splits(path):
        mapped.extend(combine_phase(map_phase(split)))
    reduced = list(reduce_phase(shuffle_phase(mapped)))
    return sorted(reduced, key=lambda kv: (-kv[1], kv[0]))


def run(inp: str, out: str) -> None:
    rows = wordcount(resolve_input(inp, "titles.txt"))
    write_csv(out, ["word", "count"], rows)
