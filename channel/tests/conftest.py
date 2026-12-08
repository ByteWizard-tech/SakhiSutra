import os

# Same isolation as tests/conftest.py: no network, no data/ (these win over a real .env).
for k in ("GEMINI_API_KEY", "LYZR_API_KEY", "BHASHINI_API_KEY", "BHASHINI_USER_ID", "TELEGRAM_BOT_TOKEN", "SARVAM_API_KEY", "SUPABASE_URL", "SUPABASE_SERVICE_KEY",
          "SUPABASE_PHOTO_BUCKET", "REFERENCE_PHOTO_URL", "SAMPLE_PHOTO_URL", "CHANNEL_TEST_SWITCH"):
    os.environ[k] = ""
os.environ["STORE"] = "memory"
os.environ["ORCHESTRATOR"] = "local"
os.environ["APPROVAL_RULE"] = "majority"

import pytest  # noqa: E402

from core import orchestrator  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_store():
    """The bot uses Core's default store; give every test a new seeded MemoryStore."""
    orchestrator._default_store = None
    yield
    orchestrator._default_store = None
