variable "name" {
  type = string
}

variable "resource_group_name" {
  type = string
}

variable "location" {
  type = string
}

variable "os_type" {
  type        = string
  default     = "Linux"
  description = "Linux or Windows"
}

variable "size" {
  type        = string
  default     = "Standard_B2ms"
  description = "VM SKU size"
}

variable "admin_username" {
  type    = string
  default = "azureuser"
}

variable "admin_password" {
  type      = string
  sensitive = true
  default   = ""
}

variable "subnet_id" {
  type        = string
  description = "Subnet to place the NIC in"
}

variable "environment" {
  type = string
}

variable "project" {
  type = string
}

variable "tags" {
  type    = map(string)
  default = {}
}

variable "data_disk_size_gb" {
  type        = number
  default     = 0
  description = "Size in GB of an optional additional managed data disk. 0 = no extra disk."
}

variable "data_disk_storage_type" {
  type        = string
  default     = "Standard_LRS"
  description = "Storage account type for the additional data disk (Standard_LRS, Premium_LRS, etc.)"
}
