import os

import pytest
import requests
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

_port = os.getenv("PORT", "3010")
BASE_URL = os.getenv("BASE_URL", f"http://127.0.0.1:{_port}")
TOKEN = os.getenv("AUTHORIZATION_TOKEN", "")


@pytest.fixture(scope="session")
def base_url():
    return BASE_URL


@pytest.fixture(scope="session")
def headers():
    return {
        "Authorization": f"Bearer {TOKEN}",
        "Content-Type": "application/json",
    }


@pytest.fixture(scope="session")
def assistant_payload():
    return {
        "name": "Test Assistant",
        "provider": "openai",
        "model": "gpt-4",
        "prompts": [{"language": "en", "text": "You are a test assistant."}],
        "metadata": {},
    }


@pytest.fixture(scope="session")
def created_assistant(base_url, headers, assistant_payload):
    """Create an assistant once per session and delete after all tests."""
    resp = requests.post(
        f"{base_url}/assistants", json=assistant_payload, headers=headers
    )
    resp.raise_for_status()
    data = resp.json()
    yield data
    requests.delete(f"{base_url}/assistants/{data['id']}", headers=headers)


@pytest.fixture(scope="session")
def created_thread(base_url, headers, created_assistant):
    """Create a thread once per session and delete after all tests."""
    payload = {
        "messages": [{"role": "user", "content": "Hello"}],
        "metadata": {"test": "true"},
    }
    resp = requests.post(f"{base_url}/threads", json=payload, headers=headers)
    resp.raise_for_status()
    data = resp.json()
    yield data
    requests.delete(f"{base_url}/threads/{data['id']}", headers=headers)
