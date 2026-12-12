import sys
from pathlib import Path

import pytest
import requests

SOURCE_DIRECTORY = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SOURCE_DIRECTORY))

from cinegraph import config, sparql_client


@pytest.fixture(autouse=True)
def forbid_unmocked_network(monkeypatch):
    def blocked_request(*args, **kwargs):
        raise AssertionError("Un mock réseau est obligatoire dans les tests.")

    monkeypatch.setattr(requests.sessions.Session, "request", blocked_request)
    monkeypatch.setattr(requests, "get", blocked_request)
    monkeypatch.setattr(requests, "post", blocked_request)


@pytest.fixture(autouse=True)
def disable_network_waits_and_clear_response_cache(monkeypatch):
    def blocked_sleep(_seconds):
        raise AssertionError("Un sleep réel est interdit dans les tests.")

    monkeypatch.setattr(config, "NETWORK_REQUEST_MIN_INTERVAL_SECONDS", 0)
    monkeypatch.setattr(sparql_client, "sleep", blocked_sleep)
    sparql_client._cached_request_json.clear()
    yield
    sparql_client._cached_request_json.clear()
