#!/usr/bin/env bash
# ==============================================================
# validate.sh — Free-Tier Safe smoke-test runner
#
# ⚠️  BUDGET GUARD: You have 200 Azure credits.
#     All resources here are FREE-TIER eligible when limits apply.
#     Always run `./validate.sh destroy` after testing!
#
# Usage:
#   chmod +x validate.sh
#   ./validate.sh           → init + validate + plan  (SAFE — no cost)
#   ./validate.sh apply     → create resources (FREE tier, confirm first)
#   ./validate.sh destroy   → delete everything (confirm first)
#   ./validate.sh all       → plan → apply → destroy in sequence
# ==============================================================

set -euo pipefail

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
CYAN='\033[0;36m'; BOLD='\033[1m'; NC='\033[0m'

info()    { echo -e "${CYAN}[INFO]${NC} $*"; }
success() { echo -e "${GREEN}[OK]${NC}   $*"; }
warn()    { echo -e "${YELLOW}[WARN]${NC} $*"; }
budget()  { echo -e "${YELLOW}${BOLD}[💰 BUDGET]${NC} $*"; }
error()   { echo -e "${RED}[ERR]${NC}  $*"; exit 1; }

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${SCRIPT_DIR}/../../.env"
TFVARS="${SCRIPT_DIR}/terraform.tfvars"

# ── Check Terraform is installed ──────────────────────────────
if ! command -v terraform &>/dev/null; then
  error "Terraform not found. Install it first:
  
  # Option 1 — HashiCorp tap (recommended)
  brew tap hashicorp/tap && brew install hashicorp/tap/terraform

  # Option 2 — tfenv (version manager)
  brew install tfenv && tfenv install latest && tfenv use latest

  # Option 3 — Direct binary (no brew needed)
  curl -Lo /tmp/tf.zip https://releases.hashicorp.com/terraform/1.8.5/terraform_1.8.5_darwin_arm64.zip
  unzip /tmp/tf.zip -d /usr/local/bin/ && chmod +x /usr/local/bin/terraform"
fi

TF_VER=$(terraform version -json | python3 -c "import sys,json; print(json.load(sys.stdin)['terraform_version'])")
info "Terraform $TF_VER found ✓"

# ── Load ARM_* credentials from .env ──────────────────────────
if [[ -f "$ENV_FILE" ]]; then
  info "Loading credentials from $ENV_FILE"
  set -a; source "$ENV_FILE"; set +a
else
  warn ".env not found at $ENV_FILE — assuming ARM_* vars already exported"
fi

for var in ARM_CLIENT_ID ARM_CLIENT_SECRET ARM_TENANT_ID ARM_SUBSCRIPTION_ID; do
  [[ -z "${!var:-}" ]] && error "$var is not set. Check your .env file."
done
success "ARM credentials present ✓"

# ── Budget reminder ────────────────────────────────────────────
budget "Free-tier resources in use: Standard_B1s VM (750 hrs free), Standard LRS Storage (5 GB free), VNet (always free)"
budget "Data disk is DISABLED (data_disk_size_gb=0) to avoid charges"

cd "$SCRIPT_DIR"
ACTION="${1:-plan}"

# ── terraform init ─────────────────────────────────────────────
info "Running: terraform init -upgrade"
terraform init -upgrade
success "init ✓"

# ── terraform validate ─────────────────────────────────────────
info "Running: terraform validate"
terraform validate
success "validate ✓"

# ── terraform fmt check ────────────────────────────────────────
info "Running: terraform fmt -check"
terraform fmt -check -recursive 2>/dev/null && success "fmt ✓" || warn "Some files need formatting (run: terraform fmt -recursive)"

case "$ACTION" in
  plan | all)
    info "Running: terraform plan (read-only — no Azure resources created)"
    terraform plan -var-file="$TFVARS" -out=tfplan
    success "plan complete ✓  — review the output above before applying"
    [[ "$ACTION" == "plan" ]] && exit 0
    ;&  # fall-through for 'all'

  apply | all)
    echo ""
    budget "Resources to be created:"
    budget "  • 1x Standard_B1s Linux VM     → FREE (within 750 hr/month limit)"
    budget "  • 1x Standard LRS Storage Acc  → FREE (within 5 GB/month limit)"
    budget "  • 1x VNet + Subnet             → FREE (always)"
    budget "  • 0x Managed data disks        → FREE (disabled)"
    warn "REMEMBER: Run 'terraform destroy' immediately after testing to avoid idle charges!"
    echo ""
    read -rp "  Type 'yes' to create resources: " CONFIRM
    [[ "$CONFIRM" != "yes" ]] && { info "Aborted."; exit 0; }
    terraform apply -var-file="$TFVARS" -auto-approve
    success "apply complete ✓"
    echo ""
    info "=== OUTPUTS ==="
    terraform output
    [[ "$ACTION" == "apply" ]] && {
      echo ""
      warn "Don't forget to run: ./validate.sh destroy  — when done testing!"
      exit 0
    }
    ;&  # fall-through for 'all'

  destroy | all)
    echo ""
    warn "This will DELETE all resources created by this workspace."
    read -rp "  Type 'yes' to destroy: " CONFIRM
    [[ "$CONFIRM" != "yes" ]] && { info "Aborted."; exit 0; }
    terraform destroy -var-file="$TFVARS" -auto-approve
    success "destroy complete ✓ — all resources removed, billing stopped"
    budget "Credits saved! Resources destroyed cleanly."
    ;;

  *)
    error "Unknown action '$ACTION'. Use: plan | apply | destroy | all"
    ;;
esac
