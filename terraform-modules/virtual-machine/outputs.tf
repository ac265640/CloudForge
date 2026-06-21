output "id"   { value = azurerm_network_interface.this.id }
output "name" { value = var.name }
output "private_ip" {
  value = azurerm_network_interface.this.private_ip_address
}
output "vm_id" {
  value       = local.vm_id
  description = "The Azure Resource ID of the virtual machine."
}
output "data_disk_id" {
  value       = var.data_disk_size_gb > 0 ? azurerm_managed_disk.data[0].id : null
  description = "The Resource ID of the additional managed data disk, if provisioned."
}
