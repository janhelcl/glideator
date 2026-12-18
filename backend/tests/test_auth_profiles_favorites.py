import uuid
import pytest
from httpx import AsyncClient, ASGITransport

from app.main import app
from app.database import AsyncSessionLocal
from app.models import Site
from app.routers import auth as auth_router


class FakeRedis:
    def __init__(self):
        self.values = {}

    def incr(self, key):
        value = self.values.get(key, 0) + 1
        self.values[key] = value
        return value

    def expire(self, key, _seconds):
        return True


@pytest.mark.asyncio
async def test_auth_register_login_me_refresh_logout():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # register
        email = f"t1+{uuid.uuid4().hex[:8]}@example.com"
        r = await ac.post("/auth/register", json={"email": email, "password": "StrongPass1!"})
        assert r.status_code == 200

        # login
        r = await ac.post("/auth/login", json={"email": email, "password": "StrongPass1!"})
        assert r.status_code == 200
        tok = r.json()["access_token"]

        assert r.headers["cache-control"] == "no-store"
        refresh_token = ac.cookies["refresh_token"]
        rejected = await ac.get("/auth/me", headers={"Authorization": f"Bearer {refresh_token}"})
        assert rejected.status_code == 401

        # me
        r = await ac.get("/auth/me", headers={"Authorization": f"Bearer {tok}"})
        assert r.status_code == 200
        assert r.json()["email"] == email

        # refresh (cookie set during login via Set-Cookie)
        # httpx AsyncClient persists cookies automatically
        r = await ac.post("/auth/refresh")
        assert r.status_code == 200
        new_tok = r.json()["access_token"]
        assert new_tok and isinstance(new_tok, str)

        # health should remain reachable (not shadowed by MCP mount)
        r = await ac.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

        # logout
        r = await ac.post("/auth/logout")
        assert r.status_code == 200


@pytest.mark.asyncio
async def test_register_and_login_normalize_email_case():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        mixed_case_email = f"  T3+{uuid.uuid4().hex[:8]}@Example.COM  "
        normalized_email = mixed_case_email.strip().lower()

        r = await ac.post("/auth/register", json={"email": mixed_case_email, "password": "StrongPass1!"})
        assert r.status_code == 200
        assert r.json()["email"] == normalized_email

        duplicate = await ac.post("/auth/register", json={"email": normalized_email.upper(), "password": "StrongPass1!"})
        assert duplicate.status_code == 400

        login = await ac.post("/auth/login", json={"email": normalized_email.upper(), "password": "StrongPass1!"})
        assert login.status_code == 200


@pytest.mark.asyncio
async def test_register_rate_limit(monkeypatch):
    fake_redis = FakeRedis()
    monkeypatch.setattr(auth_router, "get_redis_client", lambda: fake_redis)
    monkeypatch.setenv("RATE_LIMIT_REGISTER_ATTEMPTS", "1")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        first_email = f"t4+{uuid.uuid4().hex[:8]}@example.com"
        second_email = f"t5+{uuid.uuid4().hex[:8]}@example.com"

        first = await ac.post("/auth/register", json={"email": first_email, "password": "StrongPass1!"})
        assert first.status_code == 200

        second = await ac.post("/auth/register", headers={"X-Forwarded-For": "192.0.2.1"}, json={"email": second_email, "password": "StrongPass1!"})
        assert second.status_code == 429


@pytest.mark.asyncio
async def test_profiles_and_favorites():
    site_id = uuid.uuid4().int % 1_000_000_000
    async with AsyncSessionLocal() as db:
        db.add(
            Site(
                site_id=site_id,
                name=f"CI test site {uuid.uuid4().hex}",
                latitude=50.0,
                longitude=14.0,
                altitude=300,
                lat_gfs=50.0,
                lon_gfs=14.0,
            )
        )
        await db.commit()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # register + login
        email = f"t2+{uuid.uuid4().hex[:8]}@example.com"
        await ac.post("/auth/register", json={"email": email, "password": "StrongPass1!"})
        r = await ac.post("/auth/login", json={"email": email, "password": "StrongPass1!"})
        tok = r.json()["access_token"]
        auth = {"Authorization": f"Bearer {tok}"}

        # profile get default
        r = await ac.get("/users/me/profile", headers=auth)
        assert r.status_code == 200
        prof = r.json()
        assert prof["preferred_metric"] == "XC0"

        # profile update
        r = await ac.patch("/users/me/profile", headers=auth, json={"display_name": "Pilot", "preferred_metric": "XC50"})
        assert r.status_code == 200
        prof = r.json()
        assert prof["display_name"] == "Pilot"
        assert prof["preferred_metric"] == "XC50"

        # favorites empty
        r = await ac.get("/users/me/favorites", headers=auth)
        assert r.status_code == 200
        assert r.json() == []

        # add favorite using a site created by this test
        r = await ac.post("/users/me/favorites", headers=auth, json={"site_id": site_id})
        assert r.status_code == 200
        r = await ac.get("/users/me/favorites", headers=auth)
        assert r.status_code == 200
        assert site_id in r.json()

        # remove favorite
        r = await ac.delete(f"/users/me/favorites/{site_id}", headers=auth)
        assert r.status_code == 200
        r = await ac.get("/users/me/favorites", headers=auth)
        assert r.status_code == 200
        assert site_id not in r.json()




@pytest.mark.asyncio
@pytest.mark.parametrize("endpoint", ["/auth/me", "/users/me/favorites", "/admin/overview"])
async def test_protected_endpoints_require_access_token_with_numeric_subject(endpoint):
    from app.security import create_access_token, create_refresh_token

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for token in (create_access_token("invalid"), create_refresh_token("7")):
            response = await client.get(endpoint, headers={"Authorization": f"Bearer {token}"})
            assert response.status_code == 401
            assert response.json()["detail"] == "Invalid token"
