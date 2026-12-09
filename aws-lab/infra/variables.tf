variable "region" {
  description = "Região do Learner Lab (obrigatoriamente us-east-1)."
  type        = string
  default     = "us-east-1"
}

variable "lab_role_arn" {
  description = "ARN da LabRole do Learner Lab (muda por aluno/conta). Ex.: arn:aws:iam::123456789012:role/LabRole"
  type        = string

  validation {
    condition     = can(regex("^arn:aws:iam::[0-9]{12}:role/", var.lab_role_arn))
    error_message = "Informe o ARN completo da role, no formato arn:aws:iam::<12 dígitos>:role/LabRole."
  }
}

variable "bucket_name" {
  description = "Nome do bucket S3 (globalmente único). Vazio = mercadofacil-<conta>-<região>."
  type        = string
  default     = ""
}

variable "glue_workers" {
  description = "Número de workers G.1X do job Glue (mínimo 2)."
  type        = number
  default     = 5

  validation {
    condition     = var.glue_workers >= 2
    error_message = "O Glue exige pelo menos 2 workers."
  }
}

variable "job_script_local" {
  description = "Caminho local do script PySpark que será enviado ao S3."
  type        = string
  default     = "../job/job_silver_gold.py"
}