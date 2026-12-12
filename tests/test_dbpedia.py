import pytest
from rdflib.plugins.sparql.parser import parseQuery

from cinegraph import dbpedia
from cinegraph.config import (
    DBPEDIA_ENDPOINT,
    WIKIDATA_ENDPOINT,
)
from cinegraph.sparql_client import (
    ConnectionFailureError,
    HttpResponseError,
    InvalidJsonResponseError,
    InvalidSparqlResponseError,
    ReadTimeoutError,
    load_query_template,
)
from tests.fixture_utils import load_fixture


SITELINKS = load_fixture("reelle_wikidata_sitelinks_en.json")
_CACHED_FIND_FILM_RESOURCE = dbpedia._find_film_resource_cached
_CACHED_FIND_PERSON_RESOURCE = dbpedia._find_person_resource_cached


@pytest.fixture(autouse=True)
def clear_film_resource_cache():
    _CACHED_FIND_FILM_RESOURCE.clear()
    _CACHED_FIND_PERSON_RESOURCE.clear()
    yield
    _CACHED_FIND_FILM_RESOURCE.clear()
    _CACHED_FIND_PERSON_RESOURCE.clear()


def test_properties_query_contains_only_confirmed_predicates():
    query = load_query_template(
        "dbpedia_properties.rq",
        {"__DBPEDIA_RESOURCE__": "<http://dbpedia.org/resource/Inception>"},
    )

    for property_name in (
        "dbo:description",
        "<http://dbpedia.org/ontology/Work/runtime>",
        "dbo:runtime",
        "dbo:director",
        "dbo:producer",
        "dbo:starring",
    ):
        assert property_name in query
    for excluded_property in (
        "rdfs:label",
        "dbo:abstract",
        "dbo:releaseDate",
        "dbp:",
    ):
        assert excluded_property not in query
    parseQuery(query)


def sparql_payload(bindings):
    return {"results": {"bindings": bindings}}


def uri_term(value):
    return {"type": "uri", "value": value}


def test_sitelink_candidates_match_exact_inception_and_dune_fixtures(monkeypatch):
    exact_fixtures = {
        "Q25188": load_fixture("reelle_dbpedia_sameas_exact_Q25188.json"),
        "Q60834962": load_fixture("reelle_dbpedia_sameas_exact_Q60834962.json"),
    }
    calls = []

    def fake_query(name, replacements=None, *, endpoint):
        calls.append((name, replacements, endpoint))
        if name == "wikidata_sitelinks_en.rq":
            return SITELINKS
        if name == "dbpedia_sameas_exact.rq":
            qid = replacements["__WIKIDATA_ENTITY_URI__"].rsplit("/", 1)[-1].strip(
                "<>"
            )
            return exact_fixtures[qid]
        pytest.fail(f"Requête inattendue : {name}")

    monkeypatch.setattr(dbpedia, "query_sparql", fake_query)

    assert dbpedia.find_film_resource("Q25188") == (
        "http://dbpedia.org/resource/Inception"
    )
    assert dbpedia.find_film_resource("Q60834962") == (
        "http://dbpedia.org/resource/Dune_(2021_film)"
    )
    assert [call[0] for call in calls] == [
        "wikidata_sitelinks_en.rq",
        "dbpedia_sameas_exact.rq",
        "wikidata_sitelinks_en.rq",
        "dbpedia_sameas_exact.rq",
    ]
    assert [call[2] for call in calls] == [
        WIKIDATA_ENDPOINT,
        DBPEDIA_ENDPOINT,
        WIKIDATA_ENDPOINT,
        DBPEDIA_ENDPOINT,
    ]


