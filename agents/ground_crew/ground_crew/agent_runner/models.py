"""Model selection shared by the CLI and notebook agents."""

import os

from browser_use import ChatBrowserUse, ChatGoogle, ChatOpenAI
from dotenv import load_dotenv

DEFAULT_MODEL = "google:gemini-3.8-flash"


def resolve_model(model: str | None = None):
    """Return a Browser Use client and whether it can accept screenshots."""
    load_dotenv()
    selection = (model or os.getenv("GROUND_CREW_MODEL", DEFAULT_MODEL)).strip()
    if selection == "qwen":
        vision = os.getenv("GROUND_CREW_QWEN_VISION", "true").strip().lower()
        if vision not in {"true", "false"}:
            raise ValueError("GROUND_CREW_QWEN_VISION must be true or false")
        # Never forward a cloud provider's API key to the local server.
        return ChatOpenAI(
            model=os.getenv("GROUND_CREW_QWEN_MODEL", "qwen4-35b-a3b-local"),
            base_url=os.getenv("GROUND_CREW_QWEN_BASE_URL", "http://127.0.0.1:11435/v1"),
            api_key=os.getenv("GROUND_CREW_QWEN_API_KEY") or "local",
        ), vision == "true"

    provider, _, name = selection.partition(":")
    clients = {"google": ChatGoogle, "openai": ChatOpenAI, "browser-use": ChatBrowserUse}
    if provider not in clients or not name.strip():
        raise ValueError("Expected qwen, google:MODEL, openai:MODEL or browser-use:MODEL")
    return clients[provider](model=name.strip()), True
