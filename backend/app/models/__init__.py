"""
Package init — importing all models here ensures SQLAlchemy discovers them
when create_all() is called from main.py.
"""
from app.models.user import User  # noqa: F401
from app.models.request import InfraRequest  # noqa: F401
from app.models.deployment import Deployment  # noqa: F401

__all__ = ["User", "InfraRequest", "Deployment"]
