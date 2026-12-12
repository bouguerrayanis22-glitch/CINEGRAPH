import pytest

from cinegraph.dbpedia import DBpediaDuration, DBpediaFilmDetails, DBpediaPerson
from cinegraph.merge import merge_film, merge_film_data
from cinegraph.models import FilmData, Person, SourcedValue
from cinegraph.wikidata import WikidataEntity


def make_wikidata_data(
    *,
    directors: tuple[Person, ...] | None = None,
    producers: tuple[Person, ...] = (),
    actors: tuple[Person, ...] = (),
    genres: tuple[WikidataEntity, ...] = (),
    countries: tuple[WikidataEntity, ...] = (),
    release_date: str | None = "2010-07-08T00:00:00Z",
) -> FilmData:
    return FilmData(
        film=WikidataEntity(qid="Q25188", label="Titre Wikidata"),
        year=2010,
        directors=tuple(
            directors
            if directors is not None
            else (Person(qid="Q25191", label="Directeur Wikidata", source="wikidata"),)
        ),
        producers=tuple(producers),
        actors=tuple(actors),
        total_actors=len(actors),
        genres=tuple(genres),
        countries=tuple(countries),
        release_date=release_date,
        dbpedia=None,
        sources=("wikidata",),
    )


def make_dbpedia_data(
    *,
    wikidata_qid: str | None = "Q25188",
    resource_uri: str = "http://dbpedia.org/resource/Inception",
    description_fr: tuple[str, ...] = ("Description française DBpedia",),
    description_en: tuple[str, ...] = ("English DBpedia description",),
    runtimes: tuple[DBpediaDuration, ...] = (
        DBpediaDuration(value="148.0", unit="minute"),
    ),
    directors: tuple[DBpediaPerson, ...] = (
        DBpediaPerson(
            uri="http://dbpedia.org/resource/Christopher_Nolan",
            qid="Q25191",
        ),
    ),
    producers: tuple[DBpediaPerson, ...] = (),
    actors: tuple[DBpediaPerson, ...] = (),
) -> DBpediaFilmDetails:
    return DBpediaFilmDetails(
        resource_uri=resource_uri,
        description_fr=tuple(description_fr),
        description_en=tuple(description_en),
        runtimes=tuple(runtimes),
        directors=tuple(directors),
        producers=tuple(producers),
        actors=tuple(actors),
        wikidata_qid=wikidata_qid,
    )


def test_fuses_film_and_completes_only_missing_wikidata_fields():
    wikidata_data = make_wikidata_data(
        directors=(
            Person(
                qid="Q25191",
                label="Nom conservé de Wikidata",
                source="wikidata",
            ),
        ),
        actors=(
            Person(
                qid="Q38111",
                label="Leonardo DiCaprio",
                source="wikidata",
            ),
        ),
    )
    dbpedia_data = make_dbpedia_data(
        producers=(
            DBpediaPerson(
                uri="http://dbpedia.org/resource/Emma_Thomas",
                qid="Q242951",
            ),
        ),
        actors=(
            DBpediaPerson(
                uri="http://dbpedia.org/resource/Leonardo_DiCaprio",
                qid="Q38111",
            ),
        ),
    )

    merged = merge_film(wikidata_data, dbpedia_data)

    assert merged.id == "wd:Q25188"
    assert merged.label == "Titre Wikidata"
    assert merged.qid == "Q25188"
    assert merged.dbpedia_uri == "http://dbpedia.org/resource/Inception"
    assert merged.dbpedia_uris == (merged.dbpedia_uri,)
    assert merged.sources == ("wikidata", "dbpedia")
    assert merged.release_date == "2010-07-08T00:00:00Z"
    assert SourcedValue(
        field="release_date",
        value="2010-07-08T00:00:00Z",
        source="wikidata",
    ) in merged.details
    assert SourcedValue(
        field="description",
        value="Description française DBpedia",
        source="dbpedia",
        language="fr",
    ) in merged.details
    assert SourcedValue(
        field="description",
        value="English DBpedia description",
        source="dbpedia",
        language="en",
    ) in merged.details
    assert SourcedValue(
        field="runtime",
        value="148.0",
        source="dbpedia",
        unit="minute",
    ) in merged.details

    director = merged.directors[0]
    assert director.id == "wd:Q25191"
    assert director.label == "Nom conservé de Wikidata"
    assert director.qid == "Q25191"
    assert director.dbpedia_uri == "http://dbpedia.org/resource/Christopher_Nolan"
    assert director.sources == ("wikidata", "dbpedia")
    assert merged.actors[0].id == "wd:Q38111"
    assert merged.actors[0].sources == ("wikidata", "dbpedia")
    additional_producer = merged.producers[0]
    assert additional_producer.id == "wd:Q242951"
    assert additional_producer.sources == ("dbpedia",)


def test_film_without_dbpedia_keeps_wikidata_only():
    wikidata_data = make_wikidata_data()

    merged = merge_film(wikidata_data, None)

    assert merged.id == "wd:Q25188"
    assert merged.sources == ("wikidata",)
    assert merged.dbpedia_uri is None
    assert merged.dbpedia_uris == ()
    assert all(value.source == "wikidata" for value in merged.details)
    assert merge_film_data(wikidata_data) == merged


