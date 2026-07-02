import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import String, DateTime, Text, JSON, Float, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class InfraRequest(Base):
    """
    Represents a user's request for Azure infrastructure.
    This is the raw form data before it is processed into a Deployment.
    """
    __tablename__ = "requests"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    # The user who submitted the request
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)

    # Core request metadata
    project_name: Mapped[str] = mapped_column(String(100), nullable=False)
    environment: Mapped[str] = mapped_column(String(20), nullable=False)  # dev / staging / prod
    region: Mapped[str] = mapped_column(String(50), nullable=False)
    resource_group_name: Mapped[str] = mapped_column(String(90), nullable=False)

    # Resource toggles — stored as JSON blobs for flexibility
    # Each is None if the resource was not requested, or a dict of config values
    virtual_machine_config: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    storage_account_config: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    virtual_network_config: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    private_endpoint_config: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    # Auto-destroy scheduling
    expiry_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Free-form description / notes
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Natural language original input (before AI parsed it into form fields)
    natural_language_input: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Reused resource references
    existing_resources: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    # Status: draft / submitted / processing / completed / failed
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    def __repr__(self) -> str:
        return (
            f"<InfraRequest id={self.id} project={self.project_name} "
            f"env={self.environment} status={self.status}>"
        )
