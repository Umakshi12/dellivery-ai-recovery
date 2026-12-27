from fastapi.testclient import TestClient
from app.main import app

def test_health():
    response=TestClient(app).get("/health")
    assert response.status_code==200
    assert response.json()["status"]=="ok"

def test_required_eval_hook_shapes():
    client=TestClient(app)
    start=client.post("/api/eval/conversations",json={"awb":"DLV-DEMO-001","tms_api_key":"demo"})
    assert start.status_code==200
    data=start.json()
    assert data["conversation_id"]
    assert isinstance(data["messages"],list)
    response=client.post(f"/api/eval/conversations/{data['conversation_id']}/messages",json={"text":"I was travelling. Deliver tomorrow afternoon"})
    assert response.status_code==200
    assert isinstance(response.json()["messages"],list)


def test_operator_api_requires_auth(monkeypatch):
    monkeypatch.setenv("OPS_USERNAME", "pilot-operator")
    monkeypatch.setenv("OPS_PASSWORD", "test-only-strong-password")
    client = TestClient(app)
    assert client.get("/api/ops/metrics").status_code == 401
    assert client.get("/").status_code == 401


def test_operator_api_accepts_valid_basic_auth(monkeypatch):
    monkeypatch.setenv("OPS_USERNAME", "pilot-operator")
    monkeypatch.setenv("OPS_PASSWORD", "test-only-strong-password")
    client = TestClient(app)
    response = client.get("/api/ops/metrics", auth=("pilot-operator", "test-only-strong-password"))
    assert response.status_code == 200


def test_operator_api_fails_closed_without_credentials(monkeypatch):
    monkeypatch.delenv("OPS_USERNAME", raising=False)
    monkeypatch.delenv("OPS_PASSWORD", raising=False)
    response = TestClient(app).get("/api/ops/metrics")
    assert response.status_code == 503
