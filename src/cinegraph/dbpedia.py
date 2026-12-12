"""Accès prudent aux données DBpedia liées aux films Wikidata."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import unquote, urlsplit

import streamlit as st

from cinegraph.config import (
    DBPEDIA_DISCOVERY_CACHE_TTL_SECONDS,
    DBPEDIA_ENDPOINT,
    WIKIDATA_ENDPOINT,
)
from cinegraph.sparql_client import (
    InvalidSparqlResponseError,
    defer_request_progress,
    format_qid_values,
    query_sparql,
    sparql_bindings,
    uncached_json_responses,
    validate_qid,
)

_WIKIDATA_ENTITY_PREFIX = "http://www.wikidata.org/entity/"
_DBPEDIA_RESOURCE_PREFIX = "http://dbpedia.org/resource/"
_DBPEDIA_DATATYPE_PREFIX = "http://dbpedia.org/datatype/"
_DESCRIPTION_PROPERTY = "http://dbpedia.org/ontology/description"
_XSD_NUMERIC_DATATYPES = {
    f"http://www.w3.org/2001/XMLSchema#{name}"
    for name in (
        "byte",
        "decimal",
        "double",
        "float",
        "int",
        "integer",
        "long",
        "negativeInteger",
        "nonNegativeInteger",
        "nonPositiveInteger",
        "positiveInteger",
        "short",
        "unsignedByte",
        "unsignedInt",
        "unsignedLong",
        "unsignedShort",
    )
}
_RUNTIME_PROPERTIES = {
    "http://dbpedia.org/ontology/Work/runtime",
    "http://dbpedia.org/ontology/runtime",
}
_PERSON_PROPERTIES = {
    "http://dbpedia.org/ontology/director": "directors",
    "http://dbpedia.org/ontology/producer": "producers",
    "http://dbpedia.org/ontology/starring": "actors",
}


@dataclass(frozen=True)
class DBpediaPerson:
    """Personne DBpedia et QID seulement lorsqu'un lien explicite est trouvé."""

    uri: str
    qid: str | None


@dataclass(frozen=True)
class DBpediaDuration:
    """Valeur de durée DBpedia conservée avec son unité déclarée, si connue."""

    value: str
    unit: str | None
    value_type: str | None = None
    datatype: str | None = None


@dataclass(frozen=True)
class DBpediaFilmDetails:
    """Propriétés DBpedia confirmées pour une ressource de film."""

    resource_uri: str
    description_fr: tuple[str, ...]
    description_en: tuple[str, ...]
    runtimes: tuple[DBpediaDuration, ...]
    directors: tuple[DBpediaPerson, ...]
    producers: tuple[DBpediaPerson, ...]
    actors: tuple[DBpediaPerson, ...]
    wikidata_qid: str | None = None
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class DBpediaPersonDetails:
    """Descriptions d'une personne dont le lien sameAs est confirmé."""

    resource_uri: str
    description_fr: tuple[str, ...]
    description_en: tuple[str, ...]
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class _RawFilmProperties:
    description_fr: tuple[str, ...]
    description_en: tuple[str, ...]
    runtimes: tuple[DBpediaDuration, ...]
    directors: tuple[str, ...]
    producers: tuple[str, ...]
    actors: tuple[str, ...]
    warnings: tuple[str, ...]


def _required_uri(binding: dict[str, Any], name: str) -> str:
    if not isinstance(binding, dict):
        raise InvalidSparqlResponseError(
            "Une ligne de résultats SPARQL n'est pas un objet valide."
        )
    term = binding.get(name)
    if (
        not isinstance(term, dict)
        or term.get("type") != "uri"
        or not isinstance(term.get("value"), str)
    ):
        raise InvalidSparqlResponseError(
            f"La réponse SPARQL ne contient pas l'URI attendue pour {name}."
        )
    return term["value"]


def _required_literal(binding: dict[str, Any], name: str) -> dict[str, Any]:
    if not isinstance(binding, dict):
        raise InvalidSparqlResponseError(
            "Une ligne de résultats SPARQL n'est pas un objet valide."
        )
    term = binding.get(name)
    if (
        not isinstance(term, dict)
        or term.get("type") != "literal"
        or not isinstance(term.get("value"), str)
    ):
        raise InvalidSparqlResponseError(
            f"La réponse SPARQL ne contient pas le littéral attendu pour {name}."
        )
    return term