def test_film_resource_discovery_is_cached_by_qid(monkeypatch):
    calls = []

    def fake_query(name, replacements=None, *, endpoint):
        calls.append(name)
        if name == "wikidata_sitelinks_en.rq":
            return SITELINKS
        if name == "dbpedia_sameas_exact.rq":
            return load_fixture("reelle_dbpedia_sameas_exact_Q25188.json")
        pytest.fail(f"Requête inattendue : {name}")

    monkeypatch.setattr(dbpedia, "query_sparql", fake_query)

    first = dbpedia.find_film_resource("Q25188")
    second = dbpedia.find_film_resource("Q25188")

    assert first == second == "http://dbpedia.org/resource/Inception"
    assert calls == ["wikidata_sitelinks_en.rq", "dbpedia_sameas_exact.rq"]


@pytest.mark.parametrize(
    "error",
    [
        HttpResponseError(502, "HTTP 502"),
        HttpResponseError(429, "HTTP 429"),
        ReadTimeoutError("timeout"),
        InvalidJsonResponseError("JSON invalide"),
        InvalidSparqlResponseError("SPARQL invalide"),
    ],
)
def test_film_resource_discovery_never_caches_errors(monkeypatch, error):
    calls = []

    def fail_query(*_args, **_kwargs):
        calls.append(True)
        raise error

    monkeypatch.setattr(dbpedia, "query_sparql", fail_query)

    for _ in range(2):
        with pytest.raises(type(error)):
            dbpedia.find_film_resource("Q777777")

    assert len(calls) == 2


def test_person_resource_discovery_requires_exact_sameas_and_is_cached(monkeypatch):
    calls = []

    def fake_query(name, replacements=None, *, endpoint):
        calls.append((name, replacements, endpoint))
        assert name == "dbpedia_person_lookup.rq"
        assert replacements == {
            "__WIKIDATA_ENTITY_URI__": (
                "<http://www.wikidata.org/entity/Q25191>"
            )
        }
        return sparql_payload(
            [
                {
                    "resource": uri_term(
                        "http://dbpedia.org/resource/Christopher_Nolan"
                    ),
                    "wikidataUri": uri_term(
                        "http://www.wikidata.org/entity/Q25191"
                    ),
                }
            ]
        )

    monkeypatch.setattr(dbpedia, "query_sparql", fake_query)

    expected = "http://dbpedia.org/resource/Christopher_Nolan"
    assert dbpedia.find_person_resource("Q25191") == expected
    assert dbpedia.find_person_resource("Q25191") == expected
    assert len(calls) == 1
    assert calls[0][2] == DBPEDIA_ENDPOINT


def test_person_resource_discovery_rejects_ambiguous_sameas_results(monkeypatch):
    monkeypatch.setattr(
        dbpedia,
        "query_sparql",
        lambda *_args, **_kwargs: sparql_payload(
            [
                {
                    "resource": uri_term(
                        "http://dbpedia.org/resource/Christopher_Nolan"
                    ),
                    "wikidataUri": uri_term(
                        "http://www.wikidata.org/entity/Q25191"
                    ),
                },
                {
                    "resource": uri_term(
                        "http://dbpedia.org/resource/Another_Nolan"
                    ),
                    "wikidataUri": uri_term(
                        "http://www.wikidata.org/entity/Q25191"
                    ),
                },
            ]
        ),
    )

    assert dbpedia.find_person_resource("Q25191") is None


@pytest.mark.parametrize(
    "error",
    [
        HttpResponseError(502, "HTTP 502"),
        HttpResponseError(429, "HTTP 429"),
        ReadTimeoutError("timeout"),
        InvalidJsonResponseError("JSON invalide"),
        InvalidSparqlResponseError("SPARQL invalide"),
    ],
)
def test_person_resource_discovery_never_caches_errors(monkeypatch, error):
    calls = []

    def fail_query(*_args, **_kwargs):
        calls.append(True)
        raise error

    monkeypatch.setattr(dbpedia, "query_sparql", fail_query)

    for _ in range(2):
        with pytest.raises(type(error)):
            dbpedia.find_person_resource("Q25191")

    assert len(calls) == 2


