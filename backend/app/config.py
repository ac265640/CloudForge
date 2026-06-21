import os
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    # Database
    database_url: str = Field(..., env="DATABASE_URL")

    # Azure AD Auth
    azure_tenant_id: str = Field(default="", env="AZURE_TENANT_ID")
    azure_client_id: str = Field(default="", env="AZURE_CLIENT_ID")
    azure_client_secret: str = Field(default="", env="AZURE_CLIENT_SECRET")
    azure_subscription_id: str = Field(default="", env="AZURE_SUBSCRIPTION_ID")

    # Azure Service Bus
    service_bus_connection_string: str = Field(default="", env="SERVICE_BUS_CONNECTION_STRING")
    service_bus_queue_name: str = Field(default="deployments", env="SERVICE_BUS_QUEUE_NAME")

    # Azure Blob (Terraform state)
    terraform_state_storage_account: str = Field(default="", env="TERRAFORM_STATE_STORAGE_ACCOUNT")
    terraform_state_container: str = Field(default="tfstate", env="TERRAFORM_STATE_CONTAINER")
    terraform_state_access_key: str = Field(default="", env="TERRAFORM_STATE_ACCESS_KEY")

    # GitHub
    github_token: str = Field(default="", env="GITHUB_TOKEN")
    github_org: str = Field(default="", env="GITHUB_ORG")
    github_repo: str = Field(default="infra-platform-configs", env="GITHUB_REPO")

    # Anthropic Claude API
    anthropic_api_key: str = Field(default="", env="ANTHROPIC_API_KEY")

    # Google Gemini API Keys
    google_api_key: str = Field(default="", env="GOOGLE_API_KEY")
    google_api_key_secondary: str = Field(default="", env="GOOGLE_API_KEY_SECONDARY")

    # Azure Service Principal (for Terraform)
    arm_client_id: str = Field(default="", env="ARM_CLIENT_ID")
    arm_client_secret: str = Field(default="", env="ARM_CLIENT_SECRET")
    arm_tenant_id: str = Field(default="", env="ARM_TENANT_ID")
    arm_subscription_id: str = Field(default="", env="ARM_SUBSCRIPTION_ID")

    # Teams Notifications
    teams_webhook_url: str = Field(default="", env="TEAMS_WEBHOOK_URL")

    # App settings
    environment: str = Field(default="development", env="ENVIRONMENT")
    secret_key: str = Field(default="change-me-in-production", env="SECRET_KEY")
    approval_base_url: str = Field(default="http://localhost:8000", env="APPROVAL_BASE_URL")
    admin_emails: str = Field(default="amitsinghchauhan1oa@gmail.com", env="ADMIN_EMAILS")

    # Budget guardrails
    budget_warning_threshold: float = Field(default=150.0, env="BUDGET_WARNING_THRESHOLD")
    budget_critical_threshold: float = Field(default=180.0, env="BUDGET_CRITICAL_THRESHOLD")
    budget_total_credits: float = Field(default=200.0, env="BUDGET_TOTAL_CREDITS")

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


settings = Settings()
