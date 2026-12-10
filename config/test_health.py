"""Tests application health and database readiness endpoints to verify
the backend's infrastructure availability.
"""

from unittest.mock import patch

from django.db import OperationalError
from django.test import TestCase


class SystemTests(TestCase):

    def test_health(self):
        response = self.client.get("/api/v1/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_database_readiness(self):
        response = self.client.get("/api/v1/ready")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["database"],
            "connected",
        )

    @patch("config.api.connection.cursor")
    def test_database_unavailable(self, mock_cursor):
        mock_cursor.side_effect = OperationalError(
            "Simulated database failure"
        )

        response = self.client.get("/api/v1/ready")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json()["database"],
            "disconnected",
        )