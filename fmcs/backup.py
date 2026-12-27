"""SQLite backup, integrity, and encryption-key compatibility verification."""
import hashlib, json, os, sqlite3, uuid, shutil
from pathlib import Path
from datetime import datetime, timezone
from cryptography.fernet import Fernet, InvalidToken

def _inspect_memory_encryption(path: str, master_key: str | None = None) -> dict:
    db=sqlite3.connect(path)
    try:
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "memories" not in tables:
            return {"encrypted_records":0,"legacy_plaintext_records":0,"key_compatible":True}
        cols={r[1] for r in db.execute("PRAGMA table_info(memories)")}
        if "content" not in cols:
            return {"encrypted_records":0,"legacy_plaintext_records":0,"key_compatible":False}
        encrypted=legacy=0
        cipher=Fernet(master_key.encode()) if master_key else None
        for (value,) in db.execute("SELECT content FROM memories"):
            if isinstance(value,str) and value.startswith("gAAAA"):
                encrypted+=1
                if cipher is None:
                    continue
                try: cipher.decrypt(value.encode())
                except (InvalidToken, ValueError) as exc:
                    raise ValueError("Backup contains encrypted memories incompatible with the supplied FMCS_MASTER_KEY") from exc
            else:
                legacy+=1
        return {"encrypted_records":encrypted,"legacy_plaintext_records":legacy,
                "key_compatible":(cipher is not None or encrypted==0)}
    finally:
        db.close()

def backup_database(source: str, destination_dir: str) -> dict:
    src=Path(source)
    if not src.exists(): raise FileNotFoundError(source)
    destdir=Path(destination_dir); destdir.mkdir(parents=True,exist_ok=True,mode=0o700)
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    target=destdir/f"fmcs-{stamp}-{uuid.uuid4().hex[:8]}.sqlite3"
    with sqlite3.connect(src) as a, sqlite3.connect(target) as b:
        a.backup(b)
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass
    raw=target.read_bytes()
    manifest={"file":target.name,"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"created_at":stamp}
    manifest_path=target.with_suffix(".manifest.json")
    temp=manifest_path.with_suffix(manifest_path.suffix+".tmp")
    temp.write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    try:
        os.chmod(temp, 0o600)
    except OSError:
        pass
    os.replace(temp,manifest_path)
    return manifest

def verify_backup(path: str, master_key: str | None = None) -> dict:
    p=Path(path); raw=p.read_bytes()
    manifest=json.loads(p.with_suffix(".manifest.json").read_text(encoding="utf-8"))
    actual=hashlib.sha256(raw).hexdigest()
    digest_valid=actual==manifest["sha256"] and len(raw)==manifest["bytes"]
    if not digest_valid:
        return {"valid":False,"sha256_valid":False,"sqlite_integrity":"not_checked","actual_sha256":actual,"manifest":manifest}
    db=sqlite3.connect(path)
    try:
        integrity=db.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        db.close()
    crypto=_inspect_memory_encryption(path,master_key or os.getenv("FMCS_MASTER_KEY"))
    return {"valid":integrity=="ok","sha256_valid":True,"sqlite_integrity":integrity,
            "content_encryption":crypto,"actual_sha256":actual,"manifest":manifest}

def restore_backup(backup_path: str, destination_path: str, master_key: str | None = None) -> dict:
    """Restore a verified backup without ever replacing an existing destination.

    The temporary file is created beside the destination so the final hard-link
    operation is atomic and fails if the destination already exists. If the
    filesystem does not support hard links, restore fails closed.
    """
    check = verify_backup(backup_path, master_key)
    if not check["valid"]:
        raise ValueError("Backup integrity verification failed")
    crypto = check["content_encryption"]
    if crypto["encrypted_records"] and not crypto["key_compatible"]:
        raise ValueError("A compatible FMCS_MASTER_KEY is required before restoring encrypted memories")
    if crypto["legacy_plaintext_records"]:
        raise ValueError("Backup contains legacy plaintext memories; migrate and re-encrypt them before restore")

    dest = Path(destination_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        raise FileExistsError(f"Restore destination already exists; refusing to overwrite: {dest}")
    temp = dest.with_name(dest.name + ".restore-" + uuid.uuid4().hex + ".tmp")
    try:
        with open(backup_path, "rb") as source, open(temp, "xb") as target:
            shutil.copyfileobj(source, target)
            target.flush()
            os.fsync(target.fileno())
        try:
            os.chmod(temp, 0o600)
        except OSError:
            pass
        with sqlite3.connect(temp) as db:
            if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Restored copy failed SQLite integrity_check")
        # os.link is atomic and does not replace an existing destination.
        # A failure (including unsupported hard links) is intentionally fatal.
        os.link(temp, dest)
    finally:
        if temp.exists():
            temp.unlink()
    return {
        "restored": True,
        "integrity_check": "ok",
        "content_encryption": crypto,
        "sha256": check["actual_sha256"],
        "overwrite_policy": "REFUSE_EXISTING_DESTINATION",
    }
