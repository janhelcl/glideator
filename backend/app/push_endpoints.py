"""Restrict user-supplied push URLs at registration and again before delivery."""
from urllib.parse import urlsplit


PUSH_HOSTS = frozenset({
    "fcm.googleapis.com",
    "updates.push.services.mozilla.com",
    "web.push.apple.com",
})


def validate_push_endpoint(endpoint: str) -> str:
    parsed = urlsplit(endpoint)
    if (
        parsed.scheme != "https"
        or parsed.netloc.lower() not in PUSH_HOSTS
        or not parsed.path.strip("/")
        or parsed.fragment
        or not endpoint.isascii()
        or not endpoint.isprintable()
        or endpoint != endpoint.strip()
        or len(endpoint) > 4096
    ):
        raise ValueError("Unsupported push service endpoint")
    return endpoint
