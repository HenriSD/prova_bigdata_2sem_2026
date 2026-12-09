#!/usr/bin/env bash
# Roda o crawler da gold e espera. Uso: aws-lab/scripts/rodar_crawler.sh <crawler>
set -euo pipefail
C="${1:?uso: rodar_crawler.sh <crawler>}"
aws glue start-crawler --name "$C" --region us-east-1
while [ "$(aws glue get-crawler --name "$C" --region us-east-1 --query Crawler.State --output text)" != "READY" ]; do sleep 10; done
aws glue get-crawler --name "$C" --region us-east-1 --query Crawler.LastCrawl.Status --output text