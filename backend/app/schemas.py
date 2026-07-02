"""
Pydantic schemas for all API request/response models.
These are separate from SQLAlchemy ORM models — they handle
validation, serialisation, and API documentation.
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator
import re


# ── Sub-config schemas ────────────────────────────────────────────────────────

class VirtualMachineConfig(BaseModel):
    os_type: str = Field(default="Linux", description="Linux or Windows")
    size: str = Field(default="Standard_B2ms", description="Azure VM SKU")
    admin_username: str = Field(default="azureuser", min_length=1, max_length=32)
    vm_name: Optional[str] = Field(default=None, description="Custom VM resource name")


class StorageAccountConfig(BaseModel):
    account_tier: str = Field(default="Standard", description="Standard or Premium")
    replication_type: str = Field(default="LRS", description="LRS, GRS, ZRS")
    storage_account_name: Optional[str] = Field(default=None, description="Custom Storage Account name")


class VirtualNetworkConfig(BaseModel):
    address_space: str = Field(default="10.0.0.0/16")
    subnet_name: str = Field(default="default")
    subnet_prefix: str = Field(default="10.0.1.0/24")
    vnet_name: Optional[str] = Field(default=None, description="Custom Virtual Network name")


class PrivateEndpointConfig(BaseModel):
    target_resource: str = Field(description="Which resource to connect: storage | sql")
    subresource_names: list[str] = Field(default=["blob"])
    private_endpoint_name: Optional[str] = Field(default=None, description="Custom Private Endpoint name")



# ── Request schemas ───────────────────────────────────────────────────────────

class CreateRequestSchema(BaseModel):
    project_name: str = Field(min_length=2, max_length=50)
    environment: str = Field(description="dev, staging, or prod")
    region: str = Field(description="Azure region slug e.g. centralindia")
    resource_group_name: str = Field(min_length=2, max_length=90)

    # Resource toggles — None means not requested
    virtual_machine_config: Optional[VirtualMachineConfig] = None
    storage_account_config: Optional[StorageAccountConfig] = None
    virtual_network_config: Optional[VirtualNetworkConfig] = None
    private_endpoint_config: Optional[PrivateEndpointConfig] = None

    expiry_date: Optional[datetime] = None
    notes: Optional[str] = Field(default=None, max_length=1000)
    natural_language_input: Optional[str] = None
    existing_resources: Optional[dict] = Field(default=None, description="Reused resource references")

    # Hardcoded for Phase 2 — replaced by JWT user context in Phase 5
    user_id: str = Field(default="dev-user-001")

    @field_validator("project_name")
    @classmethod
    def validate_project_name(cls, v: str) -> str:
        """Only lowercase letters, numbers, hyphens."""
        if not re.match(r"^[a-z0-9-]+$", v):
            raise ValueError(
                "Project name must contain only lowercase letters, numbers, and hyphens"
            )
        return v

    @field_validator("environment")
    @classmethod
    def validate_environment(cls, v: str) -> str:
        if v not in ("dev", "staging", "prod"):
            raise ValueError("Environment must be dev, staging, or prod")
        return v

    @field_validator("resource_group_name")
    @classmethod
    def validate_rg_name(cls, v: str) -> str:
        """Azure resource group names: alphanumeric, underscores, hyphens, parens, periods."""
        if not re.match(r"^[a-zA-Z0-9_\-\(\)\.]+$", v):
            raise ValueError("Invalid resource group name")
        return v


class RequestResponseSchema(BaseModel):
    id: str
    project_name: str
    environment: str
    region: str
    resource_group_name: str
    status: str
    created_at: datetime
    natural_language_input: Optional[str] = None
    expiry_date: Optional[datetime] = None
    notes: Optional[str] = None

    model_config = {"from_attributes": True}


# ── Natural language ──────────────────────────────────────────────────────────

class ParseNaturalLanguageRequest(BaseModel):
    text: str = Field(min_length=5, max_length=2000)


class ParseNaturalLanguageResponse(BaseModel):
    parsed: dict
    confidence: str = "high"
    fallback: bool = False  # True if Claude was unavailable


# ── Deployment schemas (placeholder — expanded in Phase 3) ────────────────────

class DeploymentStatusSchema(BaseModel):
    id: str
    status: str
    project_name: str
    environment: str
    created_at: datetime
    deployed_at: Optional[datetime] = None
    estimated_daily_cost_usd: float = 0.0

    model_config = {"from_attributes": True}
