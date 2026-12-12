"""Fusion prudente des données Wikidata et DBpedia."""

from __future__ import annotations

from typing import TypeGuard
from urllib.parse import unquote, urlsplit

from cinegraph.dbpedia import DBpediaFilmDetails, DBpediaPerson
from cinegraph.models import (
    FilmData,
    MergedEntity,
    MergedFilm,
    MergedPerson,
    Person,
    SourceName,
    SourcedValue,
)
from cinegraph.sparql_client import validate_qid
from cinegraph.wikidata import WikidataEntity

_DBPEDIA_RESOURCE_PREFIX = "/resource/"
_SOURCE_ORDER: tuple[SourceName, ...] = ("wikidata", "dbpedia")


def _has_text(value: str | None) -> TypeGuard[str]:
    return isinstance(value, str) and bool(value.strip())


def _dbpedia_resource_name(uri: str) -> str:
    try:
        parts = urlsplit(uri)
    except ValueError as exc:
        raise ValueError(f"URI de ressource DBpedia invalide : {uri!r}") from exc
    if (
        parts.scheme != "http"
        or parts.netloc != "dbpedia.org"
        or not parts.path.startswith(_DBPEDIA_RESOURCE_PREFIX)
        or parts.query
        or parts.fragment
        or any(
            character.isspace() or character in '<>"{}|^`\\'
            for character in uri
        )
    ):
        raise ValueError(f"URI de ressource DBpedia invalide : {uri!r}")

    resource_name = unquote(parts.path[len(_DBPEDIA_RESOURCE_PREFIX) :])
    if not _has_text(resource_name):
        raise ValueError(f"URI de ressource DBpedia invalide : {uri!r}")
    return resource_name


def _merge_wikidata_person(
    people_by_id: dict[str, MergedPerson],
    person: Person,
    role: str,
) -> None:
    if not _has_text(person.qid) or not _has_text(person.label):
        return
    qid = validate_qid(person.qid)
    entity_id = f"wd:{qid}"
    existing = people_by_id.get(entity_id)
    dbpedia_uris = (
        (person.dbpedia_uri,)
        if _has_text(person.dbpedia_uri)
        else ()
    )
    if existing is None:
        people_by_id[entity_id] = MergedPerson(
            id=entity_id,
            label=person.label,
            type="Personne",
            sources=(person.source,),
            qid=qid,
            dbpedia_uri=person.dbpedia_uri if dbpedia_uris else None,
            dbpedia_uris=dbpedia_uris,
            roles=(role,),
        )
        return

    merged_uris = tuple(dict.fromkeys(existing.dbpedia_uris + dbpedia_uris))
    people_by_id[entity_id] = MergedPerson(
        id=entity_id,
        label=existing.label,
        type=existing.type,
        sources=tuple(
            source
            for source in _SOURCE_ORDER
            if source in existing.sources or source == person.source
        ),
        qid=qid,
        dbpedia_uri=existing.dbpedia_uri or (merged_uris[0] if merged_uris else None),
        dbpedia_uris=merged_uris,
        details=existing.details,
        roles=tuple(dict.fromkeys(existing.roles + (role,))),
    )


def _merge_dbpedia_person(
    people_by_id: dict[str, MergedPerson],
    person: DBpediaPerson,
    role: str,
) -> None:
    if not _has_text(person.uri):
        return
    resource_name = _dbpedia_resource_name(person.uri)
    qid = validate_qid(person.qid) if _has_text(person.qid) else None
    entity_id = f"wd:{qid}" if qid is not None else f"db:{resource_name}"
    display_label = resource_name.replace("_", " ")
    if not _has_text(display_label):
        return

    existing = people_by_id.get(entity_id)
    if existing is None:
        people_by_id[entity_id] = MergedPerson(
            id=entity_id,
            label=display_label,
            type="Personne",
            sources=("dbpedia",),
            qid=qid,
            dbpedia_uri=person.uri,
            dbpedia_uris=(person.uri,),
            roles=(role,),
        )
        return

    merged_uris = tuple(dict.fromkeys(existing.dbpedia_uris + (person.uri,)))
    people_by_id[entity_id] = MergedPerson(
        id=entity_id,
        label=existing.label,
        type=existing.type,
        sources=tuple(
            source
            for source in _SOURCE_ORDER
            if source in existing.sources or source == "dbpedia"
        ),
        qid=existing.qid or qid,
        dbpedia_uri=existing.dbpedia_uri or person.uri,
        dbpedia_uris=merged_uris,
        details=existing.details,
        roles=tuple(dict.fromkeys(existing.roles + (role,))),
    )


