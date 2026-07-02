variable "project_name" {
  type        = string
  description = "Short identifier used in all resource names"
}

variable "environment" {
  type        = string
  description = "Deployment environment: dev | staging | prod"
  default     = "dev"
}

variable "location" {
  type        = string
  description = "Azure region (e.g. centralindia, eastus, westeurope)"
  default     = "centralindia"
}

variable "tags" {
  type        = map(string)
  description = "Additional Azure tags applied to every resource"
  default     = {}
}

# ── Resource Group ────────────────────────────────────────────────────────────
variable "resource_group_name" {
  type        = string
  description = "Name of the Resource Group to create"
}

# ── Virtual Network ───────────────────────────────────────────────────────────
variable "vnet_address_space" {
  type        = list(string)
  description = "CIDR block(s) for the Virtual Network"
  default     = ["10.20.0.0/16"]
}

variable "subnet_name" {
  type        = string
  description = "Name of the default subnet"
  default     = "default"
}

variable "subnet_prefix" {
  type        = string
  description = "CIDR block for the default subnet"
  default     = "10.20.1.0/24"
}

# ── Storage Account ───────────────────────────────────────────────────────────
variable "storage_account_name" {
  type        = string
  description = "Storage account name (3-24 chars, lowercase alphanumeric only)"
}

variable "storage_tier" {
  type        = string
  description = "Storage account tier: Standard | Premium"
  default     = "Standard"
}

variable "storage_replication" {
  type        = string
  description = "Replication type: LRS | GRS | ZRS | RAGRS"
  default     = "LRS"
}

# ── Virtual Machine ───────────────────────────────────────────────────────────
variable "vm_name" {
  type        = string
  description = "Name of the Virtual Machine"
}

variable "vm_os_type" {
  type        = string
  description = "OS type: Linux | Windows"
  default     = "Linux"
}

variable "vm_size" {
  type        = string
  description = "Azure VM SKU (e.g. Standard_B1s, Standard_B2s)"
  default     = "Standard_B1s"
}

variable "vm_admin_username" {
  type        = string
  description = "Administrator username for the VM"
  default     = "azureuser"
}

variable "vm_admin_password" {
  type        = string
  sensitive   = true
  description = "Admin password. Leave empty to auto-generate a secure random password."
  default     = ""
}

variable "data_disk_size_gb" {
  type        = number
  description = "Extra managed data disk size in GB. Set to 0 to skip."
  default     = 0
}

variable "data_disk_storage_type" {
  type        = string
  description = "Storage type for the extra data disk: Standard_LRS | Premium_LRS"
  default     = "Standard_LRS"
}
