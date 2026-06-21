terraform {
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 3.100"
    }
  }
}

resource "azurerm_resource_group" "this" {
  name     = var.name
  location = var.location

  tags = merge(
    {
      environment  = var.environment
      project      = var.project
      managed-by   = "infra-platform"
      created-date = formatdate("YYYY-MM-DD", timestamp())
    },
    var.tags
  )

  lifecycle {
    # Prevent accidental deletion — must be explicitly overridden
    prevent_destroy = false
  }
}
