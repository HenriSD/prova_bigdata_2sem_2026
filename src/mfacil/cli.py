"""Despachante: valida argumentos e chama o estágio pedido."""
import argparse
import importlib
import sys
from pathlib import Path

STAGES = {
    "wordcount": "mfacil.wordcount",
    "stream": "mfacil.stream",
    "nosql": "mfacil.nosql",
    "rdd": "mfacil.rdd",
    "sql": "mfacil.sql",
    "ml": "mfacil.ml",
    "nlp": "mfacil.nlp",
    "dw": "mfacil.dw",
    "viz": "mfacil.viz",
    "pipeline": "mfacil.pipeline",
    "api": "mfacil.api",
}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="run.sh")
    p.add_argument("estagio", choices=sorted(STAGES))
    p.add_argument("--input", required=True)
    p.add_argument("--output")
    p.add_argument("--port", type=int, default=8000)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)  # estágio desconhecido -> exit 2
    if not Path(args.input).exists():
        print(f"erro: entrada inexistente: {args.input}", file=sys.stderr)
        return 1
    try:
        # import preguiçoso: 'wordcount' não precisa carregar o Spark
        mod = importlib.import_module(STAGES[args.estagio])
        if args.estagio == "api":
            mod.serve(args.input, args.port)
        else:
            if not args.output:
                print("erro: --output é obrigatório", file=sys.stderr)
                return 1
            Path(args.output).parent.mkdir(parents=True, exist_ok=True)
            mod.run(args.input, args.output)
    except Exception as exc:  # qualquer falha -> código != 0
        print(f"erro no estágio {args.estagio}: {exc!r}", file=sys.stderr)
        return 1
    return 0
