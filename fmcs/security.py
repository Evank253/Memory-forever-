"""Authentication, password hashing, tenant scoping, and encrypted field helpers."""
import os, hmac, hashlib, base64, json, secrets, time
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Header, HTTPException

def _secret():
    value = os.getenv("FMCS_SESSION_SECRET")
    if not value:
        if os.getenv("FMCS_ALLOW_LOCAL_DEV_TOKEN", "false").lower() == "true":
            value = "LOCAL-ONLY-" + hashlib.sha256(os.path.abspath(".").encode()).hexdigest()
        else:
            raise RuntimeError("FMCS_SESSION_SECRET must be configured")
    return value.encode()

def hash_password(password: str, salt: bytes | None = None) -> str:
    if len(password) < 12:
        raise ValueError("Password must contain at least 12 characters")
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    return base64.urlsafe_b64encode(salt + digest).decode()

def verify_password(password: str, encoded: str) -> bool:
    try:
        raw = base64.urlsafe_b64decode(encoded.encode())
        salt, expected = raw[:16], raw[16:]
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False

def issue_session(user_id: str, tenant_id: str, ttl: int = 3600) -> str:
    payload = {"sub": user_id, "tenant": tenant_id, "exp": int(time.time()) + ttl}
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
    sig = hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()
    return body + "." + sig

def read_session(token: str) -> dict:
    try:
        body, signature = token.rsplit(".", 1)
        expected = hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError("Invalid signature")
        payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        if int(payload["exp"]) < int(time.time()):
            raise ValueError("Expired session")
        return payload
    except Exception as exc:
        raise HTTPException(401, "Invalid or expired session") from exc

def current_principal(authorization: str | None = Header(default=None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Bearer session required")
    return read_session(authorization[7:])

def _fernet():
    key = os.getenv("FMCS_MASTER_KEY")
    if not key:
        raise RuntimeError("FMCS_MASTER_KEY is required for encrypted memory storage")
    try:
        return Fernet(key.encode())
    except Exception as exc:
        raise RuntimeError("FMCS_MASTER_KEY must be a valid Fernet key") from exc

def generate_master_key() -> str:
    return Fernet.generate_key().decode()

def encrypt_text(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()

def decrypt_text(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken as exc:
        raise ValueError("Encrypted content could not be authenticated/decrypted") from exc
