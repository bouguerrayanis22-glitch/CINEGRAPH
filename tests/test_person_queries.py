import pytest
from rdflib import Graph, Namespace
from rdflib.plugins.sparql.parser import parseQuery

from cinegraph import wikidata
from cinegraph.sparql_client import format_qid_values, load_query_template


def _uri(value):
    return {"type": "uri", "value": f"http://www.wikidata.org/entity/{value}"}


def _literal(value, language=None):
    term = {"type": "literal", "value": value}
    if language is not None:
        term["xml:lang"] = language
    return term


def _payload(bindings):
    return {"results": {"bindings": bindings}}


def _role_replacements(role_property):
    return {"__ROLE_PROPERTY__": role_property}


@pytest.mark.parametrize("role_property", ["wdt:P57", "wdt:P161", "wdt:P162"])
def test_person_validation_query_uses_human_and_existing_film_filter(role_property):
    query = load_query_template(
        "wikidata_personnes_validation.rq",
        {
            "__PERSON_QID_VALUES__": format_qid_values(["Q25191", "Q38111"]),
            **_role_replacements(role_property),
        },
    )
    parseQuery(query)

    assert "VALUES ?person { wd:Q25191 wd:Q38111 }" in query
    assert f"VALUES ?roleProperty {{ {role_property} }}" in query
    assert "?person wdt:P31 wd:Q5." in query
    assert "FILTER EXISTS" in query
    assert "?film wdt:P31/wdt:P279* wd:Q11424." in query
    assert all(
        f'LANG(?personLabel{language}) = "{language.lower()}"' in query
        for language in ("Fr", "En", "Mul")
    )
    assert "P106" not in query
    assert "LIMIT 50" in query


def test_dbpedia_person_templates_are_bounded_and_parse():
    lookup = load_query_template(
        "dbpedia_person_lookup.rq",
        {
            "__WIKIDATA_ENTITY_URI__": (
                "<http://www.wikidata.org/entity/Q25191>"
            )
        },
    )
    properties = load_query_template(
        "dbpedia_person_properties.rq",
        {
            "__DBPEDIA_RESOURCE__": (
                "<http://dbpedia.org/resource/Christopher_Nolan>"
            )
        },
    )
    parseQuery(lookup)
    parseQuery(properties)

    assert "owl:sameAs" in lookup
    assert 'LANG(?description) IN ("fr", "en")' in properties
    assert "LIMIT 2" in lookup
    assert "LIMIT 20" in properties


def test_search_people_validates_candidate_and_preserves_metadata(monkeypatch):
    calls = []
    monkeypatch.setattr(
        wikidata,
        "request_json",
        lambda *_args, **_kwargs: {
            "search": [{"id": "Q25191", "label": "Christopher Nolan"}]
        },
    )

    def fake_query(name, replacements=None):
        calls.append((name, replacements))
        return _payload(
            [
                {
                    "person": _uri("Q25191"),
                    "personLabelFr": _literal("Christopher Nolan", "fr"),
                    "birthYear": _literal("1970"),
                    "descriptionFr": _literal(
                        "Réalisateur britannique.",
                        "fr",
                    ),
                }
            ]
        )

    monkeypatch.setattr(wikidata, "query_sparql", fake_query)

    candidates = wikidata.search_people("Christopher Nolan", "Réalisateur")

    assert len(candidates) == 1
    assert candidates[0].person == wikidata.WikidataEntity(
        qid="Q25191",
        label="Christopher Nolan",
    )
    assert candidates[0].birth_year == 1970
    assert candidates[0].description == "Réalisateur britannique."
    assert candidates[0].description_language == "fr"
    assert calls == [
        (
            "wikidata_personnes_validation.rq",
            {
                "__PERSON_QID_VALUES__": "wd:Q25191",
                "__ROLE_PROPERTY__": "wdt:P57",
            },
        )
    ]


