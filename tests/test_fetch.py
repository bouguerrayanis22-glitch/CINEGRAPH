import pytest

from cinegraph import dbpedia, fetch, wikidata
from cinegraph.dbpedia import DBpediaFilmDetails, DBpediaPersonDetails
from cinegraph.models import SourceResult
from cinegraph.sparql_client import (
    ConnectionFailureError,
    HttpResponseError,
    InvalidJsonResponseError,
    InvalidSparqlResponseError,
    ReadTimeoutError,
)
from cinegraph.wikidata import (
    FilmDetails,
    FilmSearchResult,
    PersonCandidate,
    PersonFilm,
    PersonFilmTotal,
    WikidataEntity,
)
from tests.fixture_utils import load_fixture


def make_candidate(qid="Q25188", label="Inception", year=2010):
    return FilmSearchResult(
        film=WikidataEntity(qid=qid, label=label),
        year=year,
        directors=(),
        search_label=label,
        exact_title=True,
    )


def make_person_candidate(qid="Q25191", label="Christopher Nolan"):
    return PersonCandidate(
        person=WikidataEntity(qid=qid, label=label),
        birth_year=1970,
        description="Réalisateur britannique.",
        description_language="fr",
        order=0,
    )


def make_wikidata_details(qid="Q25188", label="Inception"):
    return FilmDetails(
        film=WikidataEntity(qid=qid, label=label),
        directors=(WikidataEntity(qid="Q25191", label="Christopher Nolan"),),
        producers=(),
        actors=(WikidataEntity(qid="Q38111", label="Leonardo DiCaprio"),),
        total_actors=1,
        genres=(WikidataEntity(qid="Q130232", label="film de science-fiction"),),
        countries=(WikidataEntity(qid="Q30", label="États-Unis"),),
        release_date="2010-07-08T00:00:00Z",
    )


def make_dbpedia_details():
    return DBpediaFilmDetails(
        resource_uri="http://dbpedia.org/resource/Inception",
        description_fr=("film de Christopher Nolan, sorti en 2010",),
        description_en=("2010 film directed by Christopher Nolan",),
        runtimes=(),
        directors=(),
        producers=(),
        actors=(),
        wikidata_qid="Q25188",
    )


def install_wikidata_success(monkeypatch, candidates=None):
    candidates = candidates or [make_candidate()]
    monkeypatch.setattr(wikidata, "search_films", lambda _: candidates)
    monkeypatch.setattr(
        wikidata,
        "get_film_details",
        lambda qid, *, fallback_label: make_wikidata_details(),
    )


def test_fetch_success_keeps_both_sources_and_wikidata_provenance(monkeypatch):
    calls = []
    details = make_dbpedia_details()
    candidate = make_candidate()

    def search_films(title):
        calls.append(("search", title))
        return [candidate]

    def get_wikidata_details(qid, *, fallback_label):
        calls.append(("wikidata", qid, fallback_label))
        return make_wikidata_details()

    def get_dbpedia_details(qid):
        calls.append(("dbpedia", qid))
        return details

    monkeypatch.setattr(wikidata, "search_films", search_films)
    monkeypatch.setattr(wikidata, "get_film_details", get_wikidata_details)
    monkeypatch.setattr(dbpedia, "get_film_details", get_dbpedia_details)

    result = fetch.fetch_film("Inception", selected_qid="Q25188")

    assert result.status == "success"
    assert result.error is None
    assert result.warning is None
    assert result.data is not None
    assert result.data.dbpedia is details
    assert result.data.sources == ("wikidata", "dbpedia")
    assert result.data.directors[0].qid == "Q25191"
    assert result.data.directors[0].source == "wikidata"
    assert result.data.film.label == "Inception"
    assert calls == [
        ("search", "Inception"),
        ("wikidata", "Q25188", "Inception"),
        ("dbpedia", "Q25188"),
    ]


