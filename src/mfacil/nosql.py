"""Catálogo como COLEÇÃO DE DOCUMENTOS (modelo documento) + pipeline de agregação.

Parser/printer com a propriedade parse(print(parse(x))) == parse(x)."""
import json

from mfacil.io_utils import resolve_input, write_json

FIELDS = ("product_id", "category", "brand", "price", "title")


# ---------- parser / printer (round-trip) ----------
def _normalize(doc):
    return {
        "product_id": int(doc["product_id"]),
        "category": doc.get("category"),
        "brand": doc.get("brand"),
        "price": float(doc["price"]),
        "title": doc.get("title"),
    }  # a ordem das chaves segue FIELDS


def parse_catalog(text: str) -> list[dict]:
    return [_normalize(d) for d in json.loads(text)]


def print_catalog(products: list[dict]) -> str:
    return json.dumps(products, ensure_ascii=False, indent=2)


# ---------- mini document store ----------
class DocumentCollection:
    """Coleção de documentos com agregação estilo MongoDB ($group)."""

    def __init__(self, docs):
        self._docs = [dict(d) for d in docs]

    def aggregate(self, pipeline):
        docs = self._docs
        for stage in pipeline:
            if "$group" in stage:
                docs = self._group(docs, stage["$group"])
            elif "$sort" in stage:
                for field, direction in reversed(list(stage["$sort"].items())):
                    docs = sorted(docs, key=lambda d: d[field], reverse=direction < 0)
            else:
                raise ValueError(f"estágio não suportado: {stage}")
        return docs

    @staticmethod
    def _group(docs, spec):
        key_path = spec["_id"]  # ex.: "$category"
        acc = {}
        for d in docs:
            key = d[key_path[1:]]
            bucket = acc.setdefault(key, {"_id": key})
            for name, op in spec.items():
                if name == "_id":
                    continue
                (kind, arg), = op.items()
                inc = 1 if arg == 1 else d[arg[1:]]
                if kind != "$sum":
                    raise ValueError(f"acumulador não suportado: {kind}")
                bucket[name] = bucket.get(name, 0) + inc
        return list(acc.values())


def products_por_categoria(products: list[dict]) -> dict[str, int]:
    col = DocumentCollection(products)
    result = col.aggregate([{"$group": {"_id": "$category", "n": {"$sum": 1}}}])
    return {r["_id"]: r["n"] for r in result}


def run(inp: str, out: str) -> None:
    with open(resolve_input(inp, "products.json"), encoding="utf-8") as f:
        products = parse_catalog(f.read())
    write_json(out, products_por_categoria(products))
