import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import String, DateTime, Text, JSON, Float, ForeignKey, Boolean, func
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class Deployment(Base):
    """
    Represents a single Terraform deployment lifecycle — from generation through
    apply/destroy. One InfraRequest produces exactly one Deployment record.
    """
    __tablename__ = "deployments"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    # Foreign key back to the originating request
    request_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("requests.id"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)

    # Human-readable name for display
    project_name: Mapped[str] = mapped_column(String(100), nullable=False)
    environment: Mapped[str] = mapped_column(String(20), nullable=False)
    region: Mapped[str] = mapped_column(String(50), nullable=False)
    resource_group_name: Mapped[str] = mapped_column(String(90), nullable=False)

    # Deployment lifecycle status
    # pending → approved → running → success | failed | destroyed
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)

    # GitHub PR / branch tracking
    github_branch: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    github_pr_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Approval workflow
    approval_token: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, unique=True)
    approved_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    rejected_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Full Terraform log output (appended in real time)
    terraform_logs: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Terraform output JSON (populated after successful apply)
    terraform_output: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    # AI-generated plain English receipt
    plain_english_receipt: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # List of provisioned Azure resource IDs (for display on detail page)
    provisioned_resources: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    # Terraform variable values — stored as JSON for CRUD API access
    # `tfvars` = original generated values (read-only reference)
    # `tfvars_override` = mutable copy modified via the /tfvars CRUD API
    tfvars: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    tfvars_override: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    # Auto-destroy scheduling
    expiry_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    expiry_warning_sent: Mapped[bool] = mapped_column(Boolean, default=False)

    # Drift detection
    drift_detected: Mapped[bool] = mapped_column(Boolean, default=False)
    last_drift_check: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Estimated per-day cost in USD (calculated from resource config at creation time)
    estimated_daily_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)

    # Retry tracking
    attempt_count: Mapped[int] = mapped_column(default=0)
    max_attempts: Mapped[int] = mapped_column(default=3)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )
    deployed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    destroyed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    def __repr__(self) -> str:
        return (
            f"<Deployment id={self.id} project={self.project_name} "
            f"env={self.environment} status={self.status}>"
        )
