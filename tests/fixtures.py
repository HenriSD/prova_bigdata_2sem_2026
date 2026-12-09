"""Dataset sintético pequeno + valores esperados calculados em Python puro."""
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

CATS = ["Casa", "Moda", "Beleza", "Esporte", "Livros", "Brinquedos"]  # 6 > top 5
POS = "excelente adorei recomendo otima rapida".split()
NEG = "pessimo quebrou nao ruim defeito".split()
NEUTRAL = "produto chegou embalagem caixa entrega".split()


def make_dataset(d):
    d = Path(d)
    d.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(7)

    products = [
        {"product_id": i, "category": CATS[i % 6], "brand": f"B{i % 3}",
         "price": round(rnd.uniform(5, 500), 2), "title": f"produto {i} {CATS[i % 6].lower()} bom"}
        for i in range(1, 31)
    ]
    (d / "products.json").write_text(json.dumps(products), encoding="utf-8")
    pd.DataFrame(products).to_parquet(d / "products.parquet", index=False)

    events = [
        {"event_id": i, "user_id": rnd.randint(1, 40), "product_id": rnd.randint(1, 30),
         "event_type": rnd.choice(["view", "view", "add_to_cart", "purchase"]),
         "price": round(rnd.uniform(5, 500), 2), "ts": 1_700_000_000 + i}
        for i in range(1, 2501)
    ]
    with open(d / "events.jsonl", "w", encoding="utf-8") as f:
        for e in events:
            f.write(json.dumps(e) + "\n")
    pd.DataFrame(events).to_parquet(d / "events.parquet", index=False)

    with open(d / "titles.txt", "w", encoding="utf-8") as f:
        for p in products:
            f.write(p["title"] + "\n")

    reviews = []
    for i in range(1, 41):
        words = rnd.choices(POS + NEG + NEUTRAL, k=rnd.randint(0, 8))
        reviews.append({"review_id": i, "product_id": rnd.randint(1, 30),
                        "rating": rnd.randint(1, 5), "text": " ".join(words)})
    with open(d / "reviews.jsonl", "w", encoding="utf-8") as f:
        for r in reviews:
            f.write(json.dumps(r) + "\n")

    feats = pd.DataFrame({
        "event_id": [e["event_id"] for e in events],
        "price": [e["price"] for e in events],
        "price_ratio": [rnd.uniform(0.5, 1.5) for _ in events],
        "event_type_idx": [["view", "add_to_cart", "purchase"].index(e["event_type"]) for e in events],
        "user_bucket": [e["user_id"] % 10 for e in events],
        "converteu": [int(e["event_type"] == "purchase") for e in events],
    })
    feats.to_parquet(d / "features.parquet", index=False)
    return events, products, reviews


def expected(events, products):
    cat_of = {p["product_id"]: p["category"] for p in products}
    by_user, by_cat = defaultdict(float), defaultdict(float)
    for e in events:
        if e["event_type"] == "purchase":
            by_user[e["user_id"]] += e["price"]
            by_cat[cat_of[e["product_id"]]] += e["price"]
    return {
        "counts": dict(sorted(Counter(e["event_type"] for e in events).items())),
        "by_user": dict(sorted(by_user.items())),
        "by_cat": dict(sorted(by_cat.items())),
    }
