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
}

# Random password for the VM admin account
resource "random_password" "admin" {
  count   = var.admin_password == "" ? 1 : 0
  length  = 20
  special = true
}

locals {
  password = var.admin_password != "" ? var.admin_password : random_password.admin[0].result
  common_tags = merge(
    {
      environment = var.environment
      project     = var.project
      managed-by  = "infra-platform"
    },
    var.tags
  )
  is_windows = var.os_type == "Windows"

  # Resolved VM resource ID for disk attachment
  vm_id = local.is_windows ? (
    length(azurerm_windows_virtual_machine.this) > 0 ? azurerm_windows_virtual_machine.this[0].id : ""
  ) : (
    length(azurerm_linux_virtual_machine.this) > 0 ? azurerm_linux_virtual_machine.this[0].id : ""
  )
}

resource "azurerm_network_interface" "this" {
  name                = "${var.name}-nic"
  location            = var.location
  resource_group_name = var.resource_group_name
  tags                = local.common_tags

  ip_configuration {
    name                          = "internal"
    subnet_id                     = var.subnet_id
    private_ip_address_allocation = "Dynamic"
  }
}

resource "azurerm_linux_virtual_machine" "this" {
  count                           = local.is_windows ? 0 : 1
  name                            = var.name
  location                        = var.location
  resource_group_name             = var.resource_group_name
  size                            = var.size
  admin_username                  = var.admin_username
  admin_password                  = local.password
  disable_password_authentication = false
  tags                            = local.common_tags

  network_interface_ids = [azurerm_network_interface.this.id]

  os_disk {
    caching              = "ReadWrite"
    storage_account_type = "Standard_LRS"
  }

  source_image_reference {
    publisher = "Canonical"
    offer     = "0001-com-ubuntu-server-jammy"
    sku       = "22_04-lts-gen2"
    version   = "latest"
  }
}

resource "azurerm_windows_virtual_machine" "this" {
  count               = local.is_windows ? 1 : 0
  name                = var.name
  computer_name       = substr(replace(var.name, "-", ""), 0, 15)
  location            = var.location
  resource_group_name = var.resource_group_name
  size                = var.size
  admin_username      = var.admin_username
  admin_password      = local.password
  tags                = local.common_tags

  network_interface_ids = [azurerm_network_interface.this.id]

  os_disk {
    caching              = "ReadWrite"
    storage_account_type = "Standard_LRS"
  }

  source_image_reference {
    publisher = "MicrosoftWindowsServer"
    offer     = "WindowsServer"
    sku       = "2022-datacenter-azure-edition"
    version   = "latest"
  }
}

# ── Optional additional managed data disk ─────────────────────────────────────
resource "azurerm_managed_disk" "data" {
  count                = var.data_disk_size_gb > 0 ? 1 : 0
  name                 = "${var.name}-datadisk"
  location             = var.location
  resource_group_name  = var.resource_group_name
  storage_account_type = var.data_disk_storage_type
  create_option        = "Empty"
  disk_size_gb         = var.data_disk_size_gb
  tags                 = local.common_tags
}

resource "azurerm_virtual_machine_data_disk_attachment" "data" {
  count              = var.data_disk_size_gb > 0 ? 1 : 0
  managed_disk_id    = azurerm_managed_disk.data[0].id
  virtual_machine_id = local.vm_id
  lun                = 10
  caching            = "ReadWrite"
}
