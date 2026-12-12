import json
import re

import pytest
import requests

from cinegraph import sparql_client
from cinegraph import config
from cinegraph.config import REQUEST_TIMEOUT_SECONDS, USER_AGENT
from tests.fixture_utils import load_fixture


def make_response(payload, status_code=200):
    response = requests.Response()
    response.status_code = status_code
    response.url = "https://query.wikidata.org/sparql"
    response._content = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return response


def test_query_is_read_from_utf8_template_and_uses_config(monkeypatch):
    seen = {}

    def fake_post(url, *, data, headers, timeout):
        seen.update(url=url, data=data, headers=headers, timeout=timeout)
        return make_response(load_fixture("synthetique_payloads.json")["empty_results"])

    monkeypatch.setattr(sparql_client.requests, "post", fake_post)
    result = sparql_client.query_sparql(
        "film_personnes.rq",
        {"__FILM_QID__": "wd:Q25188"},
    )

    assert result["results"]["bindings"] == []
    assert "VALUES ?film { wd:Q25188 }" in seen["data"]["query"]
    assert '"fr"' in seen["data"]["query"]
    assert '"en"' in seen["data"]["query"]
    assert '"mul"' in seen["data"]["query"]
    assert seen["headers"]["User-Agent"] == USER_AGENT
    assert seen["timeout"] == REQUEST_TIMEOUT_SECONDS


def test_qids_are_validated_before_values_are_built():
    assert sparql_client.format_qid_values(["Q25188", "Q114819"]) == "wd:Q25188 wd:Q114819"
    for invalid_qid in ("q25188", "Q25x", "wd:Q25188", "Q25188} UNION {?x ?y ?z"):
        with pytest.raises(ValueError, match="Identifiant Wikidata invalide"):
            sparql_client.format_qid_values([invalid_qid])


def test_escape_sparql_literal_escapes_quotes_backslashes_and_newlines():
    assert sparql_client.escape_sparql_literal('A "quote"\\path\nnext') == (
        'A \\"quote\\"\\\\path\\nnext'
    )