def test_sameas_person_merges_by_qid_and_keeps_both_identifiers():
    wikidata_data = make_wikidata_data(
        directors=(
            Person(qid="Q25191", label="Christopher Nolan", source="wikidata"),
        )
    )
    dbpedia_data = make_dbpedia_data(
        directors=(
            DBpediaPerson(
                uri="http://dbpedia.org/resource/Christopher_Nolan",
                qid="Q25191",
            ),
        )
    )

    merged = merge_film(wikidata_data, dbpedia_data)
    director = merged.directors[0]

    assert director.id == "wd:Q25191"
    assert director.qid == "Q25191"
    assert director.dbpedia_uri == "http://dbpedia.org/resource/Christopher_Nolan"
    assert director.dbpedia_uris == (director.dbpedia_uri,)
    assert director.sources == ("wikidata", "dbpedia")


def test_same_name_without_sameas_remains_a_separate_dbpedia_entity():
    wikidata_data = make_wikidata_data(
        directors=(
            Person(qid="Q12345", label="Alex Smith", source="wikidata"),
        )
    )
    dbpedia_data = make_dbpedia_data(
        directors=(
            DBpediaPerson(
                uri="http://dbpedia.org/resource/Alex_Smith",
                qid=None,
            ),
        )
    )

    merged = merge_film(wikidata_data, dbpedia_data)

    assert [person.id for person in merged.directors] == [
        "wd:Q12345",
        "db:Alex_Smith",
    ]
    assert merged.directors[0].sources == ("wikidata",)
    assert merged.directors[1].label == "Alex Smith"
    assert merged.directors[1].qid is None
    assert merged.directors[1].dbpedia_uri == (
        "http://dbpedia.org/resource/Alex_Smith"
    )
    assert merged.directors[1].sources == ("dbpedia",)


def test_unlinked_person_display_label_uses_decoded_resource_name():
    wikidata_data = make_wikidata_data(directors=())
    dbpedia_data = make_dbpedia_data(
        directors=(
            DBpediaPerson(
                uri="http://dbpedia.org/resource/Am%C3%A9lie_Poulain",
                qid=None,
            ),
        )
    )

    merged = merge_film(wikidata_data, dbpedia_data)

    assert merged.directors[0].id == "db:Amélie_Poulain"
    assert merged.directors[0].label == "Amélie Poulain"
    assert merged.directors[0].dbpedia_uri == (
        "http://dbpedia.org/resource/Am%C3%A9lie_Poulain"
    )


def test_deduplicates_confirmed_ids_and_drops_blank_values():
    wikidata_data = make_wikidata_data(
        directors=(
            Person(qid="Q25191", label="Directeur", source="wikidata"),
            Person(qid="Q25191", label="Autre libellé", source="wikidata"),
            Person(qid="Q800001", label="   ", source="wikidata"),
        ),
        producers=(
            Person(qid="Q25191", label="Directeur", source="wikidata"),
        ),
        actors=(
            Person(qid="Q38111", label="Acteur", source="wikidata"),
            Person(qid="Q38111", label="Acteur bis", source="wikidata"),
        ),
        genres=(
            WikidataEntity(qid="Q130232", label="Genre"),
            WikidataEntity(qid="Q130232", label="Genre dupliqué"),
            WikidataEntity(qid="Q800010", label="  "),
        ),
        countries=(WikidataEntity(qid="Q30", label="Pays"),),
        release_date=" ",
    )
    dbpedia_data = make_dbpedia_data(
        description_fr=(" ", "", "Description", "Description"),
        description_en=(),
        runtimes=(
            DBpediaDuration(value="", unit="minute"),
            DBpediaDuration(value="  ", unit=None),
            DBpediaDuration(value="148.0", unit="minute"),
            DBpediaDuration(value="148.0", unit="minute"),
        ),
        directors=(
            DBpediaPerson(
                uri="http://dbpedia.org/resource/Christopher_Nolan",
                qid="Q25191",
            ),
            DBpediaPerson(
                uri="http://dbpedia.org/resource/Christopher_Nolan",
                qid="Q25191",
            ),
            DBpediaPerson(uri="", qid=None),
        ),
        actors=(
            DBpediaPerson(
                uri="http://dbpedia.org/resource/Leonardo_DiCaprio",
                qid="Q38111",
            ),
            DBpediaPerson(
                uri="http://dbpedia.org/resource/Leonardo_DiCaprio",
                qid="Q38111",
            ),
        ),
    )

    merged = merge_film(wikidata_data, dbpedia_data)

    assert len(merged.directors) == 1
    assert merged.directors[0].label == "Directeur"
    assert merged.directors[0].roles == ("réalisateur", "producteur")
    assert len(merged.actors) == 1
    assert len(merged.genres) == 1
    assert merged.release_date is None
    assert len(merged.details) == 3
    assert {value.field for value in merged.details} == {
        "description",
        "runtime",
        "year",
    }


def test_dbpedia_film_qid_must_match_before_fusion():
    with pytest.raises(ValueError, match="même QID confirmé"):
        merge_film(
            make_wikidata_data(),
            make_dbpedia_data(wikidata_qid="Q60834962"),
        )
