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
