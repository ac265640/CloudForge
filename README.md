<div align="center">

<img src="https://img.shields.io/badge/Azure-0078D4?style=for-the-badge&logo=microsoftazure&logoColor=white" />
<img src="https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white" />
<img src="https://img.shields.io/badge/React-61DAFB?style=for-the-badge&logo=react&logoColor=black" />
<img src="https://img.shields.io/badge/Terraform-7B42BC?style=for-the-badge&logo=terraform&logoColor=white" />
<img src="https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white" />
<img src="https://img.shields.io/badge/PostgreSQL-336791?style=for-the-badge&logo=postgresql&logoColor=white" />

# ☁️ CloudForge

**Self-Service Azure  Infrastructure  Platform**

*Provision, manage, and decommission Azure resources through a polished portal — no cloud expertise required.*

[Portal](http://localhost:3001) · [API Docs](http://localhost:8001/docs) · [Report Bug](https://github.com/ac265640/CloudForge/issues)

</div>

---

## 🎬 Demo Video

> **Watch CloudForge in action** — AI-powered form filling, real-time Terraform deployment, and the full portal walkthrough.

[![CloudForge Demo](https://img.shields.io/badge/Watch%20Demo-Loom-625DF5?style=for-the-badge&logo=loom&logoColor=white)](https://www.loom.com/share/67a676ca459748f0b7877005fb2af192)

---


## 📌 What Is CloudForge?

CloudForge is an **internal developer platform** that lets teams provision and manage Azure infrastructure through a clean self-service web portal — without needing to write Terraform or touch the Azure portal directly.

Think of it as your team's own mini-Azure: request a VM, storage account, or virtual network, watch real-time Terraform logs, get AI-generated summaries, and have production changes routed through an approval workflow automatically.

---

## ✨ Key Features

| Feature | Description |
|---|---|
| 🤖 **AI-Powered Requests** | Describe infra in plain English — Gemini parses it into structured form fields |
| ⚡ **Real-Time Execution Logs** | Watch `terraform apply` / `destroy` stream live via Server-Sent Events |
| 🔐 **Approval Workflows** | Production deployments require admin approval via Microsoft Teams notifications |
| 📋 **Human-Readable Receipts** | AI generates a plain-English summary of what was provisioned after each deployment |
| 💰 **Budget Guardrails** | Configurable warning/critical thresholds on Azure credit spend |
| ⏱️ **Auto-Destroy Scheduling** | Set an expiry date — resources are automatically decommissioned when it passes |
| 🔍 **Drift Detection** | Scheduled checks detect when live Azure state drifts from Terraform state |
| 📦 **tfvars CRUD API** | Full REST API (GET/PUT/PATCH/DELETE/RESET) to manage Terraform variable files |
| 🏗️ **Reusable Terraform Modules** | Production-grade modules for VM, Storage, VNet, Private Endpoint, Resource Group |
| 🧪 **Standalone PoC Workspace** | Run `terraform apply` / `destroy` for a full RG+VM stack without the platform |

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      CloudForge Stack                        │
├──────────────────┬──────────────────┬───────────────────────┤
│   React Frontend │  FastAPI Backend  │   Terraform Worker    │
│   (Port 3001)    │   (Port 8001)     │   (Docker sidecar)    │
│                  │                  │                        │
│  • Dashboard     │  • REST API       │  • Runs tf init/apply  │
│  • New Request   │  • SSE log stream │  • Streams logs to DB  │
│  • Deploy detail │  • AI integration │  • Writes TF outputs   │
│  • Approval UI   │  • Approval flow  │                        │
└──────────────────┴────────┬─────────┴───────────────────────┘
                            │
           ┌────────────────┼────────────────┐
           │                │                │
    PostgreSQL DB    Azure Service Bus   Azure Blob
    (state & logs)   (job queue)        (TF state)
```

---

## 📁 Project Structure

```
CloudForge/
├── backend/                    # FastAPI application
│   ├── app/
│   │   ├── main.py             # App entry point, router registration
│   │   ├── config.py           # Pydantic settings (reads from .env)
│   │   ├── models/             # SQLAlchemy ORM models
│   │   │   ├── deployment.py   # Deployment lifecycle model
│   │   │   ├── request.py      # InfraRequest model
│   │   │   └── user.py         # User model
│   │   ├── routers/            # API route handlers
│   │   │   ├── deployments.py  # Trigger, decommission, SSE logs
│   │   │   ├── requests.py     # Create / list infra requests
│   │   │   ├── approvals.py    # Approval workflow endpoints
│   │   │   ├── tfvars.py       # CRUD API for terraform.tfvars ✨ NEW
│   │   │   └── ai.py           # Natural language parsing endpoint
│   │   ├── services/
│   │   │   ├── ai_service.py         # Google Gemini integration
│   │   │   ├── terraform_generator.py# Generates .tf files from form data
│   │   │   ├── tfvars_service.py     # HCL tfvars parse/serialize ✨ NEW
│   │   │   ├── github_service.py     # Commits TF configs to GitHub
│   │   │   ├── notification_service.py# Teams webhook notifications
│   │   │   ├── drift_detector.py     # Azure drift detection
│   │   │   └── auto_destroy_scheduler.py # Expiry-based auto-destroy
│   │   └── workers/
│   │       ├── deployment_worker.py  # Core TF apply/destroy execution
│   │       └── scheduler.py          # Background cron-style scheduler
│   ├── requirements.txt
│   └── Dockerfile
│
├── frontend/                   # React + TypeScript portal
│   ├── src/
│   │   ├── App.tsx
│   │   ├── pages/
│   │   └── components/
│   ├── package.json
│   └── Dockerfile
│
├── terraform-modules/          # Reusable Terraform modules
│   ├── resource-group/         # Azure Resource Group
│   ├── virtual-machine/        # VM + NIC + optional data disk ✨ EXTENDED
│   ├── virtual-network/        # VNet + Subnet
│   ├── storage-account/        # Azure Storage Account
│   ├── private-endpoint/       # Private Endpoint
│   └── poc-vm/                 # ✨ NEW — standalone PoC workspace
│       ├── main.tf
│       ├── variables.tf
│       ├── terraform.tfvars
│       └── README.md
│
├── terraform-worker/           # Docker image for Terraform execution
│   └── Dockerfile
│
├── docker-compose.yml          # Full local stack definition
├── .env.example                # Template — copy to .env and fill values
└── README.md
```

---

## 🚀 Quick Start (Local Dev)

### Prerequisites
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed and running
- An Azure subscription with a Service Principal (for real provisioning)
- Google Gemini API key (for AI parsing — free tier works)

### 1. Clone the repo
```bash
git clone https://github.com/ac265640/CloudForge.git
cd CloudForge
```

### 2. Configure environment
```bash
cp .env.example .env
# Edit .env and fill in your Azure credentials and API keys
```

### 3. Start the full stack
```bash
docker compose up -d
```

### 4. Open the portal
| Service | URL |
|---|---|
| **Portal** | http://localhost:3001 |
| **API Docs (Swagger)** | http://localhost:8001/docs |
| **Health Check** | http://localhost:8001/health |

---

## 🔧 Environment Variables

Copy `.env.example` to `.env` and fill in your values. **Never commit `.env` to git.**

| Variable | Required | Description |
|---|---|---|
| `DATABASE_URL` | ✅ | PostgreSQL connection string |
| `AZURE_TENANT_ID` | ✅ | Azure AD Tenant ID |
| `AZURE_CLIENT_ID` | ✅ | Service Principal App ID |
| `AZURE_CLIENT_SECRET` | ✅ | Service Principal Secret |
| `AZURE_SUBSCRIPTION_ID` | ✅ | Azure Subscription ID |
| `ARM_CLIENT_ID` | ✅ | Same as AZURE_CLIENT_ID (for Terraform) |
| `ARM_CLIENT_SECRET` | ✅ | Same as AZURE_CLIENT_SECRET (for Terraform) |
| `ARM_TENANT_ID` | ✅ | Same as AZURE_TENANT_ID (for Terraform) |
| `ARM_SUBSCRIPTION_ID` | ✅ | Same as AZURE_SUBSCRIPTION_ID (for Terraform) |
| `TERRAFORM_STATE_STORAGE_ACCOUNT` | ✅ | Azure Storage Account name for TF state |
| `TERRAFORM_STATE_ACCESS_KEY` | ✅ | Storage Account access key |
| `SERVICE_BUS_CONNECTION_STRING` | ⚠️ | Azure Service Bus (optional — falls back to local execution) |
| `GOOGLE_API_KEY` | ⚠️ | Gemini API key for AI parsing |
| `GITHUB_TOKEN` | ⚠️ | GitHub PAT for config repo sync |
| `TEAMS_WEBHOOK_URL` | ⚠️ | Teams webhook for approval notifications |
| `SECRET_KEY` | ✅ | Random secret for JWT signing |
| `BUDGET_TOTAL_CREDITS` | ✅ | Total Azure credit budget (default: 200) |

---

## 🧩 Terraform Modules

### Available Modules

| Module | Path | Description |
|---|---|---|
| `resource-group` | `terraform-modules/resource-group/` | Creates an Azure Resource Group with standard tags |
| `virtual-machine` | `terraform-modules/virtual-machine/` | Linux or Windows VM + NIC + optional data disk |
| `virtual-network` | `terraform-modules/virtual-network/` | VNet with a single configurable subnet |
| `storage-account` | `terraform-modules/storage-account/` | Azure Storage Account (Standard/Premium, LRS/GRS/ZRS) |
| `private-endpoint` | `terraform-modules/private-endpoint/` | Private Endpoint for secure resource access |

### PoC Workspace (Phase 1 deliverable)

The `terraform-modules/poc-vm/` directory is a **standalone workspace** you can run with just the Azure CLI credentials — no platform required:

```bash
cd terraform-modules/poc-vm

# Set credentials
export ARM_CLIENT_ID="..."
export ARM_CLIENT_SECRET="..."
export ARM_TENANT_ID="..."
export ARM_SUBSCRIPTION_ID="..."

terraform init
terraform plan
terraform apply -auto-approve   # Creates RG + VNet + NIC + VM
terraform destroy -auto-approve # Removes everything
```

> **Cost estimate:** `Standard_B1s` Linux VM ≈ $0.012/hr. Always destroy when done.

---

## 🌐 REST API — tfvars CRUD (Phase 2 deliverable)

All endpoints are testable at **http://localhost:8001/docs**

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/tfvars/{deployment_id}` | Read current tfvars as JSON + HCL preview |
| `PUT` | `/tfvars/{deployment_id}` | Full replace — overwrite all keys |
| `PATCH` | `/tfvars/{deployment_id}` | Partial update — merge individual keys |
| `DELETE` | `/tfvars/{deployment_id}/key/{key}` | Remove a single key |
| `POST` | `/tfvars/{deployment_id}/reset` | Restore original generated values |
| `GET` | `/tfvars/{deployment_id}/export` | Download raw `.tfvars` HCL file |

---

## 🛡️ Security Notes

- `.env` is gitignored — **never commit real credentials**
- Production deployments require admin approval via Teams
- Budget guardrails prevent runaway Azure spend
- Service Principal should have minimum required RBAC roles (Contributor on target subscription)
- All API endpoints require authentication (dev mode uses a seeded dev user)

---

## 🧪 Running Tests

```bash
# Backend tests (inside container)
docker exec infra-platform-backend python -m unittest discover -s app -p "test_*.py"

# Or locally with venv
cd backend
pip install -r requirements.txt
python -m pytest
```

---

## 🗺️ Roadmap

- [ ] Azure AD SSO (replace dev user bypass with real MSAL flow)
- [ ] Cost estimation before provisioning (Azure Pricing API integration)
- [ ] Multi-region support
- [ ] Slack notification integration
- [ ] GitOps mode — PRs for every infrastructure change
- [ ] RBAC — team-level resource visibility

---

## 👤 Author

**Amit Singh Chauhan**  
[GitHub @ac265640](https://github.com/ac265640)

---

<div align="center">

Built with ❤️ using FastAPI, React, Terraform & Azure

</div>
