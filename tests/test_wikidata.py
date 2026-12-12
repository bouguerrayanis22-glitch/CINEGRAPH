import json

import pytest
import requests

from cinegraph import wikidata
from cinegraph.sparql_client import InvalidSparqlResponseError
from tests.fixture_utils import load_fixture


PAYLOADS = load_fixture("synthetique_payloads.json")


def fake_json_request(payload, calls=None):
    def request(
        url,
        *,
        method,
        headers,
        timeout=30,
        params=None,
        data=None,
        payload_validator=None,
    ):
        if calls is not None:
            calls.append(
                {
                    "url": url,
                    "method": method,
                    "headers": headers,
                    "timeout": timeout,
                    "params": params,
                    "data": data,
                }
            )
        if payload_validator is not None:
            payload_validator(payload)
        return payload

    return request


def test_search_inception_returns_one_film_and_deduplicates_directors(monkeypatch):
    calls = []
    monkeypatch.setattr(
        wikidata,
        "request_json",
        fake_json_request(PAYLOADS["search_inception"], calls),
    )
    monkeypatch.setattr(wikidata, "query_sparql", lambda *args, **kwargs: PAYLOADS["candidates"])

    results = wikidata.search_films("Inception")

    inception = next(result for result in results if result.film.qid == "Q25188")
    assert inception.film.label == "Inception"
    assert inception.year == 2010
    assert inception.year_display == "2010"
    assert [(person.qid, person.label) for person in inception.directors] == [
        ("Q25191", "Christopher Nolan")
    ]
    assert calls[0]["params"]["limit"] == 50
    assert calls[0]["params"]["search"] == "Inception"


@pytest.mark.parametrize("title", ["dune", "Dune", "  DUNE   "])
def test_dune_exact_titles_are_case_and_whitespace_insensitive(monkeypatch, title):
    monkeypatch.setattr(
        wikidata,
        "request_json",
        fake_json_request(PAYLOADS["search_dune"]),
    )
    monkeypatch.setattr(wikidata, "query_sparql", lambda *args, **kwargs: PAYLOADS["candidates"])

    results = wikidata.search_films(title)

    assert [result.film.qid for result in results] == [
        "Q114819",
        "Q60834962",
        "Q20972530",
    ]
    assert [result.film.qid for result in results[:2]] == ["Q114819", "Q60834962"]
    assert all(result.exact_title for result in results[:2])
    assert results[-1].exact_title is False
    assert "Q987305" not in {result.film.qid for result in results}


def test_amelie_multiple_dates_use_minimum_and_keep_accents(monkeypatch):
    calls = []
    monkeypatch.setattr(
        wikidata,
        "request_json",
        fake_json_request(PAYLOADS["search_amelie"], calls),
    )
    monkeypatch.setattr(wikidata, "query_sparql", lambda *args, **kwargs: PAYLOADS["candidates"])

    results = wikidata.search_films("Le Fabuleux Destin d'Amélie Poulain")
    amelie = next(result for result in results if result.film.qid == "Q484048")

    assert amelie.year == 2001
    assert amelie.exact_title is True
    assert calls[0]["params"]["search"] == "Le Fabuleux Destin d'Amélie Poulain"
    prepared = requests.Request(
        "GET",
        calls[0]["url"],
        params=calls[0]["params"],
    ).prepare()
    assert "Am%C3%A9lie" in prepared.url


def test_accent_is_not_removed_by_exact_title_normalization():
    assert wikidata._normalized_title("Amelie") != wikidata._normalized_title("Amélie")


def test_title_is_passed_as_parameter_and_not_interpolated(monkeypatch):
    calls = []
    monkeypatch.setattr(
        wikidata,
        "request_json",
        fake_json_request(PAYLOADS["search_amelie"], calls),
    )
    candidates = wikidata._search_entity_candidates('Amélie "quoted"')
    assert candidates
    assert calls[0]["params"]["search"] == 'Amélie "quoted"'
    assert "Amélie" not in calls[0]["url"]


def test_nonexistent_title_returns_empty_without_sparql(monkeypatch):
    monkeypatch.setattr(
        wikidata,
        "request_json",
        fake_json_request(PAYLOADS["search_empty"]),
    )
    monkeypatch.setattr(
        wikidata,
        "query_sparql",
        lambda *args, **kwargs: pytest.fail("Aucun appel SPARQL sans candidat."),
    )
    assert wikidata.search_films("zzzxqqq") == []


