import unittest
from unittest.mock import patch, MagicMock
import asyncio

from app.config import settings
from app.services.ai_service import parse_natural_language, generate_receipt, _fallback_parse


class MockResponse:
    def __init__(self, json_data, status_code=200):
        self.json_data = json_data
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise Exception("HTTP Error")

    def json(self):
        return self.json_data


class TestAIService(unittest.TestCase):
    def setUp(self):
        self.loop = asyncio.get_event_loop()

    @patch("httpx.AsyncClient.post")
    def test_gemini_parse_success_primary(self, mock_post):
        """Verify successful parsing using mock Google primary API key."""
        original_primary = settings.google_api_key
        original_secondary = settings.google_api_key_secondary
        
        settings.google_api_key = "mock-primary-key"
        settings.google_api_key_secondary = ""

        mock_json_response = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": '{"project_name": "data-pipeline", "environment": "dev", "region": "centralindia", "resource_group_name": "data-pipeline-dev-rg", "virtual_machine": {"enabled": true, "os_type": "Linux", "size": "Standard_B2s", "admin_username": "azureuser"}, "storage_account": {"enabled": true, "account_tier": "Standard", "replication_type": "LRS"}, "virtual_network": {"enabled": true, "address_space": "10.0.0.0/16", "subnet_name": "default", "subnet_prefix": "10.0.1.0/24"}, "private_endpoint": {"enabled": false}, "notes": "test notes", "expiry_days": 7}'
                            }
                        ]
                    }
                }
            ]
        }
        
        mock_post.return_value = MockResponse(mock_json_response, 200)

        try:
            result = self.loop.run_until_complete(
                parse_natural_language("I need a Linux VM in Central India for data-pipeline")
            )
            
            self.assertEqual(result["project_name"], "data-pipeline")
            self.assertEqual(result["environment"], "dev")
            self.assertFalse(result["_fallback"])
        finally:
            settings.google_api_key = original_primary
            settings.google_api_key_secondary = original_secondary

    @patch("httpx.AsyncClient.post")
    def test_gemini_failover_to_secondary(self, mock_post):
        """Verify automatic recovery using secondary Google key if primary fails."""
        original_primary = settings.google_api_key
        original_secondary = settings.google_api_key_secondary
        
        settings.google_api_key = "mock-primary-key"
        settings.google_api_key_secondary = "mock-secondary-key"

        mock_json_response = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": '{"project_name": "failover-project", "environment": "staging", "region": "centralindia", "resource_group_name": "failover-rg"}'
                            }
                        ]
                    }
                }
            ]
        }
        
        # First call (primary) raises exception, second call (secondary) succeeds
        mock_post.side_effect = [
            Exception("Primary Key Blocked"),
            MockResponse(mock_json_response, 200)
        ]

        try:
            result = self.loop.run_until_complete(
                parse_natural_language("I need a staging project")
            )
            
            self.assertEqual(result["project_name"], "failover-project")
            self.assertEqual(result["environment"], "staging")
            self.assertFalse(result["_fallback"])
            self.assertEqual(mock_post.call_count, 2)
        finally:
            settings.google_api_key = original_primary
            settings.google_api_key_secondary = original_secondary

    @patch("httpx.AsyncClient.post")
    def test_gemini_parse_graceful_degrade(self, mock_post):
        """Verify fallback to skeleton details if both Gemini API keys throw exceptions."""
        original_primary = settings.google_api_key
        original_secondary = settings.google_api_key_secondary
        original_claude_key = settings.anthropic_api_key
        
        settings.google_api_key = "mock-primary-key"
        settings.google_api_key_secondary = "mock-secondary-key"
        settings.anthropic_api_key = ""

        # Simulate failures on all keys
        mock_post.side_effect = Exception("API Key Refused")

        try:
            result = self.loop.run_until_complete(
                parse_natural_language("I need a VM")
            )
            
            self.assertTrue(result["_fallback"])
            self.assertEqual(result["environment"], "dev")
        finally:
            settings.google_api_key = original_primary
            settings.google_api_key_secondary = original_secondary
            settings.anthropic_api_key = original_claude_key


if __name__ == "__main__":
    unittest.main()
