# Low-credit Part 1 core: KMS + Secrets Manager + single-AZ RDS Postgres 16.
# No NAT Gateway, no Multi-AZ, no Performance Insights.

data "aws_vpc" "default" {
  default = true
}

data "aws_subnets" "default" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }
}

data "aws_caller_identity" "current" {}

resource "random_password" "db" {
  length           = 24
  special          = true
  override_special = "!#$%&*()-_=+"
}

resource "aws_kms_key" "rds" {
  description             = "${var.project}-${var.environment} RDS and secret encryption"
  deletion_window_in_days = 7
  enable_key_rotation     = true
}

resource "aws_kms_alias" "rds" {
  name          = "alias/${var.project}-${var.environment}-rds"
  target_key_id = aws_kms_key.rds.key_id
}

resource "aws_security_group" "rds" {
  name        = "${var.project}-${var.environment}-rds"
  description = "Postgres access scoped to the current dev/runner CIDR"
  vpc_id      = data.aws_vpc.default.id

  ingress {
    description = "Postgres from allowed dev/runner CIDR"
    from_port   = 5432
    to_port     = 5432
    protocol    = "tcp"
    cidr_blocks = [var.allowed_cidr]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "${var.project}-${var.environment}-rds"
  }
}

resource "aws_db_subnet_group" "rds" {
  name       = "${var.project}-${var.environment}-rds"
  subnet_ids = data.aws_subnets.default.ids

  tags = {
    Name = "${var.project}-${var.environment}-rds"
  }
}

resource "aws_db_instance" "postgres" {
  identifier     = "${var.project}-${var.environment}-pg"
  engine         = "postgres"
  engine_version = var.db_engine_version
  instance_class = var.db_instance_class

  db_name  = var.db_name
  username = var.db_username
  password = random_password.db.result
  port     = 5432

  allocated_storage     = var.allocated_storage
  max_allocated_storage = 20
  storage_type          = "gp3"
  storage_encrypted     = true
  kms_key_id            = aws_kms_key.rds.arn

  db_subnet_group_name   = aws_db_subnet_group.rds.name
  vpc_security_group_ids = [aws_security_group.rds.id]
  publicly_accessible    = var.publicly_accessible
  multi_az               = false

  backup_retention_period = 1
  deletion_protection     = false
  skip_final_snapshot     = true
  apply_immediately       = true

  auto_minor_version_upgrade   = true
  performance_insights_enabled = false
  monitoring_interval          = 0

  tags = {
    Name = "${var.project}-${var.environment}-pg"
  }
}

resource "aws_secretsmanager_secret" "rds" {
  name                    = "${var.project}/${var.environment}/rds"
  kms_key_id              = aws_kms_key.rds.arn
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret_version" "rds" {
  secret_id = aws_secretsmanager_secret.rds.id
  secret_string = jsonencode({
    engine   = "postgres"
    host     = aws_db_instance.postgres.address
    port     = aws_db_instance.postgres.port
    dbname   = var.db_name
    username = var.db_username
    password = random_password.db.result
  })
}