@pytest.mark.parametrize(
    ("exception", "family", "message"),
    [
        (
            ConnectionFailureError("connexion impossible"),
            "connection",
            "connexion",
        ),
        (
            ReadTimeoutError("délai de lecture dépassé"),
            "read_timeout",
            "délai de lecture",
        ),
        (
            HttpResponseError(500, "Le serveur a renvoyé l'erreur HTTP 500."),
            "http",
            "HTTP 500",
        ),
        (
            InvalidJsonResponseError("JSON invalide"),
            "invalid_response",
            "JSON invalide",
        ),
        (
            InvalidSparqlResponseError("SPARQL invalide"),
            "invalid_response",
            "SPARQL invalide",
        ),
    ],
)
def test_dbpedia_failure_keeps_wikidata_data_and_adds_warning(
    monkeypatch,
    exception,
    family,
    message,
):
    install_wikidata_success(monkeypatch)

    def fail_dbpedia(qid):
        raise exception

    monkeypatch.setattr(dbpedia, "get_film_details", fail_dbpedia)

    result = fetch.fetch_film("Inception")

    assert result.status == "partial"
    assert result.error is None
    assert result.data is not None
    assert result.data.dbpedia is None
    assert result.data.sources == ("wikidata",)
    assert result.family == family
    assert result.issue_source == "dbpedia"
    assert result.http_status_code == (
        exception.status_code if isinstance(exception, HttpResponseError) else None
    )
    assert "DBpedia" in result.warning
    assert "Wikidata" in result.warning
    assert message in result.warning


@pytest.mark.parametrize(
    ("exception", "family"),
    [
        (ConnectionFailureError("connexion impossible"), "connection"),
        (ReadTimeoutError("délai de lecture dépassé"), "read_timeout"),
        (HttpResponseError(503, "erreur HTTP 503"), "http"),
        (InvalidJsonResponseError("JSON invalide"), "invalid_response"),
        (InvalidSparqlResponseError("SPARQL invalide"), "invalid_response"),
    ],
)
@pytest.mark.parametrize("failing_stage", ["search", "details"])
def test_wikidata_failure_returns_french_error_without_dbpedia_call(
    monkeypatch,
    failing_stage,
    exception,
    family,
):
    if failing_stage == "search":
        monkeypatch.setattr(
            wikidata,
            "search_films",
            lambda _: (_ for _ in ()).throw(exception),
        )
    else:
        install_wikidata_success(monkeypatch)
        monkeypatch.setattr(
            wikidata,
            "get_film_details",
            lambda *args, **kwargs: (_ for _ in ()).throw(exception),
        )

    monkeypatch.setattr(
        dbpedia,
        "get_film_details",
        lambda _: pytest.fail("DBpedia ne doit pas être appelée si Wikidata échoue."),
    )

    result = fetch.fetch_film("Inception")

    assert result.status == "error"
    assert result.data is None
    assert result.error is not None
    assert "Wikidata" in result.error
    assert result.family == family
    assert result.issue_source == "wikidata"
    assert result.http_status_code == (
        exception.status_code if isinstance(exception, HttpResponseError) else None
    )
    assert result.warning is None


def test_missing_dbpedia_link_returns_wikidata_with_informational_warning(monkeypatch):
    install_wikidata_success(monkeypatch)
    monkeypatch.setattr(dbpedia, "get_film_details", lambda _: None)

    result = fetch.fetch_film("Inception")

    assert result.status == "partial"
    assert result.data is not None
    assert result.data.dbpedia is None
    assert result.data.film.qid == "Q25188"
    assert result.family == "empty"
    assert result.issue_source == "dbpedia"
    assert "owl:sameAs" in result.warning
    assert "Wikidata" in result.warning


def test_malformed_optional_dbpedia_fields_keep_source_and_show_discreet_warning(
    monkeypatch,
):
    install_wikidata_success(monkeypatch)
    details = DBpediaFilmDetails(
        resource_uri="http://dbpedia.org/resource/Interstellar_(film)",
        description_fr=(),
        description_en=(),
        runtimes=(),
        directors=(),
        producers=(),
        actors=(),
        wikidata_qid="Q13417189",
        warnings=("http://dbpedia.org/ontology/director",),
    )
    monkeypatch.setattr(dbpedia, "get_film_details", lambda _: details)

    result = fetch.fetch_film("Interstellar")

    assert result.status == "partial"
    assert result.data is not None
    assert result.data.dbpedia is details
    assert result.data.sources == ("wikidata", "dbpedia")
    assert result.warning == "Certaines informations DBpedia n'ont pas pu être lues"
    assert result.family is None


