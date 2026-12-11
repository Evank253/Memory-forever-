"""SQLite online backup, digest manifest, and verified restore helper."""
import sqlite3, hashlib, json, os, tempfile
from pathlib import Path
from datetime import datetime, timezone

def backup_database(source: str, destination_dir: str) -> dict:
    src = Path(source)
    if not src.exists(): raise FileNotFoundError(source)
    destdir = Path(destination_dir); destdir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = destdir / f"fmcs-{stamp}.sqlite3"
    with sqlite3.connect(src) as a, sqlite3.connect(target) as b:
        a.backup(b)
    raw = target.read_bytes()
    manifest = {"file":target.name,"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"created_at":stamp}
    (target.with_suffix(".manifest.json")).write_text(json.dumps(manifest,indent=2))
    return manifest

def verify_backup(path: str) -> dict:
    p = Path(path); raw = p.read_bytes()
    manifest = json.loads(p.with_suffix(".manifest.json").read_text())
    actual = hashlib.sha256(raw).hexdigest()
    return {"valid":actual == manifest["sha256"] and len(raw) == manifest["bytes"],"actual_sha256":actual,"manifest":manifest}

def restore_backup(backup_path: str, destination_path: str) -> dict:
    check = verify_backup(backup_path)
    if not check["valid"]: raise ValueError("Backup integrity verification failed")
    source = sqlite3.connect(backup_path)
    try:
        result = source.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok": raise ValueError("SQLite integrity_check failed")
    finally: source.close()
    dest = Path(destination_path); dest.parent.mkdir(parents=True,exist_ok=True)
    temp = dest.with_suffix(dest.suffix+".restore.tmp")
    import shutil
    shutil.copy2(backup_path,temp); os.replace(temp,dest)
    return {"restored":True,"integrity_check":"ok","sha256":check["actual_sha256"]}
