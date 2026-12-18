"""One-time transition from the old email allowlist to a verified database role."""
import hashlib
import os

from sqlalchemy import select

from .database import SessionLocal
from .models import User


def migrate_verified_admin():
    # The operator supplies a fingerprint of a specific, existing account.
    # An unverified registration with the same email cannot match a different ID
    # or account creation time. Clear the setting once the migration completes.
    fingerprint = os.getenv("ADMIN_MIGRATION_FINGERPRINT")
    if not fingerprint:
        return
    with SessionLocal.begin() as db:
        user_id, digest = fingerprint.split(":", 1)
        user = db.scalar(select(User).where(User.user_id == int(user_id)).with_for_update())
        if not user or not user.is_active:
            raise RuntimeError("Admin migration requires an active account")
        identity = f"{user.user_id}:{user.email}:{int(user.created_at.timestamp() * 1000000)}"
        if hashlib.sha256(identity.encode()).hexdigest() != digest:
            raise RuntimeError("Admin migration account mismatch")
        if user.role == "user":
            user.role = "admin"