def test_connection_error_gets_exactly_one_retry(monkeypatch):
    calls = []
    sleeps = []

    def fake_post(*args, **kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            raise requests.exceptions.ConnectionError("reset")
        return make_response(load_fixture("synthetique_payloads.json")["empty_results"])

    monkeypatch.setattr(sparql_client.requests, "post", fake_post)
    monkeypatch.setattr(sparql_client, "sleep", sleeps.append)
    result = sparql_client.query_sparql(
        "film_personnes.rq",
        {"__FILM_QID__": "wd:Q25188"},
    )

    assert result["results"]["bindings"] == []
    assert len(calls) == 2
    assert sleeps == [sparql_client.RETRY_PAUSE_SECONDS]


def test_retry_pause_satisfies_request_interval_without_a_second_delay(monkeypatch):
    clock = [0.0]
    sleeps = []
    calls = []

    def fake_sleep(seconds):
        sleeps.append(seconds)
        clock[0] += seconds

    def fake_post(*_args, **_kwargs):
        calls.append(True)
        if len(calls) == 1:
            raise requests.exceptions.ConnectionError("reset")
        return make_response(load_fixture("synthetique_payloads.json")["empty_results"])

    monkeypatch.setattr(config, "NETWORK_REQUEST_MIN_INTERVAL_SECONDS", 1)
    monkeypatch.setattr(sparql_client, "monotonic", lambda: clock[0])
    monkeypatch.setattr(sparql_client, "sleep", fake_sleep)
    monkeypatch.setattr(
        sparql_client.requests,
        "post",
        fake_post,
    )
    with sparql_client.request_sequence():
        sparql_client.query_sparql(
            "film_personnes.rq",
            {"__FILM_QID__": "wd:Q25188"},
        )

    assert len(calls) == 2
    assert sleeps == [sparql_client.RETRY_PAUSE_SECONDS]


def test_connect_timeout_gets_exactly_one_retry(monkeypatch):
    calls = []

    def fake_post(*args, **kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            raise requests.exceptions.ConnectTimeout("connect timeout")
        return make_response(load_fixture("synthetique_payloads.json")["empty_results"])

    monkeypatch.setattr(sparql_client.requests, "post", fake_post)
    monkeypatch.setattr(sparql_client, "sleep", lambda _: None)
    sparql_client.query_sparql("film_personnes.rq", {"__FILM_QID__": "wd:Q25188"})
    assert len(calls) == 2


def test_read_timeout_is_not_retried(monkeypatch):
    calls = []

    def fake_post(*args, **kwargs):
        calls.append(kwargs)
        raise requests.exceptions.ReadTimeout("read timed out")

    monkeypatch.setattr(sparql_client.requests, "post", fake_post)
    monkeypatch.setattr(
        sparql_client,
        "sleep",
        lambda _: pytest.fail("Aucune pause/reprise attendue pour ReadTimeout."),
    )

    with pytest.raises(sparql_client.ReadTimeoutError, match="délai de lecture"):
        sparql_client.query_sparql("film_personnes.rq", {"__FILM_QID__": "wd:Q25188"})
    assert len(calls) == 1


@pytest.mark.parametrize("status_code", [400, 500])
def test_http_errors_are_distinct_and_not_retried(monkeypatch, status_code):
    calls = []

    def fake_post(*args, **kwargs):
        calls.append(kwargs)
        return make_response({"error": "bad request"}, status_code=status_code)

    monkeypatch.setattr(sparql_client.requests, "post", fake_post)
    with pytest.raises(sparql_client.HttpResponseError, match=f"HTTP {status_code}") as caught:
        sparql_client.query_sparql("film_personnes.rq", {"__FILM_QID__": "wd:Q25188"})
    assert caught.value.status_code == status_code
    assert len(calls) == 1


def test_eleven_real_calls_add_at_most_ten_simulated_seconds_and_cache_hits_add_none(
    monkeypatch,
):
    clock = [0.0]
    calls = []
    sleeps = []
    progress = []

    def fake_sleep(seconds):
        sleeps.append(seconds)
        clock[0] += seconds

    def fake_get(url, *, params, headers, timeout):
        calls.append((url, params, headers, timeout))
        return make_response({"result": params["step"]})

    monkeypatch.setattr(config, "NETWORK_REQUEST_MIN_INTERVAL_SECONDS", 1)
    monkeypatch.setattr(sparql_client, "monotonic", lambda: clock[0])
    monkeypatch.setattr(sparql_client, "sleep", fake_sleep)
    monkeypatch.setattr(sparql_client.requests, "get", fake_get)

    def simulated_search():
        for step in range(11):
            sparql_client.request_json(
                "https://example.test/search",
                method="GET",
                headers={},
                params={"step": step},
            )

    with sparql_client.request_sequence(progress.append) as first_run:
        simulated_search()

    assert len(calls) == 11
    assert first_run.request_count == 11
    assert sum(sleeps) == 10
    assert clock[0] == 10
    assert progress == list(range(1, 12))

    calls.clear()
    sleeps.clear()
    progress.clear()
    with sparql_client.request_sequence(progress.append) as cached_run:
        simulated_search()

    assert calls == []
    assert sleeps == []
    assert cached_run.request_count == 0
    assert progress == []


def test_invalid_validated_json_response_is_not_cached(monkeypatch):
    calls = []

    def fake_post(*_args, **_kwargs):
        calls.append(True)
        return make_response({"unexpected": []})

    def reject_payload(_payload):
        raise sparql_client.InvalidSparqlResponseError("SPARQL invalide")

    monkeypatch.setattr(sparql_client.requests, "post", fake_post)
    for _ in range(2):
        with pytest.raises(sparql_client.InvalidSparqlResponseError):
            sparql_client.request_json(
                "https://query.wikidata.org/sparql",
                method="POST",
                headers={},
                data={"query": "SELECT * WHERE {} LIMIT 1"},
                payload_validator=reject_payload,
            )

    assert len(calls) == 2


def test_empty_sparql_response_is_a_valid_empty_list():
    payload = load_fixture("synthetique_payloads.json")["empty_results"]
    assert sparql_client.sparql_bindings(payload) == []


def test_query_directory_contains_generic_mul_templates_only():
    query_directory = sparql_client.QUERY_DIRECTORY
    expected_names = {
        "film_candidats.rq",
        "film_personnes.rq",
        "film_distribution.rq",
        "film_genres.rq",
        "film_pays.rq",
        "film_date_sortie.rq",
        "dbpedia_probe.rq",
        "dbpedia_properties.rq",
        "dbpedia_person_sameas.rq",
        "dbpedia_sameas_exact.rq",
        "dbpedia_sameas_film_fallback.rq",
        "dbpedia_person_lookup.rq",
        "dbpedia_person_properties.rq",
        "wikidata_sitelinks_en.rq",
        "wikidata_personnes_metadonnees.rq",
        "wikidata_personnes_validation.rq",
        "wikidata_personne_films.rq",
        "wikidata_personne_films_total.rq",
    }
    assert {path.name for path in query_directory.glob("*.rq")} == expected_names
    for query_name in expected_names:
        query = (query_directory / query_name).read_text(encoding="utf-8")
        assert re.search(r"^LIMIT\s+\d+\s*$", query, flags=re.MULTILINE)
        if query_name in {
            "film_candidats.rq",
            "film_personnes.rq",
            "film_distribution.rq",
            "film_genres.rq",
            "film_pays.rq",
        }:
            assert '"mul"' in query
        assert "NOT IN" not in query
    candidates = (query_directory / "film_candidats.rq").read_text(encoding="utf-8")
    assert re.search(r"^LIMIT\s+500\s*$", candidates, flags=re.MULTILINE)


def test_person_metadata_query_template_uses_validated_qid_values():
    query = sparql_client.load_query_template(
        "wikidata_personnes_metadonnees.rq",
        {
            "__PERSON_QID_VALUES__": sparql_client.format_qid_values(
                ["Q25191", "Q38111"]
            )
        },
    )

    assert "VALUES ?person { wd:Q25191 wd:Q38111 }" in query
