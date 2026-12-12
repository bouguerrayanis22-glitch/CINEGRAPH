from cinegraph import wikidata
from tests.fixture_utils import load_fixture


def test_reelle_person_metadata_identifies_human_class_and_professions():
    payload = load_fixture("reelle_wikidata_personnes_metadonnees.json")
    bindings = payload["results"]["bindings"]

    def value(binding, name):
        return binding.get(name, {}).get("value")

    def qid(uri):
        return uri.rsplit("/", 1)[-1] if uri else None

    people = {qid(value(binding, "person")) for binding in bindings}
    human_instances = {
        qid(value(binding, "instanceOf"))
        for binding in bindings
        if value(binding, "instanceOfLabelFr") == "être humain"
    }
    occupations = {
        qid(value(binding, "occupation"))
        for binding in bindings
        if value(binding, "person") == "http://www.wikidata.org/entity/Q25191"
        and value(binding, "occupationLabelFr")
        == "réalisateur ou réalisatrice de cinéma"
    }

    assert len(bindings) == 19
    assert people == {"Q25191", "Q38111"}
    assert human_instances == {"Q5"}
    assert occupations == {"Q2526255"}


def test_reelle_inception_search_and_candidate_responses():
    candidates = wikidata._parse_search_candidates(
        load_fixture("reelle_wbsearch_inception.json")
    )
    results = wikidata._parse_film_candidates(
        load_fixture("reelle_candidats_inception.json"),
        candidates,
        "Inception",
    )

    inception = next(result for result in results if result.film.qid == "Q25188")
    assert inception.film.label == "Inception"
    assert inception.year == 2010
    assert [(person.qid, person.label) for person in inception.directors] == [
        ("Q25191", "Christopher Nolan")
    ]


def test_reelle_inception_people_and_cast_responses():
    directors, producers = wikidata._parse_people(
        load_fixture("reelle_people_inception.json")
    )
    actors, total_actors = wikidata._parse_distribution(
        load_fixture("reelle_distribution_inception.json")
    )

    assert [(person.qid, person.label) for person in directors] == [
        ("Q25191", "Christopher Nolan")
    ]
    assert ("Q242951", "Emma Thomas") in {
        (person.qid, person.label) for person in producers
    }
    assert len(actors) == 20
    assert total_actors == 21
    assert all(actor.label != actor.qid for actor in actors)


def test_reelle_inception_genres_countries_and_release_date():
    genres = wikidata._parse_labeled_entities(
        load_fixture("reelle_genres_inception.json")
    )
    countries = wikidata._parse_labeled_entities(
        load_fixture("reelle_pays_inception.json")
    )
    release_date = wikidata._parse_release_date(
        load_fixture("reelle_date_sortie_inception.json")
    )

    assert [(entity.qid, entity.label) for entity in genres] == [
        ("Q1200678", "film ou téléfilm à énigme"),
        ("Q130232", "drame"),
        ("Q188473", "film et téléfilm d'action"),
        ("Q20656232", "film d'action de science-fiction"),
        ("Q2484376", "thriller"),
        ("Q319221", "film ou téléfilm d'aventure"),
        ("Q471839", "cinéma de science-fiction"),
        ("Q496523", "film ou téléfilm de casse"),
    ]
    assert [(entity.qid, entity.label) for entity in countries] == [
        ("Q145", "Royaume-Uni"),
        ("Q30", "États-Unis"),
    ]
    assert release_date == "2010-07-08T00:00:00Z"
