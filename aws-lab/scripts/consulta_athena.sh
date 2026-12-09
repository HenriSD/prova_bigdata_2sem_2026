#!/usr/bin/env bash
# Executa uma consulta no Athena e imprime tempo, bytes lidos e resultado.
# Uso: aws-lab/scripts/consulta_athena.sh <bucket> "<SQL>"
set -euo pipefail
BUCKET="${1:?bucket}"; SQL="${2:?sql}"
ID=$(aws athena start-query-execution --query-string "$SQL" \
  --query-execution-context Database=mercadofacil \
  --result-configuration OutputLocation="s3://$BUCKET/athena-resultados/" \
  --region us-east-1 --query QueryExecutionId --output text)
while :; do
  S=$(aws athena get-query-execution --query-execution-id "$ID" --region us-east-1 --query QueryExecution.Status.State --output text)
  case "$S" in SUCCEEDED) break ;; FAILED|CANCELLED) echo "$S"; exit 1 ;; esac; sleep 2
done
aws athena get-query-execution --query-execution-id "$ID" --region us-east-1 \
  --query 'QueryExecution.Statistics.{ms:EngineExecutionTimeInMillis,bytes_lidos:DataScannedInBytes}' --output table
aws athena get-query-results --query-execution-id "$ID" --region us-east-1 --output text