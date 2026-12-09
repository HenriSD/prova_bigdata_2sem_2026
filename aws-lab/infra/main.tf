data "aws_caller_identity" "atual" {}

locals {
  bucket     = var.bucket_name != "" ? var.bucket_name : "mercadofacil-${data.aws_caller_identity.atual.account_id}-${var.region}"
  script_key = "scripts/job_silver_gold.py"
  nome_job   = "mercadofacil-silver-gold"
}

# ---------------------------------------------------------------------------
# Bucket S3 privado.
# O recurso aws_s3_bucket é bloqueado por SCP no Learner Lab, então o bucket é
# criado pela AWS CLI via null_resource (justificativa em ../nuvem.md).
# O provisioner de destroy esvazia o bucket e o remove.
# ---------------------------------------------------------------------------
resource "null_resource" "bucket" {
  triggers = {
    bucket = local.bucket
    region = var.region
  }

  provisioner "local-exec" {
    command     = <<-EOT
      set -euo pipefail
      aws s3api create-bucket --bucket "${self.triggers.bucket}" --region "${self.triggers.region}"
      aws s3api put-public-access-block --bucket "${self.triggers.bucket}" \
        --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
      aws s3api put-bucket-encryption --bucket "${self.triggers.bucket}" \
        --server-side-encryption-configuration '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
    EOT
    interpreter = ["/bin/bash", "-c"]
  }

  provisioner "local-exec" {
    when        = destroy
    command     = <<-EOT
      set -uo pipefail
      aws s3 rm "s3://${self.triggers.bucket}" --recursive --region "${self.triggers.region}" || true
      aws s3api delete-bucket --bucket "${self.triggers.bucket}" --region "${self.triggers.region}"
    EOT
    interpreter = ["/bin/bash", "-c"]
  }
}

# Envia o script do job para o S3 (reenvia quando o arquivo muda).
resource "null_resource" "script_job" {
  triggers = {
    hash   = filemd5(var.job_script_local)
    bucket = local.bucket
  }

  provisioner "local-exec" {
    command     = "aws s3 cp '${var.job_script_local}' 's3://${local.bucket}/${local.script_key}' --region '${var.region}'"
    interpreter = ["/bin/bash", "-c"]
  }

  depends_on = [null_resource.bucket]
}

# ---------------------------------------------------------------------------
# Catálogo, job e crawler (usam a LabRole existente; nenhuma role/policy é criada)
# ---------------------------------------------------------------------------
resource "aws_glue_catalog_database" "mercadofacil" {
  name        = "mercadofacil"
  description = "Tabelas da camada gold da MercadoFacil"
}

resource "aws_glue_job" "silver_gold" {
  name              = local.nome_job
  role_arn          = var.lab_role_arn
  glue_version      = "4.0"
  worker_type       = "G.1X"
  number_of_workers = var.glue_workers
  timeout           = 60
  max_retries       = 0

  command {
    name            = "glueetl"
    python_version  = "3"
    script_location = "s3://${local.bucket}/${local.script_key}"
  }

  default_arguments = {
    "--job-language"                     = "python"
    "--enable-metrics"                   = "true"
    "--enable-continuous-cloudwatch-log" = "true"
    "--input"                            = "s3://${local.bucket}/raw"
    "--output"                           = "s3://${local.bucket}"
    "--layout-alternativo"               = "sim"
  }

  depends_on = [null_resource.script_job]
}

resource "aws_glue_crawler" "gold" {
  name          = "mercadofacil-gold"
  role          = var.lab_role_arn
  database_name = aws_glue_catalog_database.mercadofacil.name
  description   = "Cataloga as tabelas Parquet da camada gold"

  s3_target {
    path = "s3://${local.bucket}/gold/"
  }

  schema_change_policy {
    delete_behavior = "LOG"
    update_behavior = "UPDATE_IN_DATABASE"
  }

  depends_on = [null_resource.bucket]
}