def _qid_from_wikidata_uri(uri: str) -> str:
    try:
        parts = urlsplit(uri)
    except ValueError as exc:
        raise InvalidSparqlResponseError(
            f"URI Wikidata invalide dans la réponse SPARQL : {uri!r}"
        ) from exc
    qid = parts.path.rsplit("/", 1)[-1]
    if (
        parts.scheme not in {"http", "https"}
        or parts.netloc != "www.wikidata.org"
        or parts.path != f"/entity/{qid}"
        or parts.query
        or parts.fragment
    ):
        raise InvalidSparqlResponseError(
            f"URI Wikidata invalide dans la réponse SPARQL : {uri!r}"
        )
    try:
        return validate_qid(qid)
    except ValueError as exc:
        raise InvalidSparqlResponseError(
            f"URI Wikidata invalide dans la réponse SPARQL : {uri!r}"
        ) from exc


def _is_dbpedia_resource_uri(uri: str) -> bool:
    try:
        parts = urlsplit(uri)
    except ValueError:
        return False
    return (
        parts.scheme == "http"
        and parts.netloc == "dbpedia.org"
        and parts.path.startswith("/resource/")
        and len(parts.path) > len("/resource/")
        and not parts.query
        and not parts.fragment
        and not any(
            character.isspace() or character in '<>"{}|^`\\'
            for character in uri
        )
    )


def _required_dbpedia_resource_uri(uri: str) -> str:
    if not _is_dbpedia_resource_uri(uri):
        raise InvalidSparqlResponseError(
            f"URI de ressource DBpedia invalide : {uri!r}"
        )
    return uri


def _resource_uri_from_wikipedia_article(article_uri: str) -> str | None:
    try:
        parts = urlsplit(article_uri)
    except ValueError:
        return None
    if (
        parts.scheme != "https"
        or parts.netloc != "en.wikipedia.org"
        or not parts.path.startswith("/wiki/")
        or parts.query
        or parts.fragment
    ):
        return None

    title = unquote(parts.path[len("/wiki/") :])
    if not title or "/" in title or "\\" in title:
        return None
    resource_uri = f"{_DBPEDIA_RESOURCE_PREFIX}{title}"
    return resource_uri if _is_dbpedia_resource_uri(resource_uri) else None


def _wikipedia_article_candidates(qid: str) -> set[str]:
    payload = query_sparql(
        "wikidata_sitelinks_en.rq",
        {"__WIKIDATA_QID_VALUES__": format_qid_values([qid])},
        endpoint=WIKIDATA_ENDPOINT,
    )
    expected_item_uri = f"{_WIKIDATA_ENTITY_PREFIX}{qid}"
    candidates: set[str] = set()
    for binding in sparql_bindings(payload):
        item_uri = _required_uri(binding, "item")
        if item_uri != expected_item_uri:
            continue
        article_uri = _required_uri(binding, "article")
        candidate = _resource_uri_from_wikipedia_article(article_uri)
        if candidate is not None:
            candidates.add(candidate)
    return candidates


def _has_exact_sameas(resource_uri: str, qid: str) -> bool:
    payload = query_sparql(
        "dbpedia_sameas_exact.rq",
        {
            "__DBPEDIA_RESOURCE__": f"<{resource_uri}>",
            "__WIKIDATA_ENTITY_URI__": f"<{_WIKIDATA_ENTITY_PREFIX}{qid}>",
        },
        endpoint=DBPEDIA_ENDPOINT,
    )
    expected_wikidata_uri = f"{_WIKIDATA_ENTITY_PREFIX}{qid}"
    for binding in sparql_bindings(payload):
        if (
            _required_uri(binding, "resource") == resource_uri
            and _required_uri(binding, "wikidataUri") == expected_wikidata_uri
        ):
            return True
    return False


def _fallback_film_resource(qid: str) -> str | None:
    payload = query_sparql(
        "dbpedia_sameas_film_fallback.rq",
        {"__WIKIDATA_ENTITY_URI__": f"<{_WIKIDATA_ENTITY_PREFIX}{qid}>"},
        endpoint=DBPEDIA_ENDPOINT,
    )
    bindings = sparql_bindings(payload)
    if len(bindings) != 1:
        return None

    binding = bindings[0]
    resource_uri = _required_dbpedia_resource_uri(
        _required_uri(binding, "resource")
    )
    if _required_uri(binding, "wikidataUri") != f"{_WIKIDATA_ENTITY_PREFIX}{qid}":
        return None
    return resource_uri


