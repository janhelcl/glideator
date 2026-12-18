import pytest

from app import security


def test_normalize_email_trims_and_lowercases():
    assert security.normalize_email("  Test.User@Example.COM ") == "test.user@example.com"


def test_get_jwt_secret_allows_dev_fallback(monkeypatch):
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    monkeypatch.setenv("APP_ENV", "development")

    assert security.get_jwt_secret() != "dev-insecure-secret-change-me"
    assert security.get_jwt_secret() == security.get_jwt_secret()


def test_get_jwt_secret_requires_value_in_production(monkeypatch):
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    monkeypatch.setenv("APP_ENV", "production")

    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY must be set in production"):
        security.get_jwt_secret()


def test_cookie_secure_defaults_to_true_in_production(monkeypatch):
    monkeypatch.delenv("JWT_COOKIE_SECURE", raising=False)
    monkeypatch.setenv("APP_ENV", "production")

    assert security.is_cookie_secure() is True


def test_production_cookie_cannot_be_downgraded(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_COOKIE_SECURE", "false")

    assert security.is_cookie_secure() is True


def test_token_purposes_are_exclusive():
    access = security.create_access_token("1")
    refresh = security.create_refresh_token("1")
    assert security.decode_token(refresh) is None
    assert security.decode_token(access, expected_type="refresh") is None
    assert security.decode_token(security.create_access_token("1", -1)) is None
    assert security.decode_token(security.create_access_token("bad")) is None


@pytest.mark.parametrize("endpoint", [
    "https://example.com/send", "http://fcm.googleapis.com/send",
    "https://fcm.googleapis.com.example.com/send",
    "https://fcm.googleapis.com@localhost/send",
    "https://fcm.googleapis.com:8000/send",
])
@pytest.mark.asyncio
async def test_push_rejects_untrusted_endpoints_before_storage_and_delivery(endpoint):
    from app.schemas import PushSubscriptionBase, PushSubscriptionCreate
    from app.services.push_delivery import send_web_push, PushDeliveryError

    subscription = PushSubscriptionBase(endpoint=endpoint, auth="key", p256dh="key")
    with pytest.raises(ValueError):
        PushSubscriptionCreate(**subscription.model_dump())
    with pytest.raises(PushDeliveryError):
        await send_web_push(subscription, {})


def test_production_rejects_short_signing_keys(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", "short")
    with pytest.raises(RuntimeError, match="32 bytes"):
        security.get_jwt_secret()