def test_person_film_parser_sorts_dated_first_and_keeps_undated_last(monkeypatch):
    calls = []

    def fake_query(name, replacements):
        calls.append((name, replacements))
        return _payload(
            [
                {
                    "film": _uri("Q100"),
                    "filmLabelEn": _literal("Latest film", "en"),
                    "releaseDate": _literal("2022-01-01T00:00:00Z"),
                },
                {
                    "film": _uri("Q101"),
                    "filmLabelFr": _literal("Sans date", "fr"),
                },
                {
                    "film": _uri("Q102"),
                    "filmLabelFr": _literal("Film ancien", "fr"),
                    "releaseDate": _literal("2010-01-01T00:00:00Z"),
                },
            ]
        )

    monkeypatch.setattr(wikidata, "query_sparql", fake_query)

    films = wikidata.get_person_films("Q38111", "Acteur")

    assert [(film.film.qid, film.film.label, film.year) for film in films] == [
        ("Q100", "Latest film", 2022),
        ("Q102", "Film ancien", 2010),
        ("Q101", "Sans date", None),
    ]
    assert calls == [
        (
            "wikidata_personne_films.rq",
            {
                "__PERSON_QID__": "wd:Q38111",
                "__ROLE_PROPERTY__": "wdt:P161",
            },
        )
    ]


def test_person_film_total_parses_twenty_plus_lower_bound(monkeypatch):
    monkeypatch.setattr(
        wikidata,
        "query_sparql",
        lambda *_args, **_kwargs: _payload([{"total": _literal("21")}]),
    )

    total = wikidata.get_person_film_total("Q38111", "Acteur")

    assert total.value == 21
    assert total.is_lower_bound is True
    assert total.display == "20+"


def test_person_films_query_limits_results_and_sorts_undated_films_last():
    query = load_query_template(
        "wikidata_personne_films.rq",
        {
            "__PERSON_QID__": "wd:Q38111",
            **_role_replacements("wdt:P161"),
        },
    )
    parseQuery(query)

    assert "VALUES ?person { wd:Q38111 }" in query
    assert "?film wdt:P31/wdt:P279* wd:Q11424." in query
    assert "?film wdt:P577 ?date." in query
    assert "(MIN(?date) AS ?releaseDate)" in query
    assert "ORDER BY DESC(BOUND(?releaseDate)) DESC(?releaseDate) ?film" in query
    assert query.count("LIMIT 20") == 2
    assert query.index("LIMIT 20") < query.index("OPTIONAL { ?film wdt:P577 ?date. }")
    assert all(
        f'LANG(?filmLabel{language}) = "{language.lower()}"' in query
        for language in ("Fr", "En", "Mul")
    )


@pytest.mark.parametrize(
    ("film_count", "reported_total"),
    [(0, 0), (17, 17), (20, 20), (21, 21), (40, 21)],
)
def test_person_film_total_is_exact_until_20_then_reports_20_plus(
    film_count,
    reported_total,
):
    query = load_query_template(
        "wikidata_personne_films_total.rq",
        {
            "__PERSON_QID__": "wd:Q38111",
            **_role_replacements("wdt:P161"),
        },
    )
    parseQuery(query)

    wikidata = Namespace("http://www.wikidata.org/entity/")
    direct_property = Namespace("http://www.wikidata.org/prop/direct/")
    graph = Graph()
    person = wikidata.Q38111
    for index in range(film_count):
        film = wikidata[f"TEST_FILM_{index}"]
        film_subclass = wikidata[f"TEST_FILM_SUBCLASS_{index}"]
        graph.add((film, direct_property.P161, person))
        graph.add((film, direct_property.P31, wikidata.Q11424))
        graph.add((film, direct_property.P31, film_subclass))
        graph.add((film_subclass, direct_property.P279, wikidata.Q11424))

    results = list(graph.query(query))

    assert len(results) == 1
    assert int(results[0]["total"]) == reported_total
    assert "SELECT DISTINCT ?film" in query
    assert "LIMIT 21" in query
    assert "?film wdt:P31/wdt:P279* wd:Q11424." in query
