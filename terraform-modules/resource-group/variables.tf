variable "name" {
  type        = string
  description = "Resource group name"
}

variable "location" {
  type        = string
  description = "Azure region"
}

variable "environment" {
  type        = string
  description = "dev / staging / prod"
}

variable "project" {
  type        = string
  description = "Project name for tagging"
}

variable "tags" {
  type    = map(string)
  default = {}
}
