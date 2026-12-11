import os, tempfile, secrets
from pathlib import Path
os.environ["FMCS_DB_PATH"]=str(Path(tempfile.mkdtemp())/"test.sqlite3")
os.environ["FMCS_MASTER_KEY"]="MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="
os.environ["FMCS_SESSION_SECRET"]="test-secret-for-unit-tests-only"
from fastapi.testclient import TestClient
from fmcs.api import app
c=TestClient(app)

def register(email):
    r=c.post("/api/register",json={"email":email,"password":"Correct-Horse-Battery-77","workspace":"test"})
    assert r.status_code==200, r.text
    return {"Authorization":"Bearer "+r.json()["access_token"]}

def test_registration_auth_and_tenant_isolation():
    a=register("a@example.test"); b=register("b@example.test")
    p=c.post("/api/projects",headers=a,json={"name":"private"}).json()
    assert c.get("/api/projects",headers=b).json()==[]
    assert c.get("/api/memories",headers=b).json()==[]
    assert c.get("/api/projects",headers=a).json()[0]["id"]==p["id"]

def test_encrypted_memory_and_version():
    h=register("c@example.test")
    p=c.post("/api/projects",headers=h,json={"name":"p"}).json()
    m=c.post("/api/memories",headers=h,json={"project_id":p["id"],"title":"secret title","content":"private body","layer":"semantic","confidence":"SUPPORTED"})
    assert m.status_code==200, m.text
    assert m.json()["content"]=="[encrypted]"
    assert "private body" not in Path(os.environ["FMCS_DB_PATH"]).read_bytes().decode("latin1")
    assert c.get("/api/memories/"+m.json()["id"],headers=h).json()["content"]=="private body"
    u=c.patch("/api/memories/"+m.json()["id"],headers=h,json={"content":"updated private body"})
    assert u.json()["version"]==2

def test_extraction_requires_review():
    h=register("d@example.test")
    r=c.post("/api/intelligence/extract",headers=h,json={"text":"The project requires a weekly continuity review. The system should preserve source provenance."})
    assert r.status_code==200
    assert r.json()["automatic_persistence"] is False
    assert all(x["approval_required"] for x in r.json()["candidates"])

def test_handoff_and_tamper_detection():
    h=register("e@example.test")
    p=c.post("/api/projects",headers=h,json={"name":"handoff"}).json()
    packet=c.post("/api/handoffs",headers=h,json={"project_id":p["id"]}).json()
    assert c.get("/api/handoffs/"+packet["id"]+"/verify",headers=h).json()["valid"] is True

def test_checkpoint_and_export():
    h=register("f@example.test")
    p=c.post("/api/projects",headers=h,json={"name":"backup"}).json()
    cp=c.post("/api/checkpoints",headers=h,json={"project_id":p["id"],"title":"cp","state":{"safe":True}}).json()
    assert c.post("/api/checkpoints/"+cp["id"]+"/restore",headers=h).json()["verified"]
    ex=c.get("/api/export",headers=h).json()
    from fmcs.core import digest
    assert digest(ex["payload"])==ex["sha256"]
