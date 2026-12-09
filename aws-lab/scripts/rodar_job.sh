#!/usr/bin/env bash
# Inicia o job Glue e espera o término. Uso: aws-lab/scripts/rodar_job.sh <nome-do-job>
set -euo pipefail
JOB="${1:?uso: rodar_job.sh <job>}"
RUN=$(aws glue start-job-run --job-name "$JOB" --region us-east-1 --query JobRunId --output text)
echo "run: $RUN"
while :; do
  ESTADO=$(aws glue get-job-run --job-name "$JOB" --run-id "$RUN" --region us-east-1 --query JobRun.JobRunState --output text)
  echo "$(date +%H:%M:%S) $ESTADO"
  case "$ESTADO" in
    SUCCEEDED) break ;;
    FAILED|ERROR|TIMEOUT|STOPPED) aws glue get-job-run --job-name "$JOB" --run-id "$RUN" --region us-east-1 --query JobRun.ErrorMessage --output text; exit 1 ;;
  esac
  sleep 20
done
aws glue get-job-run --job-name "$JOB" --run-id "$RUN" --region us-east-1 \
  --query 'JobRun.{estado:JobRunState,segundos:ExecutionTime,dpu_segundos:DPUSeconds,workers:NumberOfWorkers}' --output table