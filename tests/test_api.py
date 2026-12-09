import json
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from mfacil.api import create_server  # noqa: E402
from mfacil.io_utils import write_csv, write_json  # noqa: E402


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp())
        write_csv(cls.dir / "revenue_by_category.csv", ["category", "revenue"],
                  [("Moda", "20.00"), ("Eletrônicos", "80.00")])
        write_csv(cls.dir / "top_categories.csv", ["category", "revenue", "rank"],
                  [("Eletrônicos", "80.00", 1), ("Moda", "20.00", 2)])
        write_csv(cls.dir / "dashboard_dataset.csv", ["category", "revenue", "rank", "pct_share"],
                  [("Eletrônicos", "80.00", 1, "80.00"), ("Moda", "20.00", 2, "20.00")])
        write_json(cls.dir / "pipeline_summary.json", {"top_category": "Eletrônicos"})
        cls.server = create_server(cls.dir, port=0, host="127.0.0.1")
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def call(self, method, path):
        c = HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request(method, path)
        r = c.getresponse()
        body = json.loads(r.read().decode("utf-8"))
        c.close()
        return r.status, body

    def test_health(self):
        self.assertEqual(self.call("GET", "/health"), (200, {"status": "ok"}))

    def test_lista_ordenada(self):
        s, b = self.call("GET", "/receita-por-categoria")
        self.assertEqual([x["category"] for x in b], ["Eletrônicos", "Moda"])

    def test_categoria_acentuada_e_404(self):
        s, b = self.call("GET", "/receita-por-categoria/" + quote("Eletrônicos"))
        self.assertEqual((s, b), (200, {"category": "Eletrônicos", "revenue": "80.00"}))
        s, b = self.call("GET", "/receita-por-categoria/Nada")
        self.assertEqual(s, 404)
        self.assertIn("erro", b)

    def test_top_e_resumo(self):
        s, b = self.call("GET", "/top-categorias")
        self.assertEqual(b[0], {"category": "Eletrônicos", "pct_share": "80.00", "rank": 1, "revenue": "80.00"})
        self.assertEqual(self.call("GET", "/resumo"), (200, {"top_category": "Eletrônicos"}))

    def test_404_e_405(self):
        self.assertEqual(self.call("GET", "/xyz")[0], 404)
        s, b = self.call("POST", "/health")
        self.assertEqual(s, 405)
        self.assertIn("erro", b)

    def test_concorrencia(self):
        with ThreadPoolExecutor(32) as ex:
            results = list(ex.map(lambda _: self.call("GET", "/top-categorias")[0], range(200)))
        self.assertTrue(all(s == 200 for s in results))


if __name__ == "__main__":
    unittest.main()
