"""Modèles simples pour les résultats de recherche et leurs sources."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from cinegraph.dbpedia import DBpediaFilmDetails, DBpediaPersonDetails
from cinegraph.wikidata import (
    FilmSearchResult,
    PersonCandidate,
    PersonFilm,
    PersonFilmTotal,
    PersonRole,
    WikidataEntity,
)

SourceName = Literal["wikidata", "dbpedia"]
ResultStatus = Literal[
    "success",
    "empty",
    "selection_required",
    "partial",
    "error",
]
ErrorFamily = Literal[
    "connection",
    "read_timeout",
    "http",
    "invalid_response",
    "empty",
]


@dataclass(frozen=True)
class Person:
    """Personne avec son identifiant et la provenance de ses informations."""

    qid: str
    label: str
    source: SourceName
    dbpedia_uri: str | None = None


@dataclass(frozen=True)
class FilmData:
    """Données Wikidata principales et données DBpedia conservées séparément."""

    film: WikidataEntity
    year: int | None
    directors: tuple[Person, ...]
    producers: tuple[Person, ...]
    actors: tuple[Person, ...]
    total_actors: int
    genres: tuple[WikidataEntity, ...]
    countries: tuple[WikidataEntity, ...]
    release_date: str | None
    dbpedia: DBpediaFilmDetails | None
    sources: tuple[SourceName, ...]


@dataclass(frozen=True)
class SourceResult:
    """État de récupération et famille/source de tout problème associé."""

    source: SourceName
    status: ResultStatus
    data: FilmData | None = None
    error: str | None = None
    warning: str | None = None
    candidates: tuple[FilmSearchResult, ...] = ()
    family: ErrorFamily | None = None
    issue_source: SourceName | None = None
    http_status_code: int | None = None
    http_retry_after_seconds: int | None = None


@dataclass(frozen=True)
class PersonData:
    """Résultat léger d'une recherche de personne et de sa liste de films."""

    candidate: PersonCandidate
    role: PersonRole
    films: tuple[PersonFilm, ...]
    total_films: PersonFilmTotal | None
    dbpedia: DBpediaPersonDetails | None
    sources: tuple[SourceName, ...]


@dataclass(frozen=True)
class PersonSearchResult:
    """État de récupération d'une personne sans charger les détails de ses films."""

    source: SourceName
    status: ResultStatus
    data: PersonData | None = None
    error: str | None = None
    warning: str | None = None
    candidates: tuple[PersonCandidate, ...] = ()
    family: ErrorFamily | None = None
    issue_source: SourceName | None = None
    http_status_code: int | None = None
    http_retry_after_seconds: int | None = None


@dataclass(frozen=True)
class SourcedValue:
    """Valeur de détail conservée avec sa source et ses qualificatifs."""

    field: str
    value: str
    source: SourceName
    language: str | None = None
    unit: str | None = None
    value_type: str | None = None
    datatype: str | None = None


@dataclass(frozen=True)
class MergedEntity:
    """Entité du graphe avec identifiant stable et identifiants d'origine."""

    id: str
    label: str
    type: str
    sources: tuple[SourceName, ...]
    qid: str | None = None
    dbpedia_uri: str | None = None
    details: tuple[SourcedValue, ...] = ()
    dbpedia_uris: tuple[str, ...] = ()


@dataclass(frozen=True)
class MergedPerson(MergedEntity):
    """Personne fusionnée uniquement lorsque son QID est commun."""

    roles: tuple[str, ...] = ()


@dataclass(frozen=True)
class MergedFilm(MergedEntity):
    """Film fusionné, ses voisins et les valeurs détaillées sourcées."""

    year: int | None = None
    release_date: str | None = None
    directors: tuple[MergedPerson, ...] = ()
    producers: tuple[MergedPerson, ...] = ()
    actors: tuple[MergedPerson, ...] = ()
    genres: tuple[MergedEntity, ...] = ()
    countries: tuple[MergedEntity, ...] = ()
