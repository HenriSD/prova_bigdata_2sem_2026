import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mfacil import dw, nlp, nosql, viz, wordcount  # noqa: E402
from mfacil.io_utils import read_csv, write_csv  # noqa: E402


class NosqlRoundTrip(unittest.TestCase):
    RAW = json.dumps([
        {"title": "A", "price": "10", "brand": "X", "category": "Casa", "product_id": "7"},
        {"product_id": 2, "category": "Moda", "brand": "Y", "price": 3.5, "title": "B"},
    ])

    def test_normalizacao(self):
        p = nosql.parse_catalog(self.RAW)
        self.assertEqual(p[0]["product_id"], 7)
        self.assertIsInstance(p[0]["price"], float)
        self.assertEqual(list(p[0]), list(nosql.FIELDS))

    def test_round_trip(self):
        once = nosql.parse_catalog(self.RAW)
        twice = nosql.parse_catalog(nosql.print_catalog(once))
        self.assertEqual(once, twice)
        self.assertEqual(nosql.print_catalog(once), nosql.print_catalog(twice))

    def test_agregacao(self):
        p = nosql.parse_catalog(self.RAW)
        self.assertEqual(nosql.products_por_categoria(p), {"Casa": 1, "Moda": 1})


class Wordcount(unittest.TestCase):
    def test_contagem_e_ordem(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "titles.txt"
            f.write_text("b a\na  Z\nb a a\n", encoding="utf-8")
            self.assertEqual(wordcount.wordcount(f), [("a", 4), ("b", 2), ("Z", 1)])


class Nlp(unittest.TestCase):
    def test_regras(self):
        self.assertEqual(nlp.classify("adorei muito"), (2, "pos"))
        self.assertEqual(nlp.classify("quebrou nao"), (2, "neg"))
        self.assertEqual(nlp.classify("adorei quebrou"), (2, "neu"))
        self.assertEqual(nlp.classify(""), (0, "neu"))


class DwViz(unittest.TestCase):
    def test_top5_empate_e_pct(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            write_csv(t / "r.csv", ["category", "revenue"],
                      [("B", "10.00"), ("A", "10.00"), ("C", "30.00"),
                       ("D", "1.00"), ("E", "2.00"), ("F", "0.50")])
            dw.run(t / "r.csv", t / "top.csv")
            top = read_csv(t / "top.csv")
            self.assertEqual([r["category"] for r in top], ["C", "A", "B", "E", "D"])
            self.assertEqual([r["rank"] for r in top], ["1", "2", "3", "4", "5"])
            viz.run(t / "top.csv", t / "dash.csv")
            dash = read_csv(t / "dash.csv")
            self.assertEqual(dash[0]["pct_share"], "56.60")  # 30 / (30+10+10+2+1) * 100
            self.assertEqual(list(dash[0]), ["category", "revenue", "rank", "pct_share"])


if __name__ == "__main__":
    unittest.main()
