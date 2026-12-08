import base64
import hashlib
import hmac
import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import UserAccount
from app.db.session import get_db


ROLE_PERMISSIONS: Dict[str, List[str]] = {
    "admin": ["run_workflow", "upload_docs", "approve_answers", "resolve_conflicts", "manage_users", "view_all"],
    "esg_lead": ["run_workflow", "upload_docs", "approve_answers", "resolve_conflicts", "view_all"],
    "analyst": ["run_workflow", "upload_docs", "view_all"],
    "auditor": ["view_all"],
}

VALID_ROLES = set(ROLE_PERMISSIONS.keys())


def hash_password(password: str, salt: Optional[str] = None) -> str:
    salt_hex = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_hex.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt_hex}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, salt_hex, digest_hex = stored_hash.split("$", 2)
        if algo != "pbkdf2_sha256":
            return False
        candidate = hash_password(password, salt=salt_hex)
        return hmac.compare_digest(candidate, stored_hash)
    except Exception:
        return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    pad = "=" * ((4 - len(text) % 4) % 4)
    return base64.urlsafe_b64decode(text + pad)


def create_access_token(user: UserAccount) -> str:
    settings = get_settings()
    exp = datetime.now(timezone.utc) + timedelta(hours=settings.auth_token_ttl_hours)
    payload = {
        "sub": user.id,
        "email": user.email,
        "role": user.role,
        "exp": int(exp.timestamp()),
    }
    body = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(settings.auth_secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    return f"{body}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> Dict[str, Any]:
    settings = get_settings()
    try:
        body, sig_b64 = token.split(".", 1)
    except ValueError:
        raise HTTPException(status_code=401, detail="Malformed authentication token")

    expected_sig = hmac.new(settings.auth_secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    if not hmac.compare_digest(_b64url_encode(expected_sig), sig_b64):
        raise HTTPException(status_code=401, detail="Invalid authentication signature")

    payload = json.loads(_b64url_decode(body).decode("utf-8"))
    if int(payload.get("exp", 0)) < int(datetime.now(timezone.utc).timestamp()):
        raise HTTPException(status_code=401, detail="Authentication token expired")
    return payload


def serialize_user(user: UserAccount) -> Dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "permissions": ROLE_PERMISSIONS.get(user.role, ["view_all"]),
        "job_title": user.job_title,
        "department": user.department,
        "organization": user.organization,
        "theme_preference": user.theme_preference,
        "is_active": user.is_active,
        "last_login_at": user.last_login_at,
        "created_at": user.created_at,
    }


def seed_default_users(db: Session) -> None:
    defaults = [
        ("admin@esg.local", "Elena Vance", "admin", "Platform Administrator", "ESG Governance", "Admin@123"),
        ("lead@esg.local", "Arjun Mehta", "esg_lead", "Sustainability Assurance Lead", "Corporate Sustainability", "Lead@123"),
        ("analyst@esg.local", "Priya Nair", "analyst", "ESG Data Analyst", "Environmental Operations", "Analyst@123"),
        ("auditor@esg.local", "Marcus Thorne", "auditor", "External Assurance Auditor", "Third-Party Assurance", "Auditor@123"),
    ]
    changed = False
    for email, name, role, title, dept, pwd in defaults:
        existing = db.query(UserAccount).filter(UserAccount.email == email).first()
        if not existing:
            db.add(
                UserAccount(
                    email=email,
                    full_name=name,
                    role=role,
                    job_title=title,
                    department=dept,
                    organization="Meridian GreenTech Ltd.",
                    password_hash=hash_password(pwd),
                    theme_preference="light",
                )
            )
            changed = True
    if changed:
        db.commit()


def get_current_user(
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> UserAccount:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Authentication required")
    token = authorization.split(" ", 1)[1].strip()
    payload = decode_access_token(token)
    user = db.get(UserAccount, payload.get("sub"))
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User account inactive or not found")
    return user


def require_roles(*allowed_roles: str) -> Callable[[UserAccount], UserAccount]:
    def dependency(user: UserAccount = Depends(get_current_user)) -> UserAccount:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=403,
                detail=f"Role '{user.role}' is not permitted for this action (requires: {', '.join(allowed_roles)})",
            )
        return user

    return dependency
