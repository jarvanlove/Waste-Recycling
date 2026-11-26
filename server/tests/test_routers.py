import pytest

ENDPOINTS = [
    ("GET", "/api/prices/today"),
    ("GET", "/api/orders"),
    ("POST", "/api/orders"),
    ("POST", "/api/settlements"),
]


@pytest.mark.parametrize("method,path", ENDPOINTS)
def test_stub_returns_501(client, method, path):
    resp = client.request(method, path)
    assert resp.status_code == 501
    assert resp.json() == {"detail": "not implemented"}
