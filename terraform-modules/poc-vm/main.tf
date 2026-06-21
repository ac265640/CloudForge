# ============================================================
# PoC Workspace: Resource Group + Virtual Machine (+ NIC + optional Data Disk)
#
# Purpose  : Demonstrate that the terraform-modules can create
#            and destroy a VM end-to-end via plain Terraform CLI.
# Usage    : See README.md
# ============================================================

terraform {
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
  required_version = ">= 1.5.0"

  # Using local backend for PoC — no Azure Blob storage required
  # To enable remote state, uncomment the backend block below:
  # backend "azurerm" {
  #   resource_group_name  = "infra-platform-rg"
  #   storage_account_name = "<your_storage_account>"
  #   container_name       = "tfstate"
  #   key                  = "poc-vm/terraform.tfstate"
  # }
}

provider "azurerm" {
  features {}
  # Credentials are read from environment variables:
  # ARM_CLIENT_ID, ARM_CLIENT_SECRET, ARM_TENANT_ID, ARM_SUBSCRIPTION_ID
  # Or set them in terraform.tfvars (DO NOT commit secrets).
}

# ── Resource Group ─────────────────────────────────────────────────────────────
module "resource_group" {
  source      = "../resource-group"
  name        = var.resource_group_name
  location    = var.location
  environment = var.environment
  project     = var.project_name
  tags        = var.tags
}

# ── Virtual Network (minimal, single subnet) ───────────────────────────────────
resource "azurerm_virtual_network" "poc" {
  name                = "${var.project_name}-poc-vnet"
  location            = module.resource_group.location
  resource_group_name = module.resource_group.name
  address_space       = ["10.10.0.0/16"]
  tags                = var.tags

  depends_on = [module.resource_group]
}

resource "azurerm_subnet" "poc" {
  name                 = "poc-subnet"
  resource_group_name  = module.resource_group.name
  virtual_network_name = azurerm_virtual_network.poc.name
  address_prefixes     = ["10.10.1.0/24"]
}

# ── Virtual Machine (includes NIC + optional data disk) ───────────────────────
module "virtual_machine" {
  source              = "../virtual-machine"
  name                = var.vm_name
  resource_group_name = module.resource_group.name
  location            = module.resource_group.location
  subnet_id           = azurerm_subnet.poc.id
  os_type             = var.vm_os_type
  size                = var.vm_size
  admin_username      = var.vm_admin_username
  admin_password      = var.vm_admin_password
  environment         = var.environment
  project             = var.project_name
  tags                = var.tags

  # Optional: set > 0 to attach an extra managed data disk
  data_disk_size_gb      = var.data_disk_size_gb
  data_disk_storage_type = var.data_disk_storage_type

  depends_on = [module.resource_group, azurerm_subnet.poc]
}

# ── Outputs ────────────────────────────────────────────────────────────────────
output "resource_group_name" {
  value       = module.resource_group.name
  description = "Name of the created Resource Group"
}

output "resource_group_id" {
  value       = module.resource_group.id
  description = "Azure Resource ID of the Resource Group"
}

output "vm_name" {
  value       = module.virtual_machine.name
  description = "Name of the created Virtual Machine"
}

output "vm_private_ip" {
  value       = module.virtual_machine.private_ip
  description = "Private IP address assigned to the VM's NIC"
}

output "vm_id" {
  value       = module.virtual_machine.vm_id
  description = "Azure Resource ID of the Virtual Machine"
}

output "data_disk_id" {
  value       = module.virtual_machine.data_disk_id
  description = "Azure Resource ID of the additional data disk (null if not enabled)"
}
