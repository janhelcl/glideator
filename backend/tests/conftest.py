import os

import pytest

# The application reads these settings when pytest imports the test modules.
os.environ.setdefault("JWT_SECRET_KEY", "test-secret")
os.environ.setdefault("RATE_LIMIT_LOGIN_ATTEMPTS", "100")
os.environ.setdefault("RATE_LIMIT_REGISTER_ATTEMPTS", "100")
os.environ.setdefault("CORS_ALLOW_ORIGINS", "http://localhost:3000")
os.environ.setdefault("JWT_REFRESH_COOKIE_PATH", "/auth")
# Exercise SQL unless a test explicitly supplies a resource export.
os.environ.setdefault("SITE_RESOURCES_FROM_APP_DATA", "false")


@pytest.fixture(autouse=True, scope="session")
def create_tables():
    from app.database import Base, sync_engine

    Base.metadata.create_all(bind=sync_engine)


@pytest.fixture(autouse=True)
async def dispose_connections():
    """Close pooled asyncpg connections before their test's event loop exits."""
    from app.database import engine

    yield
    await engine.dispose()