def test_missing_date_and_missing_label_use_known_search_label(monkeypatch):
    monkeypatch.setattr(
        wikidata,
        "request_json",
        fake_json_request(PAYLOADS["search_no_date"]),
    )
    monkeypatch.setattr(
        wikidata,
        "query_sparql",
        lambda *args, **kwargs: PAYLOADS["missing_date"],
    )

    result = wikidata.search_films("Film sans date")[0]
    assert result.film.qid == "Q800001"
    assert result.film.label == "Film sans date"
    assert result.year is None
    assert result.year_display == "année inconnue"
    assert result.directors == ()


def test_get_details_returns_mul_label_and_capped_cast(monkeypatch):
    responses = iter(
        [
            PAYLOADS["people"],
            PAYLOADS["actors_21"],
            PAYLOADS["genres_only"],
            PAYLOADS["countries_only"],
            PAYLOADS["release_date_only"],
        ]
    )
    query_names = []

    def fake_query(name, replacements):
        query_names.append(name)
        assert replacements == {"__FILM_QID__": "wd:Q25188"}
        return next(responses)

    monkeypatch.setattr(wikidata, "query_sparql", fake_query)
    details = wikidata.get_film_details("Q25188", fallback_label="Inception")

    assert query_names == [
        "film_personnes.rq",
        "film_distribution.rq",
        "film_genres.rq",
        "film_pays.rq",
        "film_date_sortie.rq",
    ]
    assert [(person.qid, person.label) for person in details.directors] == [
        ("Q25191", "Christopher Nolan")
    ]
    assert [(person.qid, person.label) for person in details.producers] == [
        ("Q242951", "Emma Thomas"),
        ("Q25191", "Christopher Nolan"),
    ]
    assert len(details.actors) == 20
    assert details.total_actors == 21
    assert details.film.label == "Inception"
    assert details.release_date == "2010-07-08T00:00:00Z"
    assert len(details.genres) == 1
    assert details.genres[0].qid == "Q130232"
    assert details.countries[0].qid == "Q30"


def test_get_details_handles_missing_director_and_date(monkeypatch):
    responses = iter(
        [
            PAYLOADS["missing_director"],
            PAYLOADS["empty_results"],
            PAYLOADS["empty_results"],
            PAYLOADS["empty_results"],
            PAYLOADS["missing_date"],
        ]
    )
    monkeypatch.setattr(wikidata, "query_sparql", lambda *args, **kwargs: next(responses))

    details = wikidata.get_film_details("Q800001", fallback_label="Film sans date")
    assert details.directors == ()
    assert details.producers == ()
    assert details.total_actors == 0
    assert details.release_date is None
    assert details.year_display == "année inconnue"
    assert details.film.label == "Film sans date"


def test_get_details_requires_search_label_before_network():
    with pytest.raises(TypeError):
        wikidata.get_film_details("Q25188")


def test_entity_label_fallback_prefers_fr_then_en_then_mul():
    entities = wikidata._parse_labeled_entities(
        PAYLOADS["entity_labels_multiple_languages"]
    )
    assert [(entity.qid, entity.label) for entity in entities] == [
        ("Q800010", "Libellé français")
    ]


def test_invalid_qid_is_rejected_before_any_request(monkeypatch):
    monkeypatch.setattr(
        wikidata,
        "query_sparql",
        lambda *args, **kwargs: pytest.fail("Aucun appel réseau pour un QID invalide."),
    )
    with pytest.raises(ValueError, match="Identifiant Wikidata invalide"):
        wikidata.get_film_details(
            "Q25188 } UNION { ?s ?p ?o }",
            fallback_label="Inception",
        )


def test_empty_candidate_response_is_valid(monkeypatch):
    monkeypatch.setattr(
        wikidata,
        "request_json",
        fake_json_request(PAYLOADS["search_inception"]),
    )
    monkeypatch.setattr(
        wikidata,
        "query_sparql",
        lambda *args, **kwargs: PAYLOADS["empty_results"],
    )
    assert wikidata.search_films("Inception") == []


def test_invalid_sparql_json_shape_is_reported(monkeypatch):
    monkeypatch.setattr(
        wikidata,
        "request_json",
        fake_json_request(PAYLOADS["search_inception"]),
    )
    monkeypatch.setattr(wikidata, "query_sparql", lambda *args, **kwargs: {})
    with pytest.raises(InvalidSparqlResponseError):
        wikidata.search_films("Inception")
