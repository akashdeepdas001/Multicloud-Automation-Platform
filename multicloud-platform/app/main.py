"""REST API and dashboard."""
import hmac
import os
import uuid
from pathlib import Path
from typing import Literal

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import engine
from .catalog import POLICY, REGIONS, SIZES
from .store import Store


class Request(BaseModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9-]{2,20}$")
    cloud: Literal["aws", "azure", "openstack"]
    region: str
    environment: Literal["dev", "staging", "prod"]
    size: Literal["small", "medium", "large"]
    vm_count: int = Field(ge=1, le=50)
    owner: str = Field(pattern=r"^[A-Za-z0-9_.-]{2,40}$")
    network_cidr: str = Field("10.20.0.0/16", pattern=r"^10\.\d{1,3}\.0\.0/16$")
    ssh_public_key: str = Field(pattern=r"^ssh-(rsa|ed25519) [A-Za-z0-9+/=]+( [\w@.-]+)?$")


def load_users() -> dict:
    """API_KEYS='key:name:role,...' with role = developer | approver."""
    raw = os.getenv("API_KEYS", "")
    users = {}
    for item in filter(None, raw.split(",")):
        key, name, role = item.strip().split(":")
        users[key] = (name, role)
    return users


def create_app() -> FastAPI:
    data = Path(os.getenv("DATA_DIR", "data")).resolve()
    store = Store(data / "platform.db")
    users = load_users()
    if not users:
        raise RuntimeError("Set API_KEYS, e.g. API_KEYS='devkey:asha:developer,appkey:ravi:approver'")
    app = FastAPI(title="Multi-Cloud Automation Platform")

    def auth(x_api_key: str = Header("")):
        for key, user in users.items():
            if hmac.compare_digest(key.encode(), x_api_key.encode()):
                return user
        raise HTTPException(401, "invalid API key")

    def find(dep_id):
        dep = store.get(dep_id)
        if not dep:
            raise HTTPException(404, "deployment not found")
        return dep

    def run(dep_id: str, action: str):
        dep = store.get(dep_id)
        try:
            if dep["spec"]["mode"] != engine.mode():
                # Stops a simulated destroy from hiding real, still-running resources.
                raise RuntimeError(f"created in {dep['spec']['mode']} mode; switch back to it")
            work = engine.prepare(dep_id, dep["spec"], data)
            if action == "apply":
                log = engine.plan(work, dep["spec"]) + "\n" + engine.apply(work)
                status = "active"
            else:
                log, status = engine.destroy(work), "destroyed"
        except Exception as e:  # any failure must leave a visible, retryable state
            log, status = str(e), "failed"
        store.update(dep_id, status=status, log=log)
        store.record("system", status, dep_id)

    @app.get("/")
    def home():
        return FileResponse(Path(__file__).parent / "static" / "index.html")

    @app.get("/health")
    def health():
        return {"status": "ok", "mode": engine.mode()}

    @app.get("/api/catalog")
    def catalog(user=Depends(auth)):
        return {"sizes": SIZES, "regions": REGIONS, "policy": POLICY}

    @app.post("/api/deployments", status_code=201)
    def create(req: Request, user=Depends(auth)):
        spec = {**req.model_dump(), "mode": engine.mode()}
        errors = engine.check_policy(spec)
        if errors:
            raise HTTPException(422, errors)
        dep_id = uuid.uuid4().hex[:10]
        needs = POLICY["environments"][req.environment]["approval"]
        store.add(dep_id, spec, "pending_approval" if needs else "ready",
                  engine.estimate(spec), user[0])
        store.record(user[0], "requested", dep_id)
        return store.get(dep_id)

    @app.get("/api/deployments")
    def list_all(user=Depends(auth)):
        return store.list()

    @app.post("/api/deployments/{dep_id}/approve")
    def approve(dep_id: str, user=Depends(auth)):
        dep = find(dep_id)
        if user[1] != "approver":
            raise HTTPException(403, "approver role required")
        if user[0] == dep["requested_by"]:
            raise HTTPException(403, "you cannot approve your own request")
        if not store.transition(dep_id, ("pending_approval",), "ready"):
            raise HTTPException(409, "not waiting for approval")
        store.update(dep_id, approved_by=user[0])
        store.record(user[0], "approved", dep_id)
        return store.get(dep_id)

    def start(dep_id, user, action, allowed, busy, tasks):
        dep = find(dep_id)
        if user[1] != "approver" and user[0] != dep["requested_by"]:
            raise HTTPException(403, "not your deployment")
        if not store.transition(dep_id, allowed, busy):
            raise HTTPException(409, f"cannot {action} while status is {dep['status']}")
        store.record(user[0], action, dep_id)
        tasks.add_task(run, dep_id, action)
        return store.get(dep_id)

    @app.post("/api/deployments/{dep_id}/apply", status_code=202)
    def apply(dep_id: str, tasks: BackgroundTasks, user=Depends(auth)):
        # Unapproved prod stays pending_approval, so it can never match these states.
        return start(dep_id, user, "apply", ("ready", "failed"), "applying", tasks)

    @app.post("/api/deployments/{dep_id}/destroy", status_code=202)
    def destroy(dep_id: str, tasks: BackgroundTasks, user=Depends(auth)):
        dep = find(dep_id)
        if dep["spec"]["environment"] == "prod" and user[1] != "approver":
            raise HTTPException(403, "only an approver can destroy prod")
        return start(dep_id, user, "destroy", ("active", "failed"), "destroying", tasks)

    @app.get("/api/audit")
    def audit(user=Depends(auth)):
        return store.audit()

    return app