def test_person_details_keep_french_and_english_descriptions(monkeypatch):
    resource_uri = "http://dbpedia.org/resource/Christopher_Nolan"
    calls = []

    def fake_query(name, replacements=None, *, endpoint):
        calls.append((name, replacements, endpoint))
        return sparql_payload(
            [
                {
                    "resource": uri_term(resource_uri),
                    "description": {
                        "type": "literal",
                        "value": "Réalisateur britannique.",
                        "xml:lang": "fr",
                    },
                    "language": {"type": "literal", "value": "fr"},
                },
                {
                    "resource": uri_term(resource_uri),
                    "description": {
                        "type": "literal",
                        "value": "British filmmaker.",
                        "xml:lang": "en",
                    },
                    "language": {"type": "literal", "value": "en"},
                },
            ]
        )

    monkeypatch.setattr(dbpedia, "find_person_resource", lambda _qid: resource_uri)
    monkeypatch.setattr(dbpedia, "query_sparql", fake_query)

    details = dbpedia.get_person_details("Q25191")

    assert details is not None
    assert details.resource_uri == resource_uri
    assert details.description_fr == ("Réalisateur britannique.",)
    assert details.description_en == ("British filmmaker.",)
    assert calls == [
        (
            "dbpedia_person_properties.rq",
            {"__DBPEDIA_RESOURCE__": f"<{resource_uri}>"},
            DBPEDIA_ENDPOINT,
        )
    ]


def test_amelie_decodes_sitelink_and_uses_unique_dbo_film_fallback(monkeypatch):
    calls = []

    def fake_query(name, replacements=None, *, endpoint):
        calls.append((name, replacements, endpoint))
        if name == "wikidata_sitelinks_en.rq":
            return SITELINKS
        if name == "dbpedia_sameas_exact.rq":
            return load_fixture("reelle_dbpedia_sameas_exact_Q484048.json")
        if name == "dbpedia_sameas_film_fallback.rq":
            return load_fixture("reelle_dbpedia_sameas_film_fallback_Q484048.json")
        pytest.fail(f"Requête inattendue : {name}")

    monkeypatch.setattr(dbpedia, "query_sparql", fake_query)

    assert dbpedia.find_film_resource("Q484048") == (
        "http://dbpedia.org/resource/Amélie"
    )
    exact_call = next(call for call in calls if call[0] == "dbpedia_sameas_exact.rq")
    assert exact_call[1]["__DBPEDIA_RESOURCE__"] == (
        "<http://dbpedia.org/resource/Amélie>"
    )


def test_inception_details_keep_only_confirmed_properties_and_link_people(monkeypatch):
    responses = {
        "wikidata_sitelinks_en.rq": SITELINKS,
        "dbpedia_sameas_exact.rq": load_fixture(
            "reelle_dbpedia_sameas_exact_Q25188.json"
        ),
        "dbpedia_properties.rq": load_fixture(
            "reelle_dbpedia_properties_inception_corrigee.json"
        ),
        "dbpedia_person_sameas.rq": load_fixture(
            "reelle_dbpedia_person_sameas_inception.json"
        ),
    }
    calls = []

    def fake_query(name, replacements=None, *, endpoint):
        calls.append((name, replacements, endpoint))
        return responses[name]

    monkeypatch.setattr(dbpedia, "query_sparql", fake_query)

    details = dbpedia.get_film_details("Q25188")

    assert details is not None
    assert details.resource_uri == "http://dbpedia.org/resource/Inception"
    assert details.wikidata_qid == "Q25188"
    assert details.description_fr == (
        "film de Christopher Nolan, sorti en 2010",
    )
    assert details.description_en == ("2010 film directed by Christopher Nolan",)
    assert details.runtimes == (
        dbpedia.DBpediaDuration(
            value="148.0",
            unit="minute",
            value_type="number",
            datatype="http://dbpedia.org/datatype/minute",
        ),
        dbpedia.DBpediaDuration(
            value="8880.0",
            unit=None,
            value_type="number",
            datatype="http://www.w3.org/2001/XMLSchema#double",
        ),
    )
    assert [(person.uri, person.qid) for person in details.directors] == [
        ("http://dbpedia.org/resource/Christopher_Nolan", "Q25191")
    ]
    assert [(person.uri, person.qid) for person in details.producers] == [
        ("http://dbpedia.org/resource/Christopher_Nolan", "Q25191"),
        ("http://dbpedia.org/resource/Emma_Thomas", None),
    ]
    assert len(details.actors) == 9
    assert all(person.qid is not None for person in details.actors)
    assert [call[0] for call in calls] == [
        "wikidata_sitelinks_en.rq",
        "dbpedia_sameas_exact.rq",
        "dbpedia_properties.rq",
        "dbpedia_person_sameas.rq",
    ]
    person_call = calls[-1]
    assert person_call[2] == DBPEDIA_ENDPOINT
    assert "<http://dbpedia.org/resource/Emma_Thomas>" in person_call[1][
        "__DBPEDIA_PERSON_URI_VALUES__"
    ]


