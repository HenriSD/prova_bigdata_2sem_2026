output "bucket" {
  description = "Nome do bucket S3 com as camadas raw, silver, quarentena e gold."
  value       = local.bucket
}

output "raw_uri" {
  description = "Onde enviar events.jsonl e products.json."
  value       = "s3://${local.bucket}/raw/"
}

output "glue_job" {
  description = "Nome do job Glue (aws glue start-job-run --job-name ...)."
  value       = aws_glue_job.silver_gold.name
}

output "glue_crawler" {
  description = "Nome do crawler da camada gold."
  value       = aws_glue_crawler.gold.name
}

output "glue_database" {
  description = "Banco do Data Catalog consultado no Athena."
  value       = aws_glue_catalog_database.mercadofacil.name
}