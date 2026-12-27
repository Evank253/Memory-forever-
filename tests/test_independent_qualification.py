"""Independent qualification tests for the public Memory Forever distribution.

These tests are deliberately black-box at the API boundary where possible.
They are evidence inputs, not a certification by themselves.
"""
import os
import tempfile
import sqlite3
from pathlib import Path

_TEST_ROOT = Path(tempfile.mkdtemp(prefix="memory-forever-qualification-"))
os.environ.setdefault("FMCS_DB_PATH", str(_TEST_ROOT / "qualification.sqlite3"))
os.environ.setdefault("FMCS_MASTER_KEY", "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=")
os.environ.setdefault("FMCS_SESSION_SECRET", "qualification-only-secret-never-use-in-production")
os.environ["FMCS_ALLOW_LOCAL_DEV_TOKEN"] = "false"

import pytest
from fastapi.testclient import TestClient
from fastapi import HTTPException
from fmcs.api import app, DB
from fmcs.core import digest
from fmcs.security import issue_session, read_session

client = TestClient(app)

def _account(email):
    response = client.post("/api/register", json={
        "email": email,
        "password": "Qualification-Password-2026!"
    })
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}

def test_public_health_endpoint_reports_product_identity():
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["product"] == "Memory Forever"
    assert body["status"] == "ok"

def test_private_api_rejects_missing_bearer_token():
    for path in ("/api/me", "/api/projects", "/api/memories", "/api/checkpoints", "/api/export"):
        response = client.get(path)
        assert response.status_code == 401, (path, response.status_code, response.text)

def test_memory_is_not_visible_across_tenants():
    owner = _account("qualification-owner@example.invalid")
    other = _account("qualification-other@example.invalid")
    created = client.post("/api/memories", headers=owner, json={
        "title": "Tenant-private record",
        "content": "This content belongs only to the first tenant.",
        "layer": "semantic"
    })
    assert created.status_code == 200, created.text
    memory_id = created.json()["id"]
    assert client.get("/api/memories/" + memory_id, headers=owner).status_code == 200
    assert client.get("/api/memories/" + memory_id, headers=other).status_code == 404
    assert all(x["id"] != memory_id for x in client.get("/api/memories", headers=other).json())

def test_export_digest_tampering_is_rejected():
    headers = _account("qualification-export@example.invalid")
    exported = client.get("/api/export", headers=headers).json()
    exported["payload"]["data"]["projects"].append({
        "id": "tampered-project", "name": "Tampered", "description": "",
        "status": "active", "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z"
    })
    response = client.post("/api/import", headers=headers, json=exported)
    assert response.status_code == 400
    assert "digest" in response.text.lower()

def test_session_signature_tampering_is_rejected():
    token = issue_session("qualification-user", "qualification-tenant")
    with pytest.raises(HTTPException) as error:
        read_session(token + "tampered")
    assert error.value.status_code == 401

def test_expired_session_is_rejected():
    token = issue_session("qualification-user", "qualification-tenant", ttl=-1)
    with pytest.raises(HTTPException) as error:
        read_session(token)
    assert error.value.status_code == 401

def test_extraction_candidates_are_not_automatically_persisted():
    headers = _account("qualification-extraction@example.invalid")
    before = client.get("/api/memories", headers=headers).json()
    response = client.post("/api/intelligence/extract", headers=headers, json={
        "text": "This sentence is a candidate memory and must wait for human review."
    })
    assert response.status_code == 200
    body = response.json()
    assert body["automatic_persistence"] is False
    assert body["human_approval_required"] is True
    after = client.get("/api/memories", headers=headers).json()
    assert len(after) == len(before)

def test_backup_restore_refuses_to_overwrite_existing_destination(tmp_path):
    from fmcs.backup import backup_database, restore_backup
    source = tmp_path / "source.sqlite3"
    with sqlite3.connect(source) as db:
        db.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY, value TEXT)")
        db.execute("INSERT INTO sample(value) VALUES ('preserve')")
    manifest = backup_database(str(source), str(tmp_path / "backups"))
    backup = tmp_path / "backups" / manifest["file"]
    destination = tmp_path / "existing.sqlite3"
    sentinel = b"DO-NOT-OVERWRITE"
    destination.write_bytes(sentinel)
    with pytest.raises(FileExistsError):
        restore_backup(str(backup), str(destination))
    assert destination.read_bytes() == sentinel

def test_backup_corruption_fails_integrity_verification(tmp_path):
    from fmcs.backup import backup_database, verify_backup
    source = tmp_path / "source.sqlite3"
    with sqlite3.connect(source) as db:
        db.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY)")
        db.execute("INSERT INTO sample DEFAULT VALUES")
    manifest = backup_database(str(source), str(tmp_path / "backups"))
    backup = tmp_path / "backups" / manifest["file"]
    with backup.open("ab") as handle:
        handle.write(b"tamper")
    result = verify_backup(str(backup))
    assert result["valid"] is False
    assert result["sha256_valid"] is False
