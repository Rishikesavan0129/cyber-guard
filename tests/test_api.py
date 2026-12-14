from fastapi.testclient import TestClient

from app.main import create_app


def auth(client):
    r = client.post("/token", json={"username": "tester", "password": "tester-pass"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_health_and_auth():
    with TestClient(create_app()) as c:
        assert c.get("/health").status_code == 200
        assert c.post("/moderate", json={"text": "hi"}).status_code == 401
        assert c.post("/moderate", json={"text": "hi"}, headers={"Authorization": "Bearer x.y.z"}).status_code == 401
        assert c.post("/token", json={"username": "tester", "password": "wrong"}).status_code == 401


def test_pipeline_redacts_before_classifying():
    with TestClient(create_app()) as c:
        r = c.post("/moderate", json={"text": "nee oru loosu call 9876543210", "source": "twitter"}, headers=auth(c))
        d = r.json()
        assert r.status_code == 200
        assert "9876543210" not in d["clean_text"] and d["pii_types"] == ["PHONE"]
        assert d["action"] == "FLAG_FOR_REVIEW"


def test_safe_and_escalation():
    with TestClient(create_app()) as c:
        h = auth(c)
        assert c.post("/moderate", json={"text": "semma padam"}, headers=h).json()["action"] == "ALLOW"
        assert c.post("/moderate", json={"text": "i want to die"}, headers=h).json()["action"] == "ESCALATE_TO_HUMAN"


def test_input_validation():
    with TestClient(create_app()) as c:
        h = auth(c)
        assert c.post("/moderate", json={"text": "a" * 5000}, headers=h).status_code == 422
        assert c.post("/moderate", json={"text": "hi", "source": "bogus"}, headers=h).status_code == 422


def test_rate_limit():
    with TestClient(create_app("5/minute")) as c:
        h = auth(c)
        codes = [c.post("/moderate", json={"text": "hello"}, headers=h).status_code for _ in range(8)]
        assert codes.count(200) == 5 and codes.count(429) == 3


def test_stage_trace_has_no_original_text():
    with TestClient(create_app()) as c:
        d = c.post("/moderate", json={"text": "mail me a@b.com"}, headers=auth(c)).json()
        assert [s["stage"] for s in d["stages"]] == ["redact", "escalate", "normalize", "classify", "decide"]
        assert "a@b.com" not in str(d)
