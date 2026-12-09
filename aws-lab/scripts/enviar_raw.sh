#!/usr/bin/env bash
# Envia o dataset em escala para a camada raw do bucket.
# Uso: aws-lab/scripts/enviar_raw.sh <bucket>
set -euo pipefail
BUCKET="${1:?uso: enviar_raw.sh <bucket>}"
DIR="$(cd "$(dirname "$0")/.." && pwd)/data/escala"
for f in events.jsonl products.json; do
  aws s3 cp "$DIR/$f" "s3://$BUCKET/raw/$f" --region us-east-1
done
aws s3 ls "s3://$BUCKET/raw/" --human-readable --summarize --region us-east-1