# ── Core ────────────────────────────────────────────────────────────────────────
variable "project_name" {
  type        = string
  description = "Short identifier for the project (e.g. poc, billing-server)"
}

variable "environment" {
  type        = string
  description = "Deployment environment: dev | staging | prod"
  default     = "dev"
}

variable "location" {
  type        = string
  description = "Azure region (e.g. centralindia, eastus)"
  default     = "centralindia"
}

variable "tags" {
  type        = map(string)
  description = "Additional Azure tags to apply to all resources"
  default     = {}
}

# ── Resource Group ───────────────────────────────────────────────────────────────
variable "resource_group_name" {
  type        = string
  description = "Name of the Resource Group to create"
}

# ── Virtual Machine ───────────────────────────────────────────────────────────────
variable "vm_name" {
  type        = string
  description = "Name of the Virtual Machine"
}

variable "vm_os_type" {
  type        = string
  description = "OS type: Linux or Windows"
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

# ── Data Disk (optional) ─────────────────────────────────────────────────────────
variable "data_disk_size_gb" {
  type        = number
  description = "Size in GB of an additional managed data disk. Set to 0 to skip."
  default     = 0
}

variable "data_disk_storage_type" {
  type        = string
  description = "Storage type for the data disk: Standard_LRS | Premium_LRS | UltraSSD_LRS"
  default     = "Standard_LRS"
}
