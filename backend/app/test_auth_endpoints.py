import unittest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.config import settings
from app.database import Base, get_db
from app.models.user import User

# In-memory SQLite for testing
SQLALCHEMY_DATABASE_URL = "sqlite:///./test_auth.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


class TestAuthEndpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Base.metadata.create_all(bind=engine)
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        Base.metadata.drop_all(bind=engine)

    def setUp(self):
        # Seed test db
        db = TestingSessionLocal()
        db.query(User).delete()
        
        # Add test user
        self.dev_user = User(
            id="dev-user-001",
            azure_oid="dev-oid-001",
            email="dev@infraplatform.local",
            display_name="Dev User",
            role="admin",
        )
        db.add(self.dev_user)
        db.commit()
        db.close()

    def test_offline_mode_no_credentials(self):
        """When settings.azure_tenant_id is empty, it returns the dev user without headers."""
        original_tenant = settings.azure_tenant_id
        original_client = settings.azure_client_id
        
        try:
            settings.azure_tenant_id = ""
            settings.azure_client_id = ""
            
            response = self.client.get("/auth/me")
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["id"], "dev-user-001")
            self.assertEqual(data["email"], "dev@infraplatform.local")
        finally:
            settings.azure_tenant_id = original_tenant
            settings.azure_client_id = original_client

    def test_online_mode_requires_credentials(self):
        """When settings.azure_tenant_id is set, requests without credentials must raise 401."""
        original_tenant = settings.azure_tenant_id
        original_client = settings.azure_client_id
        
        try:
            settings.azure_tenant_id = "test-tenant-id"
            settings.azure_client_id = "test-client-id"
            
            response = self.client.get("/auth/me")
            self.assertEqual(response.status_code, 401)
            self.assertIn("Authentication credentials were not provided", response.json()["detail"])
        finally:
            settings.azure_tenant_id = original_tenant
            settings.azure_client_id = original_client

    def test_online_mode_accepts_mock_token_in_dev(self):
        """When environment is development, 'mock-dev-token' is allowed and returns dev user."""
        original_tenant = settings.azure_tenant_id
        original_client = settings.azure_client_id
        original_env = settings.environment
        
        try:
            settings.azure_tenant_id = "test-tenant-id"
            settings.azure_client_id = "test-client-id"
            settings.environment = "development"
            
            response = self.client.get(
                "/auth/me",
                headers={"Authorization": "Bearer mock-dev-token"}
            )
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["id"], "dev-user-001")
        finally:
            settings.azure_tenant_id = original_tenant
            settings.azure_client_id = original_client
            settings.environment = original_env

    def test_online_mode_rejects_mock_token_in_prod(self):
        """When environment is production, 'mock-dev-token' is strictly rejected."""
        original_tenant = settings.azure_tenant_id
        original_client = settings.azure_client_id
        original_env = settings.environment
        
        try:
            settings.azure_tenant_id = "test-tenant-id"
            settings.azure_client_id = "test-client-id"
            settings.environment = "production"
            
            response = self.client.get(
                "/auth/me",
                headers={"Authorization": "Bearer mock-dev-token"}
            )
            self.assertEqual(response.status_code, 401)
            self.assertIn("Mock credentials are not allowed in production", response.json()["detail"])
        finally:
            settings.azure_tenant_id = original_tenant
            settings.azure_client_id = original_client
            settings.environment = original_env


if __name__ == "__main__":
    unittest.main()