def test_real_interstellar_payload_fetches_with_both_sources_and_warning(monkeypatch):
    qid = "Q13417189"
    candidate = make_candidate(qid=qid, label="Interstellar", year=2014)
    wikidata_details = make_wikidata_details(qid=qid, label="Interstellar")
    monkeypatch.setattr(wikidata, "search_films", lambda _: [candidate])
    monkeypatch.setattr(
        wikidata,
        "get_film_details",
        lambda _qid, *, fallback_label: wikidata_details,
    )
    monkeypatch.setattr(
        dbpedia,
        "find_film_resource",
        lambda _qid: "http://dbpedia.org/resource/Interstellar_(film)",
    )
    monkeypatch.setattr(
        dbpedia,
        "query_sparql",
        lambda _name, _replacements, *, endpoint: load_fixture(
            "reelle_dbpedia_interstellar.json"
        ),
    )
    dbpedia_details = dbpedia.get_film_details(qid)
    monkeypatch.setattr(
        dbpedia,
        "get_film_details",
        lambda _qid: dbpedia_details,
    )

    result = fetch.fetch_film("Interstellar", selected_qid=qid)

    assert result.status == "partial"
    assert result.data is not None
    assert result.data.sources == ("wikidata", "dbpedia")
    assert result.data.dbpedia is dbpedia_details
    assert result.warning == "Certaines informations DBpedia n'ont pas pu être lues"


def test_unexpected_dbpedia_structure_is_reported_as_source_error(monkeypatch):
    install_wikidata_success(monkeypatch)

    def fail_dbpedia(qid):
        raise InvalidSparqlResponseError("Structure SPARQL invalide.")

    monkeypatch.setattr(dbpedia, "get_film_details", fail_dbpedia)

    result = fetch.fetch_film("Inception")

    assert result.status == "partial"
    assert result.data is not None
    assert result.data.sources == ("wikidata",)
    assert result.family == "invalid_response"
    assert result.issue_source == "dbpedia"


def test_empty_search_returns_a_french_no_result_status(monkeypatch):
    monkeypatch.setattr(wikidata, "search_films", lambda _: [])
    monkeypatch.setattr(
        wikidata,
        "get_film_details",
        lambda *args, **kwargs: pytest.fail("Aucun détail sans résultat."),
    )
    monkeypatch.setattr(
        dbpedia,
        "get_film_details",
        lambda _: pytest.fail("Aucun appel DBpedia sans résultat Wikidata."),
    )

    result = fetch.fetch_film("Titre inexistant")

    assert result.status == "empty"
    assert result.data is None
    assert result.family == "empty"
    assert result.issue_source == "wikidata"
    assert "Aucun film" in result.warning


def test_ambiguous_search_waits_for_explicit_film_selection(monkeypatch):
    candidates = [make_candidate(), make_candidate("Q60834962", "Dune")]
    install_wikidata_success(monkeypatch, candidates)
    monkeypatch.setattr(
        wikidata,
        "get_film_details",
        lambda *args, **kwargs: pytest.fail("Un choix explicite est requis."),
    )
    monkeypatch.setattr(
        dbpedia,
        "get_film_details",
        lambda _: pytest.fail("DBpedia attend le choix Wikidata."),
    )

    result = fetch.fetch_film("film ambigu")

    assert result.status == "selection_required"
    assert result.data is None
    assert result.candidates == tuple(candidates)
    assert "choisissez-en un" in result.warning


