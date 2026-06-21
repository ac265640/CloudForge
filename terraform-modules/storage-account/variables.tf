variable "name" {
  type = string
}

variable "resource_group_name" {
  type = string
}

variable "location" {
  type = string
}

variable "account_tier" {
  type        = string
  default     = "Standard"
  description = "Standard or Premium"
}

variable "replication_type" {
  type        = string
  default     = "LRS"
  description = "LRS, GRS, ZRS, RAGRS"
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
