"""Health, routing and request-format errors (TC-01 to TC-04)."""


def test_health_reports_build(client, app):
    """TC-01: the health check says which build is running, so a report can name it."""
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "build": app.build}


def test_unknown_route_is_json_404(client):
    """TC-02"""
    res = client.get("/api/nothing-here")
    assert res.status_code == 404
    assert res.headers["content-type"] == "application/json"
    assert res.json()["error"]["code"] == "not_found"


def test_wrong_method_is_405_with_allow_header(client):
    """TC-02"""
    res = client.delete("/api/orders")
    assert res.status_code == 405
    assert set(res.headers["allow"].split(", ")) == {"GET", "POST"}


def test_body_that_is_not_json_is_400(client):
    """TC-03"""
    res = client.post("/api/customers", content=b"{name: Ada",
                      headers={"Content-Type": "application/json"})
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "bad_json"


def test_json_array_body_is_400(client):
    """TC-03"""
    res = client.post("/api/customers", json=["Ada"])
    assert res.status_code == 400


def test_form_encoded_body_is_415(client):
    """TC-03"""
    res = client.post("/api/customers", data={"name": "Ada", "email": "a@example.com"})
    assert res.status_code == 415


def test_oversized_body_is_413(client):
    """TC-04"""
    res = client.post("/api/customers", json={"name": "A" * 70_000, "email": "a@example.com"})
    assert res.status_code == 413
