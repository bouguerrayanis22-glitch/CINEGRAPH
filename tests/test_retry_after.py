from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import requests
from streamlit.testing.v1 import AppTest

from cinegraph import fetch, sparql_client
from cinegraph.app_logic import message_for_status
from cinegraph.models import SourceResult
from cinegraph.sparql_client import HttpResponseError

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


@pytest.mark.parametrize(
    ("header", "expected_seconds"),
    [
        ("37", 37),
        ("900", 600),
        ("not-a-date", None),
        ("", None),
    ],
)
def test_parse_retry_after_seconds_and_invalid_values(header, expected_seconds):
    assert sparql_client.parse_retry_after(header) == expected_seconds


def test_parse_retry_after_http_date():
    now = datetime(2026, 12, 4, 12, 0, 0, tzinfo=timezone.utc)
    retry_at = now + timedelta(seconds=42)
    header = retry_at.strftime("%a, %d %b %Y %H:%M:%S GMT")

    assert sparql_client.parse_retry_after(header, now=now) == 42


def test_request_json_captures_retry_after_without_retry(monkeypatch):
    calls = []

    def fake_post(*_args, **_kwargs):
        calls.append(True)
        response = requests.Response()
        response.status_code = 429
        response.url = "https://query.wikidata.org/sparql"
        response.headers["Retry-After"] = "37"
        response._content = b'{"error":"rate limited"}'
        return response

    monkeypatch.setattr(sparql_client.requests, "post", fake_post)

    with pytest.raises(HttpResponseError) as caught:
        sparql_client.request_json(
            "https://query.wikidata.org/sparql",
            method="POST",
            headers={},
            data={"query": "SELECT * WHERE {} LIMIT 1"},
        )

    assert caught.value.status_code == 429
    assert caught.value.retry_after_seconds == 37
    assert len(calls) == 1


def test_invalid_retry_after_header_is_ignored(monkeypatch):
    response = requests.Response()
    response.status_code = 429
    response.url = "https://query.wikidata.org/sparql"
    response.headers["Retry-After"] = "tomorrow-ish"
    response._content = b""
    monkeypatch.setattr(
        sparql_client.requests,
        "post",
        lambda *_args, **_kwargs: response,
    )

    with pytest.raises(HttpResponseError) as caught:
        sparql_client.request_json(
            "https://query.wikidata.org/sparql",
            method="POST",
            headers={},
            data={"query": "SELECT * WHERE {} LIMIT 1"},
        )

    assert caught.value.retry_after_seconds is None


def test_fetch_preserves_retry_after_for_wikidata_error(monkeypatch):
    error = HttpResponseError(
        429,
        "Le serveur a renvoyé l'erreur HTTP 429.",
        retry_after_seconds=37,
    )
    monkeypatch.setattr(
        fetch.wikidata,
        "search_films",
        lambda _title: (_ for _ in ()).throw(error),
    )

    result = fetch.fetch_film("Inception")

    assert result.http_status_code == 429
    assert result.http_retry_after_seconds == 37
    message = message_for_status(result)
    assert message is not None
    assert "Réessayez dans 37 secondes" in message.text


def test_app_displays_retry_after_in_french(monkeypatch):
    monkeypatch.setattr(
        fetch,
        "fetch_film_cached",
        lambda *_args, **_kwargs: SourceResult(
            source="wikidata",
            status="error",
            family="http",
            issue_source="wikidata",
            http_status_code=429,
            http_retry_after_seconds=37,
        ),
    )
    at = AppTest.from_file(str(APP_FILE)).run()
    at.text_input[0].set_value("Inception")
    next(button for button in at.button if button.label == "Rechercher").click().run()

    assert any(
        "HTTP 429" in item.value
        and "Réessayez dans 37 secondes" in item.value
        for item in at.error
    )
    assert not at.exception
