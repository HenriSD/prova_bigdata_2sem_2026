"""API HTTP somente-leitura (stdlib: ThreadingHTTPServer, uma thread por requisição)."""
import json
import signal
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from mfacil.io_utils import money, read_csv

REQUIRED = [
    "revenue_by_category.csv",
    "top_categories.csv",
    "dashboard_dataset.csv",
    "pipeline_summary.json",
]
PREFIX = "/receita-por-categoria"


def load_data(directory: str) -> dict:
    d = Path(directory)
    missing = [n for n in REQUIRED if not (d / n).is_file()]
    if missing:
        raise FileNotFoundError(f"arquivos ausentes em {d}: {missing}")
    revenue = sorted(
        ({"category": r["category"], "revenue": money(r["revenue"])}
         for r in read_csv(d / "revenue_by_category.csv")),
        key=lambda r: r["category"],
    )
    top = sorted(
        ({"category": r["category"], "revenue": money(r["revenue"]),
          "rank": int(r["rank"]), "pct_share": money(r["pct_share"])}
         for r in read_csv(d / "dashboard_dataset.csv")),
        key=lambda r: r["rank"],
    )
    summary = json.loads((d / "pipeline_summary.json").read_text(encoding="utf-8"))
    return {"revenue": revenue, "by_cat": {r["category"]: r for r in revenue},
            "top": top, "summary": summary}


def make_handler(data: dict) -> type:
    class Handler(BaseHTTPRequestHandler):
        server_version = "MercadoFacilAPI/1.0"

        def _send(self, status, payload, headers=None):
            body = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _lookup(self, path):
            """Retorna (status, payload) se a rota existe, senão None."""
            if path == "/health":
                return 200, {"status": "ok"}
            if path == PREFIX:
                return 200, data["revenue"]
            if path.startswith(PREFIX + "/"):
                raw = path[len(PREFIX) + 1:]
                if "/" in raw or raw == "":
                    return None
                cat = unquote(raw)
                item = data["by_cat"].get(cat)
                if item is None:
                    return 404, {"erro": f"Categoria não encontrada: {cat}"}
                return 200, item
            if path == "/top-categorias":
                return 200, data["top"]
            if path == "/resumo":
                return 200, data["summary"]
            return None

        def _handle(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length:
                self.rfile.read(min(length, 1_000_000))  # descarta corpo
            path = urlsplit(self.path).path
            if len(path) > 1:
                path = path.rstrip("/")
            found = self._lookup(path)
            if found is None:
                return self._send(404, {"erro": f"Caminho inexistente: {path}"})
            if self.command not in ("GET", "HEAD"):
                return self._send(405, {"erro": f"Método não permitido: {self.command}"},
                                  {"Allow": "GET, HEAD"})
            self._send(*found)

        do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _handle

        def log_message(self, fmt, *args):
            sys.stderr.write("[api] " + fmt % args + "\n")

    return Handler


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128


def create_server(directory: str, port: int = 8000, host: str = "0.0.0.0") -> "Server":
    return Server((host, port), make_handler(load_data(directory)))


def serve(directory: str, port: int = 8000) -> None:
    server = create_server(directory, port)

    def _stop(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, _stop)
    print(f"API no ar em 0.0.0.0:{port}", file=sys.stderr, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