def test_person_search_loads_light_film_list_and_dbpedia_for_selected_person(
    monkeypatch,
):
    candidate = make_person_candidate()
    film = PersonFilm(
        film=WikidataEntity(qid="Q25188", label="Inception"),
        year=2010,
        release_date="2010-07-08T00:00:00Z",
    )
    dbpedia_details = DBpediaPersonDetails(
        resource_uri="http://dbpedia.org/resource/Christopher_Nolan",
        description_fr=("Réalisateur britannique.",),
        description_en=("British filmmaker.",),
    )
    calls = []
    monkeypatch.setattr(
        wikidata,
        "search_people",
        lambda name, role: (calls.append(("search", name, role)) or (candidate,)),
    )
    monkeypatch.setattr(
        wikidata,
        "get_person_films",
        lambda qid, role: (
            calls.append(("films", qid, role)) or (film,)
        ),
    )
    monkeypatch.setattr(
        wikidata,
        "get_person_film_total",
        lambda qid, role: (
            calls.append(("total", qid, role))
            or PersonFilmTotal(value=1, is_lower_bound=False)
        ),
    )
    monkeypatch.setattr(
        dbpedia,
        "get_person_details",
        lambda qid: calls.append(("dbpedia", qid)) or dbpedia_details,
    )
    monkeypatch.setattr(
        wikidata,
        "get_film_details",
        lambda *_args, **_kwargs: pytest.fail(
            "La recherche par personne ne charge pas les détails complets des films."
        ),
    )

    result = fetch.fetch_person("Christopher Nolan", "Réalisateur")

    assert result.status == "success"
    assert result.data is not None
    assert result.data.candidate == candidate
    assert result.data.films == (film,)
    assert result.data.total_films == PersonFilmTotal(value=1, is_lower_bound=False)
    assert result.data.dbpedia == dbpedia_details
    assert result.data.sources == ("wikidata", "dbpedia")
    assert calls == [
        ("search", "Christopher Nolan", "Réalisateur"),
        ("films", "Q25191", "Réalisateur"),
        ("total", "Q25191", "Réalisateur"),
        ("dbpedia", "Q25191"),
    ]


def test_person_search_waits_for_homonym_selection(monkeypatch):
    candidates = (
        make_person_candidate(),
        make_person_candidate("Q141597709", "Christopher Nolan (homonyme)"),
    )
    monkeypatch.setattr(wikidata, "search_people", lambda *_args: candidates)
    monkeypatch.setattr(
        wikidata,
        "get_person_films",
        lambda *_args: pytest.fail("Aucun film avant le choix du candidat."),
    )

    result = fetch.fetch_person("Christopher Nolan", "Réalisateur")

    assert result.status == "selection_required"
    assert result.candidates == candidates
    assert result.data is None


def test_person_candidate_loading_skips_repeat_search_and_validation(monkeypatch):
    candidate = make_person_candidate()
    monkeypatch.setattr(
        wikidata,
        "search_people",
        lambda *_args: pytest.fail("La sélection ne relance pas la recherche."),
    )
    monkeypatch.setattr(wikidata, "get_person_films", lambda *_args: ())
    monkeypatch.setattr(
        wikidata,
        "get_person_film_total",
        lambda *_args: PersonFilmTotal(value=0, is_lower_bound=False),
    )
    monkeypatch.setattr(dbpedia, "get_person_details", lambda _qid: None)

    result = fetch.fetch_person_candidate(candidate, "Réalisateur")

    assert result.status == "partial"
    assert result.data is not None
    assert result.data.candidate == candidate


def test_person_total_failure_keeps_light_graph_data_and_stops_before_dbpedia(
    monkeypatch,
):
    candidate = make_person_candidate()
    film = PersonFilm(
        film=WikidataEntity(qid="Q25188", label="Inception"),
        year=2010,
        release_date="2010-07-08T00:00:00Z",
    )
    monkeypatch.setattr(wikidata, "get_person_films", lambda *_args: (film,))
    monkeypatch.setattr(
        wikidata,
        "get_person_film_total",
        lambda *_args: (_ for _ in ()).throw(HttpResponseError(429, "HTTP 429")),
    )
    monkeypatch.setattr(
        dbpedia,
        "get_person_details",
        lambda _qid: pytest.fail("Aucune requête DBpedia après un 429 Wikidata."),
    )

    result = fetch.fetch_person_candidate(candidate, "Réalisateur")

    assert result.status == "partial"
    assert result.data is not None
    assert result.data.films == (film,)
    assert result.data.total_films is None
    assert result.data.sources == ("wikidata",)
    assert result.family == "http"
    assert result.http_status_code == 429
