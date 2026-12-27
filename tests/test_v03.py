"""v0.3.0 regression tests for portable continuity and integrity-preserving imports."""
import json
import os
import tempfile
import uuid
from pathlib import Path

os.environ.setdefault("FMCS_DB_PATH", str(Path(tempfile.mkdtemp()) / "memory-forever-v03.sqlite3"))
os.environ.setdefault("FMCS_MASTER_KEY", "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=")
os.environ.setdefault("FMCS_SESSION_SECRET", "test-secret-for-unit-tests-only")
os.environ.setdefault("FMCS_ALLOW_LOCAL_DEV_TOKEN", "false")

from fastapi.testclient import TestClient
from fmcs.api import app, DB
from fmcs.core import digest
from fmcs.security import decrypt_text

client = TestClient(app)


def account(prefix):
    email = f"{prefix}-{uuid.uuid4().hex}@example.test"
    response = client.post("/api/register", json={
        "email": email,
        "password": "Correct-Horse-Battery-77",
        "workspace": "v0.3 test workspace",
    })
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_v03_handoffs_survive_cross_workspace_export_import():
    source = account("handoff-source")
    destination = account("handoff-destination")
    project = client.post("/api/projects", headers=source, json={"name": "Continuity"}).json()
    memory = client.post("/api/memories", headers=source, json={
        "project_id": project["id"],
        "title": "Preserve source lineage",
        "content": "Keep the original source and every derivative distinguishable.",
        "layer": "strategic",
        "provenance": "USER_PROVIDED",
        "confidence": "SUPPORTED",
    })
    assert memory.status_code == 200, memory.text
    handoff = client.post("/api/handoffs", headers=source, json={"project_id": project["id"]})
    assert handoff.status_code == 200, handoff.text

    archive = client.get("/api/export", headers=source).json()
    assert len(archive["payload"]["data"]["handoffs"]) == 1
    imported = client.post("/api/import", headers=destination, json=archive)
    assert imported.status_code == 200, imported.text
    assert imported.json()["handoffs_imported"] == 1
    destination_project_id = imported.json()["id_map"]["projects"][project["id"]]
    destination_handoff_id = imported.json()["id_map"]["handoffs"][handoff.json()["id"]]
    assert destination_project_id != project["id"]

    received = client.get("/api/handoffs", headers=destination)
    assert received.status_code == 200
    assert len(received.json()) == 1
    received_id = received.json()[0]["id"]
    assert received_id == destination_handoff_id
    verified = client.get(f"/api/handoffs/{received_id}/verify", headers=destination)
    assert verified.status_code == 200
    assert verified.json()["valid"] is True
    assert client.get("/api/projects", headers=destination).json()[0]["id"] == destination_project_id
    repeated = client.post("/api/import", headers=destination, json=archive)
    assert repeated.status_code == 200, repeated.text
    assert repeated.json()["projects_imported"] == 0
    assert repeated.json()["memories_imported"] == 0
    assert repeated.json()["handoffs_imported"] == 0


def test_v03_plaintext_import_reencrypts_and_recalculates_memory_digests():
    source = account("plaintext-source")
    destination = account("plaintext-destination")
    created = client.post("/api/memories", headers=source, json={
        "title": "Imported legacy memory",
        "content": "This legacy body must be encrypted on import.",
        "layer": "semantic",
        "provenance": "USER_PROVIDED",
        "confidence": "SUPPORTED",
    })
    assert created.status_code == 200, created.text
    archive = client.get("/api/export", headers=source).json()
    payload = archive["payload"]
    memory_id = payload["data"]["memories"][0]["id"]
    payload["data"]["memories"][0]["content"] = "Legacy plaintext body for re-encryption."
    for version in payload["data"]["memory_versions"]:
        snapshot = json.loads(version["snapshot"])
        snapshot["content"] = "Legacy plaintext body for re-encryption."
        version["snapshot"] = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    archive["sha256"] = digest(payload)

    imported = client.post("/api/import", headers=destination, json=archive)
    assert imported.status_code == 200, imported.text
    local_memory_id = imported.json()["id_map"]["memories"][memory_id]
    tenant_id = client.get("/api/me", headers=destination).json()["tenant_id"]
    with DB.session() as connection:
        row = connection.execute(
            "SELECT * FROM memories WHERE id=? AND tenant_id=?", (local_memory_id, tenant_id)
        ).fetchone()
        version = connection.execute(
            "SELECT * FROM memory_versions WHERE memory_id=? AND tenant_id=?",
            (local_memory_id, tenant_id),
        ).fetchone()
    assert row is not None and version is not None
    assert row["content"] != "Legacy plaintext body for re-encryption."
    assert decrypt_text(row["content"]) == "Legacy plaintext body for re-encryption."

    tags = json.loads(row["tags"])
    memory_payload = {
        "id": row["id"], "project_id": row["project_id"], "layer": row["layer"],
        "title": row["title"], "content": row["content"], "provenance": row["provenance"],
        "confidence": row["confidence"], "source_ref": row["source_ref"],
        "importance": row["importance"], "tags": tags, "created_at": row["created_at"],
        "updated_at": row["updated_at"], "version": row["version"], "status": row["status"],
    }
    assert row["digest"] == digest(memory_payload)
    snapshot = json.loads(version["snapshot"])
    version_payload = {key: snapshot.get(key) for key in (
        "id", "project_id", "layer", "title", "content", "provenance", "confidence",
        "source_ref", "importance", "tags", "created_at", "updated_at", "version", "status",
    )}
    assert version["digest"] == digest(version_payload)


def test_export_can_move_memories_between_different_master_keys(monkeypatch):
    from cryptography.fernet import Fernet

    source = account("portable-key-source")
    destination = account("portable-key-destination")
    source_key = os.environ["FMCS_MASTER_KEY"]
    created = client.post("/api/memories", headers=source, json={
        "title": "Portable encrypted memory",
        "content": "This memory must move between installations with different keys.",
        "layer": "semantic",
        "provenance": "USER_PROVIDED",
        "confidence": "SUPPORTED",
    })
    assert created.status_code == 200, created.text
    archive = client.get("/api/export", headers=source)
    assert archive.status_code == 200, archive.text
    exported_memory = archive.json()["payload"]["data"]["memories"][0]
    assert exported_memory["content"] == "This memory must move between installations with different keys."

    destination_key = Fernet.generate_key().decode()
    monkeypatch.setenv("FMCS_MASTER_KEY", destination_key)
    imported = client.post("/api/import", headers=destination, json=archive.json())
    assert imported.status_code == 200, imported.text
    local_id = imported.json()["id_map"]["memories"][created.json()["id"]]
    tenant_id = client.get("/api/me", headers=destination).json()["tenant_id"]
    with DB.session() as connection:
        row = connection.execute(
            "SELECT content FROM memories WHERE id=? AND tenant_id=?", (local_id, tenant_id)
        ).fetchone()
    assert row is not None
    assert decrypt_text(row["content"]) == "This memory must move between installations with different keys."