@st.cache_data(
    ttl=DBPEDIA_DISCOVERY_CACHE_TTL_SECONDS,
    show_spinner=False,
)
def _find_film_resource_cached(qid: str) -> str | None:
    """Retrouve et met en cache par QID une ressource DBpedia confirmée."""
    qid = validate_qid(qid)
    with uncached_json_responses():
        candidates = _wikipedia_article_candidates(qid)
        if len(candidates) == 1:
            candidate = next(iter(candidates))
            if _has_exact_sameas(candidate, qid):
                return candidate
        return _fallback_film_resource(qid)


def find_film_resource(qid: str) -> str | None:
    """Lit la découverte cachée et reporte ensuite ses appels réellement effectués."""
    with defer_request_progress():
        return _find_film_resource_cached(qid)


@st.cache_data(
    ttl=DBPEDIA_DISCOVERY_CACHE_TTL_SECONDS,
    show_spinner=False,
)
def _find_person_resource_cached(qid: str) -> str | None:
    """Retrouve une ressource de personne seulement par owl:sameAs exact."""
    qid = validate_qid(qid)
    expected_wikidata_uri = f"{_WIKIDATA_ENTITY_PREFIX}{qid}"
    with uncached_json_responses():
        payload = query_sparql(
            "dbpedia_person_lookup.rq",
            {"__WIKIDATA_ENTITY_URI__": f"<{expected_wikidata_uri}>"},
            endpoint=DBPEDIA_ENDPOINT,
        )
    resources: set[str] = set()
    for binding in sparql_bindings(payload):
        resource_uri = _required_dbpedia_resource_uri(
            _required_uri(binding, "resource")
        )
        wikidata_uri = _required_uri(binding, "wikidataUri")
        if wikidata_uri == expected_wikidata_uri:
            resources.add(resource_uri)
    return next(iter(resources)) if len(resources) == 1 else None


def find_person_resource(qid: str) -> str | None:
    """Lit la découverte cachée et rapporte uniquement ses appels réseau réels."""
    with defer_request_progress():
        return _find_person_resource_cached(qid)


def _parse_person_properties(
    resource_uri: str,
    payload: dict[str, Any],
) -> DBpediaPersonDetails:
    descriptions: dict[str, set[str]] = {"fr": set(), "en": set()}
    warnings: set[str] = set()
    for binding in sparql_bindings(payload):
        try:
            returned_resource = _required_dbpedia_resource_uri(
                _required_uri(binding, "resource")
            )
            description = _required_literal(binding, "description")
        except InvalidSparqlResponseError:
            warnings.add("http://dbpedia.org/ontology/abstract")
            continue
        if returned_resource != resource_uri:
            continue

        language = description.get("xml:lang")
        language_term = binding.get("language")
        if not isinstance(language, str) or not language:
            language = (
                language_term.get("value")
                if isinstance(language_term, dict)
                else None
            )
        if language not in descriptions or not description["value"]:
            warnings.add("http://dbpedia.org/ontology/abstract")
            continue
        descriptions[language].add(description["value"])

    return DBpediaPersonDetails(
        resource_uri=resource_uri,
        description_fr=tuple(sorted(descriptions["fr"])),
        description_en=tuple(sorted(descriptions["en"])),
        warnings=tuple(sorted(warnings)),
    )


def get_person_details(qid: str) -> DBpediaPersonDetails | None:
    """Complète une personne via un sameAs exact, sans toucher à ses films."""
    qid = validate_qid(qid)
    resource_uri = find_person_resource(qid)
    if resource_uri is None:
        return None
    payload = query_sparql(
        "dbpedia_person_properties.rq",
        {"__DBPEDIA_RESOURCE__": f"<{resource_uri}>"},
        endpoint=DBPEDIA_ENDPOINT,
    )
    return _parse_person_properties(resource_uri, payload)


