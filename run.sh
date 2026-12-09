#!/usr/bin/env bash
# Interface de Execução: ./run.sh <estagio> --input <caminho> --output <arquivo>
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="$DIR/src${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m mfacil "$@"
