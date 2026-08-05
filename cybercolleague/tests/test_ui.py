"""Tests for Web UI."""

import pytest
from fastapi.testclient import TestClient

from cybercolleague.ui.main import app


class TestWebUI:
    """Test web UI endpoints."""

    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)

    def test_health(self, client):
        """Test health endpoint."""
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    def test_dashboard(self, client):
        """Test dashboard loads."""
        resp = client.get("/")
        assert resp.status_code == 200
        assert "CyberColleague" in resp.text

    def test_create_meeting(self, client):
        """Test meeting creation."""
        resp = client.post("/api/meetings", json={"url": "https://zoom.us/test", "platform": "zoom"})
        assert resp.status_code == 200
        data = resp.json()
        assert "id" in data
        assert data["status"] == "joined"

    def test_list_meetings(self, client):
        """Test listing meetings."""
        client.post(
            "/api/meetings",
            json={"url": "https://zoom.us/test", "platform": "zoom"},
        )
        resp = client.get("/api/meetings")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["meetings"]) >= 1

    def test_chat(self, client):
        """Test chat endpoint."""
        resp = client.post("/api/chat", json={"message": "你好"})
        assert resp.status_code == 200
        data = resp.json()
        assert "response" in data
        assert len(data["response"]) > 0
