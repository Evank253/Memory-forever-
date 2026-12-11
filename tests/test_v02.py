import os
import tempfile
from pathlib import Path
from fastapi.testclient import TestClient

os.environ["FMCS_DB_PATH"] = str(Path(tempfile.mkdtemp()) / "memory-forever-test.sqlite3")
os.environ["FMCS_MASTER_KEY"] = "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="
os.environ["FMCS_SESSION_SECRET"] = "test-secret-for-unit-tests-only"
os.environ["FMCS_ALLOW_LOCAL_DEV_TOKEN"] = "false"

from fmcs.api import app
from fmcs.core import digest

client = TestClient(app)

def account(email):
    response = client.post("/api/register", json={"email": email, "password": "Correct-Horse-Battery-77"})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}

def test_authentication_and_tenant_isolation():
    first, second = account("first@example.test"), account("second@example.test")
    project = client.post("/api/projects", headers=first, json={"name": "private"}).json()
    assert client.get("/api/projects", headers=second).json() == []
    assert client.get("/api/projects", headers=first).json()[0]["id"] == project["id"]

def test_encrypted_memory_roundtrip_and_version_history():
    headers = account("memory@example.test")
    project = client.post("/api/projects", headers=headers, json={"name": "p"}).json()
    created = client.post("/api/memories", headers=headers, json={"project_id": project["id"], "title": "Secret", "content": "private body", "layer": "semantic", "confidence": "SUPPORTED"})
    assert created.status_code == 200
    assert created.json()["content"] == "[encrypted]"
    assert client.get("/api/memories", headers=headers).json()[0]["content"] == "private body"
    assert client.get("/api/memories/" + created.json()["id"], headers=headers).json()["content"] == "private body"
    updated = client.patch("/api/memories/" + created.json()["id"], headers=headers, json={"content": "updated body"})
    assert updated.status_code == 200 and updated.json()["version"] == 2

def test_cross_tenant_project_assignment_rejected():
    owner, other = account("owner@example.test"), account("other@example.test")
    foreign = client.post("/api/projects", headers=other, json={"name": "foreign"}).json()
    memory = client.post("/api/memories", headers=owner, json={"title": "x", "content": "y"}).json()
    response = client.patch("/api/memories/" + memory["id"], headers=owner, json={"project_id": foreign["id"]})
    assert response.status_code == 404

def test_handoff_checkpoint_export_and_non_overwriting_import():
    headers = account("portable@example.test")
    project = client.post("/api/projects", headers=headers, json={"name": "portable"}).json()
    client.post("/api/memories", headers=headers, json={"project_id": project["id"], "title": "Decision", "content": "Keep provenance", "layer": "strategic"})
    handoff = client.post("/api/handoffs", headers=headers, json={"project_id": project["id"]})
    assert handoff.status_code == 200
    assert client.get("/api/handoffs/" + handoff.json()["id"] + "/verify", headers=headers).json()["valid"] is True
    checkpoint = client.post("/api/checkpoints", headers=headers, json={"project_id": project["id"], "title": "cp", "state": {"safe": True}}).json()
    assert client.post("/api/checkpoints/" + checkpoint["id"] + "/restore", headers=headers).json()["verified"] is True
    export = client.get("/api/export", headers=headers).json()
    assert digest(export["payload"]) == export["sha256"]
    imported = client.post("/api/import", headers=headers, json=export)
    assert imported.status_code == 200
    assert imported.json()["skipped"] >= 1

def test_extraction_requires_human_review():
    headers = account("extract@example.test")
    result = client.post("/api/intelligence/extract", headers=headers, json={"text": "A project needs continuity review. Preserve source provenance."})
    assert result.status_code == 200
    assert result.json()["automatic_persistence"] is False
    assert all(item["approval_required"] for item in result.json()["candidates"])
