from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_quick_health():
    response = client.get("/api/health/quick")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ready"
    assert "NS is running" in data["message"]


def test_status_labels():
    response = client.get("/api/health/status-labels")
    assert response.status_code == 200
    data = response.json()
    assert "labels" in data
    assert "tones" in data
    assert isinstance(data["labels"], dict)
    assert isinstance(data["tones"], dict)
