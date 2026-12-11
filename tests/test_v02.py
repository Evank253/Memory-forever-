import os
import tempfile\nimport pytest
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


def _rehash_export(payload):
    from fmcs.core import digest
    return {"payload": payload, "sha256": digest(payload)}

def test_import_encrypts_legacy_plaintext_at_rest():
    import json
    from fmcs.api import DB
    from fmcs.security import decrypt_text
    source = account("legacy-source@example.test")
    destination = account("legacy-destination@example.test")
    created = client.post("/api/memories", headers=source, json={
        "title": "Legacy plaintext", "content": "must be encrypted after import",
        "layer": "semantic"
    }).json()
    archive = client.get("/api/export", headers=source).json()["payload"]
    archive["data"]["memories"][0]["id"] = "imported-legacy-memory"
    for version in archive["data"]["memory_versions"]:
        version["memory_id"] = "imported-legacy-memory"
        snapshot = json.loads(version["snapshot"])
        snapshot["id"] = "imported-legacy-memory"
        version["snapshot"] = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    archive["data"]["memories"][0]["content"] = "legacy plaintext body"
    response = client.post("/api/import", headers=destination, json=_rehash_export(archive))
    assert response.status_code == 200, response.text
    with DB.session() as c:
        stored = c.execute("SELECT content FROM memories WHERE id=? AND tenant_id=?",
                           ("imported-legacy-memory", client.get("/api/me", headers=destination).json()["tenant_id"])).fetchone()
    assert stored is not None
    assert stored["content"] != "legacy plaintext body"
    assert decrypt_text(stored["content"]) == "legacy plaintext body"

def test_import_rejects_ciphertext_from_another_key_without_partial_write():
    from cryptography.fernet import Fernet
    from fmcs.api import DB
    source = account("cipher-source@example.test")
    destination = account("cipher-destination@example.test")
    client.post("/api/memories", headers=source, json={
        "title": "Key mismatch", "content": "source secret", "layer": "semantic"
    })
    archive = client.get("/api/export", headers=source).json()["payload"]
    archive["data"]["projects"].append({
        "id": "must-rollback-project", "name": "rollback sentinel",
        "description": "", "status": "active", "created_at": "2026-01-01T00:00:00+00:00",
        "updated_at": "2026-01-01T00:00:00+00:00", "tenant_id": "ignored"
    })
    archive["data"]["memories"][0]["id"] = "imported-foreign-key-memory"
    for version in archive["data"]["memory_versions"]:
        version["memory_id"] = "imported-foreign-key-memory"
    archive["data"]["memories"][0]["content"] = Fernet(Fernet.generate_key()).encrypt(b"foreign key").decode()
    response = client.post("/api/import", headers=destination, json=_rehash_export(archive))
    assert response.status_code == 400
    with DB.session() as c:
        assert c.execute("SELECT 1 FROM projects WHERE id='must-rollback-project'").fetchone() is None


def test_backup_verifies_encryption_key_and_restore_rejects_legacy_plaintext(tmp_path):
    import sqlite3
    from fmcs.backup import backup_database, verify_backup, restore_backup
    from fmcs.security import generate_master_key, encrypt_text
    key = generate_master_key()
    os.environ["FMCS_MASTER_KEY"] = key
    source = tmp_path / "source.sqlite3"
    with sqlite3.connect(source) as db:
        db.execute("CREATE TABLE memories(id TEXT PRIMARY KEY, content TEXT NOT NULL)")
        db.execute("INSERT INTO memories VALUES(?,?)", ("enc", encrypt_text("protected")))
    manifest = backup_database(str(source), str(tmp_path / "backups"))
    backup = tmp_path / "backups" / manifest["file"]
    checked = verify_backup(str(backup), key)
    assert checked["valid"] is True
    assert checked["content_encryption"]["key_compatible"] is True
    with pytest.raises(ValueError, match="incompatible"):
        verify_backup(str(backup), generate_master_key())
    restored = tmp_path / "restored.sqlite3"
    assert restore_backup(str(backup), str(restored), key)["restored"] is True

    legacy = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(legacy) as db:
        db.execute("CREATE TABLE memories(id TEXT PRIMARY KEY, content TEXT NOT NULL)")
        db.execute("INSERT INTO memories VALUES(?,?)", ("plain", "old plaintext"))
    legacy_manifest = backup_database(str(legacy), str(tmp_path / "legacy-backups"))
    legacy_backup = tmp_path / "legacy-backups" / legacy_manifest["file"]
    with pytest.raises(ValueError, match="legacy plaintext"):
        restore_backup(str(legacy_backup), str(tmp_path / "legacy-restored.sqlite3"), key)
