# test-deployment — Smoke-Test Workspace

A self-contained Terraform workspace that exercises **all four modules** in this repository in one go:

| # | Module | Resources Created |
|---|--------|-------------------|
| 1 | `resource-group` | Azure Resource Group |
| 2 | `virtual-network` | VNet + Subnet |
| 3 | `storage-account` | Blob Storage Account |
| 4 | `virtual-machine` | Linux VM + NIC (+ optional data disk) |

---

## Prerequisites

| Tool | Min version | Install |
|------|------------|---------|
| Terraform | ≥ 1.5.0 | `brew install terraform` |
| Azure CLI | any | `brew install azure-cli` (optional, for interactive login) |

Credentials come from the **ARM_\* environment variables** already in your `../../.env` file — no extra setup needed.

---

## File Layout

```
test-deployment/
├── main.tf            ← root config (calls all 4 modules)
├── variables.tf       ← all input variable declarations
├── terraform.tfvars   ← pre-filled values (safe to commit — no secrets)
├── validate.sh        ← helper script (see below)
└── README.md          ← you are here
```

---

## Quick Start

### 1. Safe run (validate + plan only — zero cost)

```bash
cd terraform-modules/test-deployment
chmod +x validate.sh
./validate.sh          # default = init + validate + fmt-check + plan
```

### 2. Full deploy

```bash
./validate.sh apply    # prompts for confirmation before creating resources
```

### 3. Clean up

```bash
./validate.sh destroy  # prompts for confirmation before deleting resources
```

### 4. Full cycle (plan → apply → destroy) unattended

```bash
./validate.sh all
```

---

## Manual commands (no script)

```bash
# Load creds
export $(grep -v '^#' ../../.env | xargs)

# Init
terraform init

# Validate syntax & types
terraform validate

# Preview — safe, no Azure changes
terraform plan -var-file="terraform.tfvars"

# Create real resources (~$0.012/hr for Standard_B1s)
terraform apply -var-file="terraform.tfvars" -auto-approve

# Check outputs
terraform output

# Tear everything down
terraform destroy -var-file="terraform.tfvars" -auto-approve
```

---

## What the plan creates

```
module.resource_group.azurerm_resource_group.this
module.virtual_network.azurerm_virtual_network.this
module.virtual_network.azurerm_subnet.default
module.storage_account.azurerm_storage_account.this
module.virtual_machine.azurerm_network_interface.this
module.virtual_machine.azurerm_linux_virtual_machine.this[0]
```

Optional (set `data_disk_size_gb > 0` in tfvars):
```
module.virtual_machine.azurerm_managed_disk.data[0]
module.virtual_machine.azurerm_virtual_machine_data_disk_attachment.data[0]
```

---

## Outputs

| Output | Description |
|--------|-------------|
| `resource_group_name` | Name of the created RG |
| `resource_group_id` | Azure Resource ID of the RG |
| `vnet_name` | Virtual Network name |
| `subnet_id` | Subnet resource ID |
| `storage_account_name` | Storage account name |
| `storage_account_id` | Storage account resource ID |
| `vm_name` | VM name |
| `vm_private_ip` | Private IP of the VM's NIC |
| `vm_id` | Azure Resource ID of the VM |
| `data_disk_id` | Resource ID of the optional data disk (`null` if disabled) |

---

## Cost estimate

| Resource | SKU | Approx cost |
|----------|-----|-------------|
| Linux VM | Standard_B1s | ~$0.012 / hr |
| VNet / Subnet | — | Free |
| Storage Account | Standard LRS | ~$0.002 / hr |
| Data disk | Standard LRS | 0 (disabled) |

> **Tip:** Run `terraform destroy` immediately after testing to avoid charges.

---

## Switching to remote state

Uncomment the `backend "azurerm"` block in `main.tf` and fill in your storage account details (already provisioned in the platform stack):

```hcl
backend "azurerm" {
  resource_group_name  = "infra-platform-rg"
  storage_account_name = "infraplatformtfstate842"
  container_name       = "tfstate"
  key                  = "test-deployment/terraform.tfstate"
}
```

Then re-run `terraform init -reconfigure`.
