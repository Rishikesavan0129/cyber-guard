import sqlite3
from fastapi.testclient import TestClient
from app.main import create_app
from tests.test_api import auth


def client(tmp_path):
    return TestClient(create_app(audit_path=str(tmp_path / "a.db")))


def mod(c, h, text):
    return c.post("/moderate", json={"text": text}, headers=h).json()


def test_flow_queue_review_stats(tmp_path):
    with client(tmp_path) as c:
        h = auth(c)
        ok, bad, esc = mod(c, h, "semma padam"), mod(c, h, "nee oru loosu"), mod(c, h, "i want to die")
        q = c.get("/queue", headers=h).json()
        assert [x["id"] for x in q] == [esc["id"], bad["id"]]           # escalations first, ALLOW never queued
        assert c.post(f"/review/{bad['id']}", json={"final_action": "REMOVE", "note": "abuse"}, headers=h).status_code == 200
        assert c.post(f"/review/{bad['id']}", json={"final_action": "ALLOW"}, headers=h).status_code == 409
        assert c.post(f"/review/{ok['id']}", json={"final_action": "ALLOW"}, headers=h).status_code == 400
        assert c.post("/review/999", json={"final_action": "ALLOW"}, headers=h).status_code == 404
        assert c.post(f"/review/{esc['id']}", json={"final_action": "DELETE"}, headers=h).status_code == 422
        s = c.get("/stats", headers=h).json()
        assert (s["total"], s["allowed"], s["flagged"], s["escalated"], s["reviewed"], s["pending"]) == (3, 1, 1, 1, 1, 1)
        row = next(r for r in c.get("/audit", headers=h).json() if r["id"] == bad["id"])
        assert row["final_action"] == "REMOVE" and row["actor"] == "tester" and row["note"] == "abuse"


def test_endpoints_need_auth(tmp_path):
    with client(tmp_path) as c:
        for m, p in [("get", "/queue"), ("get", "/audit"), ("get", "/stats"), ("get", "/audit/verify"), ("post", "/review/1")]:
            assert getattr(c, m)(p).status_code in (401, 403, 422), p


def test_original_text_never_stored(tmp_path):
    with client(tmp_path) as c:
        mod(c, auth(c), "loosu call 9876543210 or a@b.com")
    raw = (tmp_path / "a.db").read_bytes() + b"".join(p.read_bytes() for p in tmp_path.glob("a.db-*"))
    assert b"9876543210" not in raw and b"a@b.com" not in raw


def test_hash_chain_detects_tampering(tmp_path):
    with client(tmp_path) as c:
        h = auth(c); [mod(c, h, t) for t in ("semma padam", "nee oru loosu", "mokka fellow")]
        assert c.get("/audit/verify", headers=h).json()["ok"] is True
        db = sqlite3.connect(tmp_path / "a.db"); db.execute("UPDATE events SET action='ALLOW' WHERE id=2"); db.commit(); db.close()
        v = c.get("/audit/verify", headers=h).json()
        assert v["ok"] is False and v["first_bad_id"] == 2


def test_console_served_with_csp(tmp_path):
    with client(tmp_path) as c:
        r = c.get("/")
        assert r.status_code == 200 and "CyberGuard" in r.text and "default-src 'self'" in r.headers["content-security-policy"]
        assert c.get("/static/app.js").status_code == 200
