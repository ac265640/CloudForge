# ==============================================================
# terraform.tfvars — test-deployment workspace
# ⚠️  FREE TIER / 200 CREDIT BUDGET — every resource here is
#     either FREE under Azure's free-tier offer or kept at the
#     absolute minimum billable size.
#
# Azure Free-Tier allowances used:
#   • Standard_B1s Linux VM  → 750 hrs/month FREE
#   • Standard LRS Storage   → 5 GB/month FREE
#   • VNet / Subnet          → Always FREE
#   • Resource Group         → Always FREE
#
# ⚡ RULE: Always run `terraform destroy` immediately after
#         testing to avoid idle resource charges.
#
# Estimated cost if left running 1 hour:
#   VM  (B1s)     : $0.0000  (free-tier)
#   Storage (5GB) : $0.0000  (free-tier)
#   VNet          : $0.0000  (always free)
#   TOTAL         : ~$0.00 / hr  ✅
#
# After free-tier exhaustion (if > 750 VM hrs used):
#   VM  (B1s)  : ~$0.012 / hr
#   Storage    : ~$0.002 / hr
#
# ARM_* credentials → loaded from ../../.env (never put secrets here)
# ==============================================================

# ── Identity / Tagging ──────────────────────────────────────────
project_name = "cloudforge"
environment  = "dev"
location     = "centralindia"    # same region as your existing resources

# ── Resource Group ──────────────────────────────────────────────
resource_group_name = "cloudforge-test-dev-rg"

# ── Virtual Network ─────────────────────────────────────────────
# CIDR chosen to not overlap poc-vm (10.10.x) or other platform vnets
vnet_address_space = ["10.20.0.0/16"]
subnet_name        = "test-subnet"
subnet_prefix      = "10.20.1.0/24"

# ── Storage Account ─────────────────────────────────────────────
# ✅ FREE TIER: 5 GB LRS storage/month
# Name must be globally unique, 3-24 chars, lowercase + digits only.
storage_account_name = "cftestdev842"
storage_tier         = "Standard"    # NOT Premium — Premium has no free tier
storage_replication  = "LRS"         # Cheapest replication; no GRS/ZRS

# ── Virtual Machine ─────────────────────────────────────────────
# ✅ FREE TIER: Standard_B1s Linux = 750 hrs/month free
# ❌ AVOID: D-series, E-series, GPU — not free tier
vm_name           = "cf-test-dev-vm"
vm_os_type        = "Linux"          # Windows would consume free-tier B1s hours faster
vm_size           = "Standard_B1s"   # 1 vCPU, 1 GB RAM — smallest, cheapest, FREE
vm_admin_username = "azureuser"
vm_admin_password = ""               # empty → module auto-generates a secure password

# ── Extra Data Disk ─────────────────────────────────────────────
# ❌ KEEP AT 0 — managed disks are NOT in the Azure free tier
# Enabling this would charge ~$0.04/GB/month
data_disk_size_gb      = 0
data_disk_storage_type = "Standard_LRS"

# ── Tags ─────────────────────────────────────────────────────────
tags = {
  owner       = "platform-team"
  purpose     = "smoke-test"
  budget      = "free-tier"
  managed-by  = "infra-platform"
}
