# =============================================================
# test-deployment/main.tf
#
# Purpose : End-to-end smoke test that exercises every
#           terraform-module in this repo.
#
# Modules exercised:
#   • resource-group   – creates the container RG
#   • virtual-network  – VNet + subnet (standalone module call)
#   • virtual-machine  – Linux VM inside that subnet
#   • storage-account  – blob storage account in the same RG
#
# Auth    : Set ARM_* env vars (already in your .env file):
#             ARM_CLIENT_ID, ARM_CLIENT_SECRET,
#             ARM_TENANT_ID, ARM_SUBSCRIPTION_ID
#
# Run     :
#   cd terraform-modules/test-deployment
#   source ../../.env          # export ARM_* vars
#   terraform init
#   terraform validate
#   terraform plan  -var-file="terraform.tfvars"
#   terraform apply -var-file="terraform.tfvars" -auto-approve
#   terraform destroy          -var-file="terraform.tfvars" -auto-approve
# =============================================================

terraform {
  required_version = ">= 1.5.0"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 3.100"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # Local state — fine for a smoke test.
  # Flip to the azurerm backend to test remote state too:
  # backend "azurerm" {
  #   resource_group_name  = "infra-platform-rg"
  #   storage_account_name = "infraplatformtfstate842"
  #   container_name       = "tfstate"
  #   key                  = "test-deployment/terraform.tfstate"
  # }
}

provider "azurerm" {
  features {}
  # Reads ARM_CLIENT_ID / ARM_CLIENT_SECRET / ARM_TENANT_ID /
  # ARM_SUBSCRIPTION_ID from the environment automatically.
}

# ── 1. Resource Group ──────────────────────────────────────────────────────────
module "resource_group" {
  source      = "../resource-group"
  name        = var.resource_group_name
  location    = var.location
  environment = var.environment
  project     = var.project_name
  tags        = var.tags
}

# ── 2. Virtual Network (standalone module) ─────────────────────────────────────
module "virtual_network" {
  source              = "../virtual-network"
  name                = "${var.project_name}-${var.environment}-vnet"
  resource_group_name = module.resource_group.name
  location            = module.resource_group.location
  address_space       = var.vnet_address_space
  subnet_name         = var.subnet_name
  subnet_prefix       = var.subnet_prefix
  environment         = var.environment
  project             = var.project_name
  tags                = var.tags

  depends_on = [module.resource_group]
}

# ── 3. Storage Account ─────────────────────────────────────────────────────────
module "storage_account" {
  source              = "../storage-account"
  name                = var.storage_account_name
  resource_group_name = module.resource_group.name
  location            = module.resource_group.location
  environment         = var.environment
  project             = var.project_name
  account_tier        = var.storage_tier
  replication_type    = var.storage_replication
  tags                = var.tags

  depends_on = [module.resource_group]
}

# ── 4. Virtual Machine ─────────────────────────────────────────────────────────
module "virtual_machine" {
  source              = "../virtual-machine"
  name                = var.vm_name
  resource_group_name = module.resource_group.name
  location            = module.resource_group.location
  subnet_id           = module.virtual_network.subnet_id
  os_type             = var.vm_os_type
  size                = var.vm_size
  admin_username      = var.vm_admin_username
  admin_password      = var.vm_admin_password
  environment         = var.environment
  project             = var.project_name
  tags                = var.tags

  data_disk_size_gb      = var.data_disk_size_gb
  data_disk_storage_type = var.data_disk_storage_type

  depends_on = [module.resource_group, module.virtual_network]
}

# ── Outputs ────────────────────────────────────────────────────────────────────
output "resource_group_name" {
  value       = module.resource_group.name
  description = "Name of the Resource Group created"
}

output "resource_group_id" {
  value       = module.resource_group.id
  description = "Resource ID of the Resource Group"
}

output "vnet_name" {
  value       = module.virtual_network.vnet_name
  description = "Virtual Network name"
}

output "subnet_id" {
  value       = module.virtual_network.subnet_id
  description = "Subnet resource ID used by the VM"
}

output "storage_account_name" {
  value       = module.storage_account.name
  description = "Storage account name (lowercase, alphanumeric)"
}

output "storage_account_id" {
  value       = module.storage_account.id
  description = "Resource ID of the storage account"
}

output "vm_name" {
  value       = module.virtual_machine.name
  description = "VM name"
}

output "vm_private_ip" {
  value       = module.virtual_machine.private_ip
  description = "Private IP address of the VM NIC"
}

output "vm_id" {
  value       = module.virtual_machine.vm_id
  description = "Resource ID of the VM"
}

output "data_disk_id" {
  value       = module.virtual_machine.data_disk_id
  description = "Resource ID of the optional data disk (null if disabled)"
}
