# poc-vm — Standalone PoC Workspace
# README

## What This Does

This is a **self-contained Terraform workspace** (not a reusable module) that demonstrates creating and destroying the full VM stack using the existing `infra-platform` Terraform modules:

| Resource | Module | Notes |
|---|---|---|
| Resource Group | `../resource-group` | Created first, destroyed last |
| Virtual Network | inline | Minimal single-subnet VNet |
| Subnet | inline | `10.10.1.0/24` |
| Network Interface Card (NIC) | `../virtual-machine` | Auto-attached to the subnet |
| Virtual Machine | `../virtual-machine` | Linux (`Standard_B1s`) by default |
| Managed Data Disk | `../virtual-machine` | Optional — set `data_disk_size_gb > 0` |

---

## Accomplishment Criteria ✅

- `terraform apply` → creates RG + VNet + NIC + VM (+ optional data disk)
- `terraform destroy` → removes everything cleanly

---

## Prerequisites

You need these environment variables set (or pass them as `-var` flags):

```bash
export ARM_CLIENT_ID="<your-service-principal-app-id>"
export ARM_CLIENT_SECRET="<your-service-principal-secret>"
export ARM_TENANT_ID="<your-azure-tenant-id>"
export ARM_SUBSCRIPTION_ID="<your-azure-subscription-id>"
```

---

## Quick Start

```bash
# 1. Navigate to this workspace
cd infra-platform/terraform-modules/poc-vm

# 2. Initialise (downloads providers)
terraform init

# 3. Preview what will be created
terraform plan

# 4. Create all resources
terraform apply -auto-approve

# 5. Verify outputs
terraform output

# 6. DESTROY everything when done
terraform destroy -auto-approve
```

---

## Configuration

Edit `terraform.tfvars` to customise the deployment:

| Variable | Default | Description |
|---|---|---|
| `project_name` | `poc` | Short identifier |
| `environment` | `dev` | dev / staging / prod |
| `location` | `centralindia` | Azure region |
| `resource_group_name` | `poc-vm-dev-rg` | RG name |
| `vm_name` | `poc-vm-dev` | VM name |
| `vm_os_type` | `Linux` | Linux or Windows |
| `vm_size` | `Standard_B1s` | VM SKU (~$0.012/hr) |
| `vm_admin_username` | `azureuser` | Login username |
| `vm_admin_password` | `""` | Leave empty → auto-generated |
| `data_disk_size_gb` | `0` | Extra disk size in GB (0 = disabled) |
| `data_disk_storage_type` | `Standard_LRS` | Disk tier |

### Enabling the Data Disk

In `terraform.tfvars`:

```hcl
data_disk_size_gb      = 32     # attach a 32 GB disk
data_disk_storage_type = "Standard_LRS"
```

---

## Cost Estimate

| Resource | SKU | Est. hourly |
|---|---|---|
| VM | Standard_B1s | ~$0.012 |
| OS Disk | Standard_LRS 30 GB | ~$0.001 |
| Data Disk | Standard_LRS 32 GB (if enabled) | ~$0.001 |
| **Total** | | **~$0.014/hr** |

> **Tip:** Always run `terraform destroy` when done to avoid ongoing charges.

---

## State

This workspace uses **local state** by default (`terraform.tfstate`).  
To use remote Azure Blob state, uncomment the `backend "azurerm"` block in `main.tf`.
