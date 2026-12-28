import pytest
from fastapi.testclient import TestClient

DEV = {"X-API-Key": "d"}
APP = {"X-API-Key": "a"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("API_KEYS", "d:asha:developer,a:ravi:approver")
    monkeypatch.setenv("EXECUTION_MODE", "simulate")
    from app.main import create_app
    return TestClient(create_app())


def body(**kw):
    return {"name": "web-app", "cloud": "aws", "region": "ap-south-1", "environment": "dev",
            "size": "small", "vm_count": 2, "owner": "asha",
            "ssh_public_key": "ssh-ed25519 AAAAC3Nza test@host", **kw}


def status(c, dep_id):
    return next(d for d in c.get("/api/deployments", headers=DEV).json() if d["id"] == dep_id)["status"]


@pytest.mark.parametrize("cloud,region", [("aws", "ap-south-1"), ("azure", "centralindia"),
                                          ("openstack", "RegionOne")])
def test_lifecycle(client, cloud, region):
    d = client.post("/api/deployments", json=body(cloud=cloud, region=region), headers=DEV).json()
    assert d["status"] == "ready"
    assert client.post(f"/api/deployments/{d['id']}/apply", headers=DEV).status_code == 202
    assert status(client, d["id"]) == "active"
    assert client.post(f"/api/deployments/{d['id']}/apply", headers=DEV).status_code == 409
    client.post(f"/api/deployments/{d['id']}/destroy", headers=DEV)
    assert status(client, d["id"]) == "destroyed"


def test_prod_needs_approval(client):
    d = client.post("/api/deployments", json=body(environment="prod"), headers=DEV).json()
    url = f"/api/deployments/{d['id']}"
    assert client.post(url + "/apply", headers=DEV).status_code == 409
    assert client.post(url + "/approve", headers=DEV).status_code == 403
    assert client.post(url + "/approve", headers=APP).status_code == 200
    assert client.post(url + "/apply", headers=DEV).status_code == 202
    assert client.post(url + "/destroy", headers=DEV).status_code == 403


def test_no_self_approval(client):
    d = client.post("/api/deployments", json=body(environment="prod"), headers=APP).json()
    assert client.post(f"/api/deployments/{d['id']}/approve", headers=APP).status_code == 403


@pytest.mark.parametrize("bad", [{"region": "mars-1"}, {"vm_count": 11},
                                 {"size": "large", "vm_count": 5}, {"name": "../x"}])
def test_guardrails(client, bad):
    assert client.post("/api/deployments", json=body(**bad), headers=DEV).status_code == 422


def test_auth(client):
    assert client.get("/api/deployments").status_code == 401


def test_terraform_failure_is_recorded(client, monkeypatch):
    monkeypatch.setenv("EXECUTION_MODE", "terraform")
    monkeypatch.setenv("TF_BIN", "no-such-binary")
    d = client.post("/api/deployments", json=body(), headers=DEV).json()
    client.post(f"/api/deployments/{d['id']}/apply", headers=DEV)
    assert status(client, d["id"]) == "failed"


def test_mode_switch_cannot_fake_a_destroy(client, monkeypatch):
    d = client.post("/api/deployments", json=body(), headers=DEV).json()
    client.post(f"/api/deployments/{d['id']}/apply", headers=DEV)
    monkeypatch.setenv("EXECUTION_MODE", "terraform")
    client.post(f"/api/deployments/{d['id']}/destroy", headers=DEV)
    assert status(client, d["id"]) == "failed"