def _merge_wikidata_entities(
    entities: tuple[WikidataEntity, ...],
    entity_type: str,
) -> tuple[MergedEntity, ...]:
    merged: dict[str, MergedEntity] = {}
    for entity in entities:
        if not _has_text(entity.qid) or not _has_text(entity.label):
            continue
        qid = validate_qid(entity.qid)
        entity_id = f"wd:{qid}"
        merged.setdefault(
            entity_id,
            MergedEntity(
                id=entity_id,
                label=entity.label,
                type=entity_type,
                sources=("wikidata",),
                qid=qid,
            ),
        )
    return tuple(merged.values())


def _merged_values(
    wikidata_data: FilmData,
    dbpedia_data: DBpediaFilmDetails | None,
) -> tuple[SourcedValue, ...]:
    values: list[SourcedValue] = []
    if wikidata_data.year is not None:
        values.append(
            SourcedValue(
                field="year",
                value=str(wikidata_data.year),
                source="wikidata",
            )
        )
    if _has_text(wikidata_data.release_date):
        values.append(
            SourcedValue(
                field="release_date",
                value=wikidata_data.release_date,
                source="wikidata",
            )
        )

    if dbpedia_data is not None:
        for language, descriptions in (
            ("fr", dbpedia_data.description_fr),
            ("en", dbpedia_data.description_en),
        ):
            for description in descriptions:
                if _has_text(description):
                    values.append(
                        SourcedValue(
                            field="description",
                            value=description,
                            source="dbpedia",
                            language=language,
                        )
                    )
        for runtime in dbpedia_data.runtimes:
            if _has_text(runtime.value):
                values.append(
                    SourcedValue(
                        field="runtime",
                        value=runtime.value,
                        source="dbpedia",
                        unit=runtime.unit if _has_text(runtime.unit) else None,
                        value_type=runtime.value_type,
                        datatype=runtime.datatype,
                    )
                )

    return tuple(dict.fromkeys(values))


def merge_film(
    wikidata_data: FilmData,
    dbpedia_data: DBpediaFilmDetails | None,
) -> MergedFilm:
    """Complète les données Wikidata sans remplacer de valeur par DBpedia."""
    qid = validate_qid(wikidata_data.film.qid)
    dbpedia_uri: str | None = None
    dbpedia_uris: tuple[str, ...] = ()
    if dbpedia_data is not None:
        dbpedia_qid = dbpedia_data.wikidata_qid
        if not _has_text(dbpedia_qid) or validate_qid(dbpedia_qid) != qid:
            raise ValueError(
                "La ressource DBpedia doit porter le même QID confirmé par "
                "`owl:sameAs` que le film Wikidata."
            )
        _dbpedia_resource_name(dbpedia_data.resource_uri)
        dbpedia_uri = dbpedia_data.resource_uri
        dbpedia_uris = (dbpedia_uri,)

    people_by_id: dict[str, MergedPerson] = {}
    for person in wikidata_data.directors:
        _merge_wikidata_person(people_by_id, person, "réalisateur")
    for person in wikidata_data.producers:
        _merge_wikidata_person(people_by_id, person, "producteur")
    for person in wikidata_data.actors:
        _merge_wikidata_person(people_by_id, person, "acteur")

    if dbpedia_data is not None:
        for person in dbpedia_data.directors:
            _merge_dbpedia_person(people_by_id, person, "réalisateur")
        for person in dbpedia_data.producers:
            _merge_dbpedia_person(people_by_id, person, "producteur")
        for person in dbpedia_data.actors:
            _merge_dbpedia_person(people_by_id, person, "acteur")

    def people_for_role(role: str) -> tuple[MergedPerson, ...]:
        return tuple(person for person in people_by_id.values() if role in person.roles)

    year = wikidata_data.year
    label = (
        wikidata_data.film.label
        if _has_text(wikidata_data.film.label)
        else qid
    )
    return MergedFilm(
        id=f"wd:{qid}",
        label=label,
        type="Film",
        sources=("wikidata", "dbpedia") if dbpedia_data is not None else ("wikidata",),
        qid=qid,
        dbpedia_uri=dbpedia_uri,
        dbpedia_uris=dbpedia_uris,
        details=_merged_values(wikidata_data, dbpedia_data),
        year=year,
        release_date=(
            wikidata_data.release_date
            if _has_text(wikidata_data.release_date)
            else None
        ),
        directors=people_for_role("réalisateur"),
        producers=people_for_role("producteur"),
        actors=people_for_role("acteur"),
        genres=_merge_wikidata_entities(wikidata_data.genres, "Genre"),
        countries=_merge_wikidata_entities(wikidata_data.countries, "Pays"),
    )


def merge_film_data(film_data: FilmData) -> MergedFilm:
    """Fusionne un résultat de `fetch_film` en conservant ses sources séparées."""
    return merge_film(film_data, film_data.dbpedia)