def test_ambiguous_fallback_is_rejected(monkeypatch):
    fallback = sparql_payload(
        [
            {
                "resource": uri_term("http://dbpedia.org/resource/Film_A"),
                "wikidataUri": uri_term("http://www.wikidata.org/entity/Q800001"),
            },
            {
                "resource": uri_term("http://dbpedia.org/resource/Film_B"),
                "wikidataUri": uri_term("http://www.wikidata.org/entity/Q800001"),
            },
        ]
    )

    def fake_query(name, replacements=None, *, endpoint):
        if name == "wikidata_sitelinks_en.rq":
            return sparql_payload([])
        if name == "dbpedia_sameas_film_fallback.rq":
            return fallback
        pytest.fail(f"Requête inattendue : {name}")

    monkeypatch.setattr(dbpedia, "query_sparql", fake_query)
    assert dbpedia.find_film_resource("Q800001") is None


def test_missing_sameas_returns_none_without_querying_properties(monkeypatch):
    calls = []

    def fake_query(name, replacements=None, *, endpoint):
        calls.append(name)
        if name == "wikidata_sitelinks_en.rq":
            return SITELINKS
        if name == "dbpedia_sameas_exact.rq":
            return load_fixture("reelle_dbpedia_sameas_exact_Q484048.json")
        if name == "dbpedia_sameas_film_fallback.rq":
            return sparql_payload([])
        pytest.fail(f"Requête inattendue : {name}")

    monkeypatch.setattr(dbpedia, "query_sparql", fake_query)
    assert dbpedia.get_film_details("Q484048") is None
    assert "dbpedia_properties.rq" not in calls


def test_absent_film_properties_return_empty_values(monkeypatch):
    responses = {
        "wikidata_sitelinks_en.rq": SITELINKS,
        "dbpedia_sameas_exact.rq": load_fixture(
            "reelle_dbpedia_sameas_exact_Q25188.json"
        ),
        "dbpedia_properties.rq": sparql_payload([]),
    }

    def fake_query(name, replacements=None, *, endpoint):
        return responses[name]

    monkeypatch.setattr(dbpedia, "query_sparql", fake_query)
    details = dbpedia.get_film_details("Q25188")

    assert details is not None
    assert details.description_fr == ()
    assert details.description_en == ()
    assert details.runtimes == ()
    assert details.directors == ()
    assert details.producers == ()
    assert details.actors == ()


