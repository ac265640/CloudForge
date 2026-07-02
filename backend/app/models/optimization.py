"""
SQLAlchemy models for all new optimization / intelligence features.
Tables:
  - optimization_assessments
  - reuse_suggestions
  - cleanup_recommendations
  - migration_suggestions
  - resource_name_registry

All use UUID primary keys and reference the existing requests / deployments tables.
"""
import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import String, DateTime, Text, JSON, Float, ForeignKey, Boolean, Integer, func
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class OptimizationAssessment(Base):
    """Tracks provisioning assessment Q&A results for each request."""
    __tablename__ = "optimization_assessments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    request_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("requests.id"), nullable=True, index=True)
    # stage: 'provisioning' | 'reuse' | 'cleanup' | 'migration'
    stage: Mapped[str] = mapped_column(String(20), nullable=False)
    recommendations: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    accepted: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    estimated_saving: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    def __repr__(self) -> str:
        return f"<OptimizationAssessment id={self.id} stage={self.stage}>"


class ReuseSuggestion(Base):
    """Stores suggestions to reuse existing Azure resources instead of creating new ones."""
    __tablename__ = "reuse_suggestions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    request_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("requests.id"), nullable=True, index=True)
    existing_resource_id: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)   # Azure resource ID
    existing_resource_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    resource_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    suggestion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    accepted: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    saving: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    def __repr__(self) -> str:
        return f"<ReuseSuggestion id={self.id} resource={self.existing_resource_name}>"


class CleanupRecommendation(Base):
    """Idle/unused Azure resources that should be deleted to save money."""
    __tablename__ = "cleanup_recommendations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    azure_resource_id: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    resource_name: Mapped[str] = mapped_column(String(200), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(100), nullable=False)
    # reason: 'idle' | 'unattached' | 'unused'
    reason: Mapped[str] = mapped_column(String(100), nullable=False)
    idle_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    cpu_avg_percent: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    estimated_monthly_waste: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    # status: 'pending' | 'actioned' | 'dismissed'
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    resource_group: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    subscription_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    def __repr__(self) -> str:
        return f"<CleanupRecommendation id={self.id} resource={self.resource_name} reason={self.reason}>"


class MigrationSuggestion(Base):
    """Proactive migration suggestions for running deployments."""
    __tablename__ = "migration_suggestions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    deployment_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("deployments.id"), nullable=True, index=True)
    current_resource: Mapped[str] = mapped_column(String(200), nullable=False)
    current_cost_monthly: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    suggested_resource: Mapped[str] = mapped_column(String(200), nullable=False)
    suggested_cost_monthly: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # effort_level: 'low' | 'medium' | 'high'
    effort_level: Mapped[str] = mapped_column(String(10), nullable=False, default="low")
    estimated_monthly_saving: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    migration_steps: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    # status: 'pending' | 'actioned' | 'dismissed'
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    def __repr__(self) -> str:
        return f"<MigrationSuggestion id={self.id} current={self.current_resource}>"


class ResourceNameRegistry(Base):
    """
    Registry of all generated resource names.
    Used to detect collisions during auto-naming and
    to audit which names came from auto-generation vs user input.
    """
    __tablename__ = "resource_name_registry"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    request_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("requests.id"), nullable=True, index=True)
    resource_type: Mapped[str] = mapped_column(String(100), nullable=False)
    generated_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    user_provided_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    # final_name = user_provided_name if given, else generated_name
    final_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    def __repr__(self) -> str:
        return f"<ResourceNameRegistry resource_type={self.resource_type} final_name={self.final_name}>"
