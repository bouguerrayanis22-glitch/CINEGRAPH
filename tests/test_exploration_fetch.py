import json

import pytest
import requests

from cinegraph import fetch, sparql_client, wikidata
from cinegraph.config import EXPLORATION_REQUEST_ATTEMPT_LIMIT
from cinegraph.graph_model import GraphNode
from cinegraph.wikidata import FilmDetails, PersonFilm, WikidataEntity
from tests.fixture_utils import load_fixture


def make_node(
    node_type="Réalisateur",
    *,
    details_loaded=False,
    details=None,
):
    return GraphNode(
        id="wd:Q25191" if node_type != "Film" else "wd:Q25188",
        label="Christopher Nolan" if node_type != "Film" else "Inception",
        type=node_type,
        sources=("wikidata",),
        details=details or {},
        qid="Q25191" if node_type != "Film" else "Q25188",
        details_loaded=details_loaded,
    )


@pytest.mark.parametrize(
    ("node_type", "role"),
    (
        ("Acteur", "Acteur"),
        ("Réalisateur", "Réalisateur"),
        ("Producteur", "Producteur"),
    ),
)
def test_person_exploration_uses_only_the_selected_node_role(
    monkeypatch, node_type, role
):
    person_films = (
        PersonFilm(
            film=WikidataEntity(qid="Q25188", label="Inception"),
            year=2010,
            release_date="2010-07-08T00:00:00Z",
        ),
    )
    calls = []

    def get_person_films(qid, role):
        calls.append((qid, role))
        return person_films

    monkeypatch.setattr(wikidata, "get_person_films", get_person_films)
    monkeypatch.setattr(
        fetch.dbpedia,
        "get_person_details",
        lambda *_args: (_ for _ in ()).throw(
            AssertionError("Explorer ne contacte jamais DBpedia.")
        ),
    )
    monkeypatch.setattr(
        wikidata,
        "get_film_details",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("Une personne ne charge pas les détails de ses films.")
        ),
    )

    result = fetch.fetch_exploration(
        make_node(
            node_type,
            details={
                "roles": ("réalisateur", "producteur", "acteur"),
            },
        )
    )

    assert result.succeeded is True
    assert result.data is not None
    assert result.data.person_films == person_films
    assert result.data.film_details is None
    assert calls == [("Q25191", role)]


def test_film_exploration_returns_full_wikidata_details(monkeypatch):
    details = FilmDetails(
        film=WikidataEntity(qid="Q25188", label="Inception"),
        directors=(),
        producers=(),
        actors=(),
        total_actors=0,
        genres=(),
        countries=(),
        release_date=None,
    )
    calls = []
    monkeypatch.setattr(
        wikidata,
        "get_film_details",
        lambda qid, fallback_label: (
            calls.append((qid, fallback_label)) or details
        ),
    )
    monkeypatch.setattr(
        fetch.dbpedia,
        "get_film_details",
        lambda *_args: (_ for _ in ()).throw(
            AssertionError("Explorer ne contacte jamais DBpedia.")
        ),
    )

    result = fetch.fetch_exploration(make_node("Film"))

    assert result.succeeded is True
    assert result.data is not None
    assert result.data.film_details == details
    assert result.data.person_films == ()
    assert calls == [("Q25188", "Inception")]


def test_loaded_film_and_unsupported_node_types_never_fetch(monkeypatch):
    monkeypatch.setattr(
        wikidata,
        "get_film_details",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("Un film déjà complet ne doit pas être rechargé.")
        ),
    )
    monkeypatch.setattr(
        wikidata,
        "get_person_films",
        lambda *_args: (_ for _ in ()).throw(
            AssertionError("Un type non explorable ne doit pas déclencher d'appel.")
        ),
    )

    loaded = fetch.fetch_exploration(make_node("Film", details_loaded=True))
    genre = fetch.fetch_exploration(
        GraphNode("wd:Q10", "Drame", "Genre", ("wikidata",), qid="Q10")
    )

    assert loaded.succeeded is False
    assert loaded.error == "Détails déjà chargés."
    assert loaded.attempts_made == 0
    assert genre.succeeded is False
    assert genre.error == "Ce type de nœud ne peut pas être exploré."
    assert genre.attempts_made == 0


def test_film_fetch_stops_before_attempt_seven_after_connection_retries(monkeypatch):
    # Réponses synthétiques : trois requêtes récupérées après reprise, puis arrêt
    # avant le septième appel physique (le quatrième jeu de détails).
    calls = []
    payload = load_fixture("synthetique_payloads.json")["empty_results"]

    def fake_post(*_args, **_kwargs):
        calls.append(True)
        if len(calls) in {1, 3, 5}:
            raise requests.exceptions.ConnectionError("reset simulé")
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(payload).encode("utf-8")
        return response

    monkeypatch.setattr(sparql_client.requests, "post", fake_post)
    monkeypatch.setattr(sparql_client, "sleep", lambda _seconds: None)
    monkeypatch.setattr(sparql_client, "monotonic", lambda: 0.0)

    with sparql_client.uncached_json_responses():
        result = fetch.fetch_exploration(make_node("Film"))

    assert len(calls) == EXPLORATION_REQUEST_ATTEMPT_LIMIT
    assert result.succeeded is False
    assert result.data is None
    assert result.error_type == "budget"
    assert result.attempts_made == EXPLORATION_REQUEST_ATTEMPT_LIMIT
    assert "6 tentatives réseau" in result.error