def _parse_film_properties(payload: dict[str, Any]) -> _RawFilmProperties:
    descriptions: dict[str, set[str]] = {"fr": set(), "en": set()}
    runtimes: set[DBpediaDuration] = set()
    people: dict[str, set[str]] = {
        "directors": set(),
        "producers": set(),
        "actors": set(),
    }
    warnings: set[str] = set()

    for binding in sparql_bindings(payload):
        property_uri = _required_uri(binding, "property")
        if property_uri == _DESCRIPTION_PROPERTY:
            try:
                value = _required_literal(binding, "value")
            except InvalidSparqlResponseError:
                warnings.add(property_uri)
                continue
            language_term = binding.get("language")
            language = value.get("xml:lang")
            if not isinstance(language, str) or not language:
                language = (
                    language_term.get("value")
                    if isinstance(language_term, dict)
                    else None
                )
            if language in descriptions and value["value"]:
                descriptions[language].add(value["value"])
            else:
                warnings.add(property_uri)
        elif property_uri in _RUNTIME_PROPERTIES:
            try:
                value = _required_literal(binding, "value")
            except InvalidSparqlResponseError:
                warnings.add(property_uri)
                continue
            language = value.get("xml:lang")
            if isinstance(language, str) and language:
                warnings.add(property_uri)
                continue
            datatype = value.get("datatype")
            if datatype is not None and not isinstance(datatype, str):
                warnings.add(property_uri)
                continue
            if (
                isinstance(datatype, str)
                and not datatype.startswith(_DBPEDIA_DATATYPE_PREFIX)
                and datatype not in _XSD_NUMERIC_DATATYPES
            ):
                warnings.add(property_uri)
                continue
            unit = (
                datatype.rsplit("/", 1)[-1]
                if isinstance(datatype, str)
                and datatype.startswith(_DBPEDIA_DATATYPE_PREFIX)
                else None
            )
            value_type = (
                "number"
                if isinstance(datatype, str)
                and (
                    datatype.startswith(_DBPEDIA_DATATYPE_PREFIX)
                    or datatype in _XSD_NUMERIC_DATATYPES
                )
                else "literal"
            )
            runtimes.add(
                DBpediaDuration(
                    value=value["value"],
                    unit=unit,
                    value_type=value_type,
                    datatype=datatype,
                )
            )
        elif property_uri in _PERSON_PROPERTIES:
            try:
                person_uri = _required_dbpedia_resource_uri(
                    _required_uri(binding, "value")
                )
            except InvalidSparqlResponseError:
                warnings.add(property_uri)
                continue
            people[_PERSON_PROPERTIES[property_uri]].add(person_uri)

    return _RawFilmProperties(
        description_fr=tuple(sorted(descriptions["fr"])),
        description_en=tuple(sorted(descriptions["en"])),
        runtimes=tuple(
            sorted(
                runtimes,
                key=lambda runtime: (
                    runtime.unit is None,
                    runtime.unit or "",
                    runtime.value,
                ),
            )
        ),
        directors=tuple(sorted(people["directors"])),
        producers=tuple(sorted(people["producers"])),
        actors=tuple(sorted(people["actors"])),
        warnings=tuple(sorted(warnings)),
    )


def _person_qids(person_uris: tuple[str, ...]) -> dict[str, str]:
    if not person_uris:
        return {}

    payload = query_sparql(
        "dbpedia_person_sameas.rq",
        {
            "__DBPEDIA_PERSON_URI_VALUES__": " ".join(
                f"<{uri}>" for uri in person_uris
            )
        },
        endpoint=DBPEDIA_ENDPOINT,
    )
    qids_by_person: dict[str, set[str]] = {}
    requested_uris = set(person_uris)
    for binding in sparql_bindings(payload):
        person_uri = _required_dbpedia_resource_uri(
            _required_uri(binding, "person")
        )
        qid = _qid_from_wikidata_uri(_required_uri(binding, "wikidataUri"))
        if person_uri in requested_uris:
            qids_by_person.setdefault(person_uri, set()).add(qid)

    return {
        person_uri: next(iter(qids))
        for person_uri, qids in qids_by_person.items()
        if len(qids) == 1
    }


def get_film_details(qid: str) -> DBpediaFilmDetails | None:
    """Récupère les propriétés DBpedia confirmées d'un film lié par sameAs."""
    qid = validate_qid(qid)
    resource_uri = find_film_resource(qid)
    if resource_uri is None:
        return None

    payload = query_sparql(
        "dbpedia_properties.rq",
        {"__DBPEDIA_RESOURCE__": f"<{resource_uri}>"},
        endpoint=DBPEDIA_ENDPOINT,
    )
    properties = _parse_film_properties(payload)
    all_person_uris = tuple(
        sorted(
            set(properties.directors)
            | set(properties.producers)
            | set(properties.actors)
        )
    )
    qids = _person_qids(all_person_uris)

    def people_with_qids(uris: tuple[str, ...]) -> tuple[DBpediaPerson, ...]:
        return tuple(DBpediaPerson(uri=uri, qid=qids.get(uri)) for uri in uris)

    return DBpediaFilmDetails(
        resource_uri=resource_uri,
        description_fr=properties.description_fr,
        description_en=properties.description_en,
        runtimes=properties.runtimes,
        directors=people_with_qids(properties.directors),
        producers=people_with_qids(properties.producers),
        actors=people_with_qids(properties.actors),
        wikidata_qid=qid,
        warnings=properties.warnings,
    )
