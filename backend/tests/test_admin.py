import os
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

os.environ.setdefault("DATABASE_URL", "postgresql://postgres:postgres@postgres:5432/glideator")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret")

from app.routers import admin


class FakeSession:
    def __init__(self, user):
        self.user = user

    async def get(self, model, user_id):
        return self.user if self.user.user_id == user_id else None


@pytest.mark.asyncio
@pytest.mark.parametrize("role, active, error", [
    ("user", True, 403), ("admin", False, 401), ("admin", True, None),
])
async def test_admin_requires_active_database_role(monkeypatch, role, active, error):
    monkeypatch.setenv("ADMIN_EMAILS", "owner@example.com")
    user = SimpleNamespace(user_id=7, email="owner@example.com", role=role, is_active=active)
    if error:
        with pytest.raises(HTTPException) as exc:
            await admin.require_admin(7, FakeSession(user))
        assert exc.value.status_code == error
    else:
        assert await admin.require_admin(7, FakeSession(user)) is user


def test_admin_rates_are_safe_and_rounded():
    assert admin._rate(3, 4) == 75.0
    assert admin._rate(1, 3) == 33.3
    assert admin._rate(4, 0) == 0.0
    assert admin._coverage_percent(249, 250) == 99.6


def test_analytics_response_accepts_empty_period():
    response = admin.AdminAnalyticsResponse(
        window_days=30,
        total_events=0,
        unique_visitors=0,
        unique_sessions=0,
        map_sessions=0,
        site_detail_sessions=0,
        map_to_site_rate=0,
        daily=[],
        event_counts=[],
        top_paths=[],
        trip_planner=admin.AnalyticsFunnel(),
        recommendation_feedback=[],
        top_sites=[],
    )

    assert response.trip_planner.results_rate == 0
    assert response.recommendation_feedback == []


@pytest.mark.asyncio
async def test_forecast_check_queues_existing_celery_task(monkeypatch):
    calls = []

    class FakeTask:
        id = "task-123"

    def fake_send_task(name):
        calls.append(name)
        return FakeTask()

    monkeypatch.setattr(admin.celery, "send_task", fake_send_task)

    result = await admin.trigger_forecast_check(SimpleNamespace())

    assert result.task_id == "task-123"
    assert calls == ["app.celery_app.check_and_trigger_forecast_processing"]


def test_migration_binds_to_existing_account(monkeypatch):
    import hashlib
    import uuid
    from app.admin_migration import migrate_verified_admin
    from app.database import SessionLocal
    from app.models import User

    with SessionLocal.begin() as db:
        user = User(email=f"{uuid.uuid4()}@example.com", password_hash="disabled")
        db.add(user)
        db.flush()
        user_id = user.user_id
        identity = f"{user_id}:{user.email}:{int(user.created_at.timestamp() * 1000000)}"
    try:
        monkeypatch.setenv("ADMIN_MIGRATION_FINGERPRINT", f"{user_id}:wrong")
        with pytest.raises(RuntimeError, match="mismatch"):
            migrate_verified_admin()
        with SessionLocal() as db:
            assert db.get(User, user_id).role == "user"
        monkeypatch.setenv("ADMIN_MIGRATION_FINGERPRINT", f"{user_id}:{hashlib.sha256(identity.encode()).hexdigest()}")
        migrate_verified_admin()
        migrate_verified_admin()
        with SessionLocal() as db:
            assert db.get(User, user_id).role == "admin"
    finally:
        with SessionLocal.begin() as db:
            db.delete(db.get(User, user_id))
