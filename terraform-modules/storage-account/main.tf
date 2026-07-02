terraform {
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 3.100"
    }
  }
}

locals {
  # Storage account names must be 3-24 chars, lowercase, alphanumeric only
  safe_name = lower(replace(var.name, "/[^a-z0-9]/", ""))
  common_tags = merge(
    {
      environment = var.environment
      project     = var.project
      managed-by  = "infra-platform"
    },
    var.tags
  )
}

resource "azurerm_storage_account" "this" {
  name                     = local.safe_name
  resource_group_name      = var.resource_group_name
  location                 = var.location
  account_tier             = var.account_tier
  account_replication_type = var.replication_type

  # Security hardening
  min_tls_version                 = "TLS1_2"
  enable_https_traffic_only       = true
  allow_nested_items_to_be_public = false

  tags = local.common_tags
}