def test_real_interstellar_response_tolerates_mis_typed_details():
    properties = dbpedia._parse_film_properties(
        load_fixture("reelle_dbpedia_interstellar.json")
    )

    assert properties.directors == ()
    assert properties.producers == ()
    assert properties.actors == ()
    assert properties.runtimes == ()
    assert properties.description_fr == ()
    assert properties.description_en == ()
    assert properties.warnings == (
        "http://dbpedia.org/ontology/Work/runtime",
        "http://dbpedia.org/ontology/description",
        "http://dbpedia.org/ontology/director",
        "http://dbpedia.org/ontology/producer",
        "http://dbpedia.org/ontology/runtime",
        "http://dbpedia.org/ontology/starring",
    )


def test_real_interstellar_sameas_response_confirms_exact_qid(monkeypatch):
    response = load_fixture("reelle_dbpedia_sameas_interstellar.json")
    monkeypatch.setattr(dbpedia, "query_sparql", lambda *args, **kwargs: response)

    assert dbpedia._has_exact_sameas(
        "http://dbpedia.org/resource/Interstellar_(film)",
        "Q13417189",
    )


def test_real_interstellar_details_keep_dbpedia_source_data(monkeypatch):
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

    details = dbpedia.get_film_details("Q13417189")

    assert details is not None
    assert details.resource_uri == "http://dbpedia.org/resource/Interstellar_(film)"
    assert details.wikidata_qid == "Q13417189"
    assert details.warnings
    assert details.directors == ()
    assert details.producers == ()
    assert details.actors == ()
    assert details.runtimes == ()


def test_literal_for_person_uri_field_is_ignored_without_creating_a_resource():
    properties = dbpedia._parse_film_properties(
        sparql_payload(
            [
                {
                    "property": uri_term(
                        "http://dbpedia.org/ontology/director"
                    ),
                    "value": {
                        "type": "literal",
                        "xml:lang": "arz",
                        "value": "فيلم 2014",
                    },
                }
            ]
        )
    )

    assert properties.directors == ()
    assert properties.warnings == ("http://dbpedia.org/ontology/director",)


def test_uri_for_runtime_literal_field_is_ignored_with_warning():
    properties = dbpedia._parse_film_properties(
        sparql_payload(
            [
                {
                    "property": uri_term(
                        "http://dbpedia.org/ontology/runtime"
                    ),
                    "value": uri_term(
                        "http://dbpedia.org/resource/Interstellar_(film)"
                    ),
                }
            ]
        )
    )

    assert properties.runtimes == ()
    assert properties.warnings == ("http://dbpedia.org/ontology/runtime",)


def test_numeric_runtime_literal_keeps_declared_type_and_unit():
    properties = dbpedia._parse_film_properties(
        sparql_payload(
            [
                {
                    "property": uri_term(
                        "http://dbpedia.org/ontology/Work/runtime"
                    ),
                    "value": {
                        "type": "literal",
                        "datatype": "http://dbpedia.org/datatype/minute",
                        "value": "169.0",
                    },
                }
            ]
        )
    )

    assert properties.runtimes == (
        dbpedia.DBpediaDuration(
            value="169.0",
            unit="minute",
            value_type="number",
            datatype="http://dbpedia.org/datatype/minute",
        ),
    )
    assert properties.warnings == ()


def test_unexpected_sparql_structure_is_still_rejected():
    with pytest.raises(InvalidSparqlResponseError):
        dbpedia._parse_film_properties({"unexpected": "structure"})


@pytest.mark.parametrize(
    ("exception", "message"),
    [
        (ConnectionFailureError("connexion impossible"), "connexion impossible"),
        (ReadTimeoutError("délai de lecture"), "délai de lecture"),
        (HttpResponseError(503, "HTTP 503"), "HTTP 503"),
    ],
)
def test_sparql_network_and_http_errors_are_propagated(
    monkeypatch,
    exception,
    message,
):
    def fake_query(*args, **kwargs):
        raise exception

    monkeypatch.setattr(dbpedia, "query_sparql", fake_query)
    with pytest.raises(type(exception), match=message) as caught:
        dbpedia.find_film_resource("Q25188")
    assert caught.value is exception
