variable "name" {
  type = string
}

variable "resource_group_name" {
  type = string
}

variable "location" {
  type = string
}

variable "subnet_id" {
  type        = string
  description = "Subnet to deploy the private endpoint into"
}

variable "target_resource_id" {
  type        = string
  description = "ID of the resource to expose via private endpoint"
}

variable "subresource_names" {
  type        = list(string)
  description = "e.g. [\"blob\"] for storage, [\"sqlServer\"] for SQL"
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
