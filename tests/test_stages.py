"""Testes de integração: executam ./run.sh de verdade sobre o dataset sintético."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
from fixtures import expected, make_dataset  # noqa: E402
from mfacil.io_utils import read_csv  # noqa: E402


class Stages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.raw = cls.tmp / "raw"
        cls.events, cls.products, cls.reviews = make_dataset(cls.raw)
        cls.exp = expected(cls.events, cls.products)

    def run_stage(self, stage, inp, out):
        r = subprocess.run([str(ROOT / "run.sh"), stage, "--input", str(inp), "--output", str(out)],
                           capture_output=True, text=True, cwd="/")
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        return out

    def test_stream(self):
        out = self.run_stage("stream", self.raw / "events.jsonl", self.tmp / "event_counts.csv")
        got = {r["event_type"]: int(r["count"]) for r in read_csv(out)}
        self.assertEqual(got, self.exp["counts"])
        self.assertEqual(list(got), sorted(got))

    def test_rdd(self):
        out = self.run_stage("rdd", self.raw / "events.jsonl", self.tmp / "rbu.csv")
        rows = read_csv(out)
        self.assertEqual([int(r["user_id"]) for r in rows], list(self.exp["by_user"]))
        for r in rows:
            self.assertAlmostEqual(float(r["revenue"]), self.exp["by_user"][int(r["user_id"])], delta=0.011)
            self.assertRegex(r["revenue"], r"^\d+\.\d{2}$")

    def test_sql_dw_viz_chain(self):
        sql_out = self.run_stage("sql", self.raw, self.tmp / "revenue_by_category.csv")
        rows = read_csv(sql_out)
        self.assertEqual([r["category"] for r in rows], sorted(self.exp["by_cat"]))
        for r in rows:
            self.assertAlmostEqual(float(r["revenue"]), self.exp["by_cat"][r["category"]], delta=0.011)
        dw_out = self.run_stage("dw", sql_out, self.tmp / "top_categories.csv")
        self.assertEqual(len(read_csv(dw_out)), 5)
        viz_out = self.run_stage("viz", dw_out, self.tmp / "dashboard_dataset.csv")
        pct = sum(float(r["pct_share"]) for r in read_csv(viz_out))
        self.assertAlmostEqual(pct, 100.0, delta=0.05)

    def test_ml(self):
        out = self.run_stage("ml", self.raw / "features.parquet", self.tmp / "ml_metrics.json")
        acc = json.loads(out.read_text())["accuracy"]
        self.assertTrue(0 <= acc <= 1)
        self.assertEqual(acc, round(acc, 4))

    def test_nlp(self):
        out = self.run_stage("nlp", self.raw / "reviews.jsonl", self.tmp / "sentiment.csv")
        rows = read_csv(out)
        self.assertEqual(len(rows), len(self.reviews))
        self.assertEqual(list(rows[0]), ["review_id", "tokens", "sentiment"])

    def test_wordcount_cli(self):
        out = self.run_stage("wordcount", self.raw / "titles.txt", self.tmp / "wordcount.csv")
        self.assertEqual(list(read_csv(out)[0]), ["word", "count"])

    def test_nosql_cli(self):
        out = self.run_stage("nosql", self.raw / "products.json", self.tmp / "catalog_query.json")
        got = json.loads(out.read_text())
        self.assertEqual(sum(got.values()), len(self.products))

    def test_pipeline_e_erros(self):
        out = self.run_stage("pipeline", self.raw, self.tmp / "pipeline_summary.json")
        s = json.loads(out.read_text())
        self.assertEqual(sorted(s), sorted([
            "event_counts", "products_por_categoria", "usuarios_com_receita",
            "categorias_ranqueadas", "top_category", "ml_accuracy", "sentiment_counts"]))
        self.assertEqual(sorted(s["sentiment_counts"]), ["neg", "neu", "pos"])
        self.assertEqual(s["top_category"], s["categorias_ranqueadas"][0])
        # códigos de saída
        bad = subprocess.run([str(ROOT / "run.sh"), "inexistente", "--input", "x", "--output", "y"],
                             capture_output=True)
        self.assertNotEqual(bad.returncode, 0)
        bad = subprocess.run([str(ROOT / "run.sh"), "wordcount", "--input", "/nao/existe", "--output", "/tmp/y"],
                             capture_output=True)
        self.assertNotEqual(bad.returncode, 0)


if __name__ == "__main__":
    unittest.main()
