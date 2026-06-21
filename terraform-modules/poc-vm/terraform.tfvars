# ==============================================================
# terraform.tfvars — PoC VM Workspace
#
# Fill in your Azure subscription details before running.
# DO NOT commit real secrets (passwords, client secrets) to git.
# ==============================================================

# ── Identity ────────────────────────────────────────────────────
project_name = "poc"
environment  = "dev"
location     = "centralindia"

# ── Resource Group ──────────────────────────────────────────────
resource_group_name = "poc-vm-dev-rg"

# ── Virtual Machine ─────────────────────────────────────────────
vm_name           = "poc-vm-dev"
vm_os_type        = "Linux"
vm_size           = "Standard_B1s"   # Cheapest SKU — ~$0.012 / hr
vm_admin_username = "azureuser"
vm_admin_password = ""               # Leave empty → auto-generates a secure password

# ── Data Disk (optional) ─────────────────────────────────────────
# Set to 0 to skip the extra disk, or e.g. 32 to attach a 32 GB disk.
data_disk_size_gb      = 0
data_disk_storage_type = "Standard_LRS"

# ── Tags ─────────────────────────────────────────────────────────
tags = {
  owner   = "platform-team"
  purpose = "poc"
}
