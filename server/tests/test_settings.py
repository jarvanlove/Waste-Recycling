from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.entities import SiteSettings

ADMIN = {"X-Admin-Token": "test-admin-token"}


def _site_count(db: Session) -> int:
    return db.scalar(select(func.count(SiteSettings.id)))


def test_site_get_public(client, db_connection):
    resp = client.get("/api/site")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    for key in ("name", "hours", "addr", "phone"):
        assert isinstance(body[key], str), f"{key} 应为字符串"


def test_site_put_requires_admin(client, db_connection):
    assert client.put("/api/site", json={
        "name": "x", "hours": "x", "addr": "x",
    }).status_code == 401


def test_site_put_roundtrip_idempotent(client, db_connection):
    mark = "验收站"
    payload = {"name": f"{mark}甲", "hours": "每天 9:00–18:00", "addr": "测试路 1 号", "phone": "13000000000"}
    resp = client.put("/api/site", headers=ADMIN, json=payload)
    assert resp.status_code == 200, resp.text

    resp = client.get("/api/site")
    body = resp.json()
    assert body["name"] == payload["name"]
    assert body["hours"] == payload["hours"]
    assert body["addr"] == payload["addr"]
    assert body["phone"] == payload["phone"]

    # 幂等：再 PUT 一次仍是单行
    resp = client.put("/api/site", headers=ADMIN, json={
        "name": f"{mark}乙", "hours": "每天 8:00–20:00", "addr": "测试路 2 号", "phone": "",
    })
    assert resp.status_code == 200, resp.text
    assert _site_count(db_connection) == 1
    assert client.get("/api/site").json()["name"] == f"{mark}乙"


def test_site_validation(client, db_connection):
    base = {"name": "站", "hours": "每天", "addr": "路"}
    assert client.put("/api/site", headers=ADMIN, json={**base, "name": ""}).status_code == 422
    assert client.put("/api/site", headers=ADMIN, json={**base, "name": " "}).status_code == 422
    assert client.put("/api/site", headers=ADMIN, json={**base, "name": "  \t "}).status_code == 422
    assert client.put("/api/site", headers=ADMIN, json={**base, "name": "超" * 21}).status_code == 422
    assert client.put("/api/site", headers=ADMIN, json={**base, "addr": "a\x00b"}).status_code == 422
