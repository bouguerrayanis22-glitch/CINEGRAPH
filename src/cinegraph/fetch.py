"""Orchestration des recherches Wikidata puis DBpedia."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Literal

from cinegraph import dbpedia, wikidata
from cinegraph.config import EXPLORATION_REQUEST_ATTEMPT_LIMIT
from cinegraph.graph_model import GraphNode
from cinegraph.models import (
    ErrorFamily,
    FilmData,
    Person,
    PersonData,
    PersonSearchResult,
    SourceResult,
)
from cinegraph.sparql_client import (
    ConnectionFailureError,
    HttpResponseError,
    InvalidJsonResponseError,
    InvalidSparqlResponseError,
    ReadTimeoutError,
    RemoteRequestError,
    RequestBudgetExceededError,
    request_sequence,
    validate_qid,
)
from cinegraph.wikidata import (
    FilmDetails,
    FilmSearchResult,
    PersonFilm,
    PersonRole,
    WikidataEntity,
)


@dataclass(frozen=True)
class ExplorationFetchData:
    """Réponse complète d'une exploration Wikidata, sans mutation du graphe."""

    film_details: FilmDetails | None = None
    person_films: tuple[PersonFilm, ...] = ()


@dataclass(frozen=True)
class ExplorationFetchResult:
    """Résultat atomique d'une récupération Explorer et son budget consommé."""

    data: ExplorationFetchData | None
    error: str | None
    error_type: Literal["budget", "remote", "invalid_input"] | None
    family: ErrorFamily | None
    http_status_code: int | None
    http_retry_after_seconds: int | None
    attempts_made: int

    @property
    def succeeded(self) -> bool:
        return self.data is not None and self.error is None


def _error_family(error: RemoteRequestError) -> ErrorFamily:
    if isinstance(error, ConnectionFailureError):
        return "connection"
    if isinstance(error, ReadTimeoutError):
        return "read_timeout"
    if isinstance(error, HttpResponseError):
        return "http"
    if isinstance(error, (InvalidJsonResponseError, InvalidSparqlResponseError)):
        return "invalid_response"
    raise TypeError(
        "Famille RemoteRequestError non prise en charge : "
        f"{type(error).__name__}"
    )


def _http_status_code(error: RemoteRequestError) -> int | None:
    return error.status_code if isinstance(error, HttpResponseError) else None


def _http_retry_after_seconds(error: RemoteRequestError) -> int | None:
    return (
        error.retry_after_seconds
        if isinstance(error, HttpResponseError)
        else None
    )


def fetch_exploration(
    node: GraphNode,
    on_progress: Callable[[int], None] | None = None,
) -> ExplorationFetchResult:
    """Récupère les voisins Wikidata d'un nœud sans appeler DBpedia ni muter le graphe."""
    role_by_type: dict[str, PersonRole] = {
        "Acteur": "Acteur",
        "Réalisateur": "Réalisateur",
        "Producteur": "Producteur",
    }
    if node.type not in {
        "Film",
        "Acteur",
        "Réalisateur",
        "Producteur",
    }:
        return ExplorationFetchResult(
            data=None,
            error="Ce type de nœud ne peut pas être exploré.",
            error_type="invalid_input",
            family=None,
            http_status_code=None,
            http_retry_after_seconds=None,
            attempts_made=0,
        )
    if node.type == "Film" and node.details_loaded:
        return ExplorationFetchResult(
            data=None,
            error="Détails déjà chargés.",
            error_type="invalid_input",
            family=None,
            http_status_code=None,
            http_retry_after_seconds=None,
            attempts_made=0,
        )

    try:
        qid_source = node.qid
        if qid_source is None and node.id.startswith("wd:"):
            qid_source = node.id[3:]
        if qid_source is None:
            raise ValueError("Le nœud ne contient pas de QID Wikidata.")
        qid = validate_qid(qid_source)
        if node.id != f"wd:{qid}":
            raise ValueError("L'identifiant du nœud ne correspond pas à son QID.")
        if node.type == "Film" and not node.label.strip():
            raise ValueError("Le libellé du film doit être renseigné.")
    except ValueError as exc:
        return ExplorationFetchResult(
            data=None,
            error=f"Identifiant ou libellé invalide pour l'exploration : {exc}",
            error_type="invalid_input",
            family=None,
            http_status_code=None,
            http_retry_after_seconds=None,
            attempts_made=0,
        )

    with request_sequence(
        on_progress,
        max_attempts=EXPLORATION_REQUEST_ATTEMPT_LIMIT,
    ) as sequence:
        try:
            if node.type == "Film":
                film_details = wikidata.get_film_details(
                    qid,
                    fallback_label=node.label,
                )
                data = ExplorationFetchData(film_details=film_details)
            else:
                role = role_by_type[node.type]
                person_films = wikidata.get_person_films(qid, role)
                data = ExplorationFetchData(person_films=person_films)
        except RequestBudgetExceededError as exc:
            return ExplorationFetchResult(
                data=None,
                error=(
                    "L'exploration est arrêtée : le budget maximal de "
                    f"{exc.max_attempts} tentatives réseau est atteint."
                ),
                error_type="budget",
                family=None,
                http_status_code=None,
                http_retry_after_seconds=None,
                attempts_made=sequence.request_count,
            )
        except RemoteRequestError as exc:
            status_code = _http_status_code(exc)
            if status_code == 429:
                error = "Wikidata a limité l'exploration (HTTP 429)."
            elif status_code is not None and 500 <= status_code <= 599:
                error = f"Wikidata est indisponible (HTTP {status_code})."
            else:
                error = f"Impossible de terminer l'exploration depuis Wikidata : {exc}"
            return ExplorationFetchResult(
                data=None,
                error=error,
                error_type="remote",
                family=_error_family(exc),
                http_status_code=status_code,
                http_retry_after_seconds=_http_retry_after_seconds(exc),
                attempts_made=sequence.request_count,
            )

    return ExplorationFetchResult(
        data=data,
        error=None,
        error_type=None,
        family=None,
        http_status_code=None,
        http_retry_after_seconds=None,
        attempts_made=sequence.request_count,
    )


def _person_from_wikidata(entity: WikidataEntity) -> Person:
    return Person(qid=entity.qid, label=entity.label, source="wikidata")


def _film_data(
    selected_film: FilmSearchResult,
    wikidata_details: FilmDetails,
    dbpedia_details: dbpedia.DBpediaFilmDetails | None,
) -> FilmData:
    sources = ("wikidata", "dbpedia") if dbpedia_details is not None else ("wikidata",)
    return FilmData(
        film=wikidata_details.film,
        year=selected_film.year,
        directors=tuple(
            _person_from_wikidata(person) for person in wikidata_details.directors
        ),
        producers=tuple(
            _person_from_wikidata(person) for person in wikidata_details.producers
        ),
        actors=tuple(_person_from_wikidata(person) for person in wikidata_details.actors),
        total_actors=wikidata_details.total_actors,
        genres=wikidata_details.genres,
        countries=wikidata_details.countries,
        release_date=wikidata_details.release_date,
        dbpedia=dbpedia_details,
        sources=sources,
    )


def film_data_from_exploration(details: FilmDetails) -> FilmData:
    """Convertit les détails Wikidata d'un film sans compléter par DBpedia."""
    year_display = details.year_display
    year = int(year_display) if year_display.isdigit() else None
    return FilmData(
        film=details.film,
        year=year,
        directors=tuple(_person_from_wikidata(person) for person in details.directors),
        producers=tuple(_person_from_wikidata(person) for person in details.producers),
        actors=tuple(_person_from_wikidata(person) for person in details.actors),
        total_actors=details.total_actors,
        genres=details.genres,
        countries=details.countries,
        release_date=details.release_date,
        dbpedia=None,
        sources=("wikidata",),
    )


def fetch_film(
    title: str,
    selected_qid: str | None = None,
) -> SourceResult:
    """Recherche un film et récupère ses données sans laisser échouer l'interface."""
    if selected_qid is not None:
        try:
            selected_qid = validate_qid(selected_qid)
        except ValueError as exc:
            return SourceResult(
                source="wikidata",
                status="error",
                error=f"Identifiant du film sélectionné invalide : {exc}",
            )

    try:
        candidates = tuple(wikidata.search_films(title))
    except RemoteRequestError as exc:
        return SourceResult(
            source="wikidata",
            status="error",
            error=f"Impossible de récupérer les résultats depuis Wikidata : {exc}",
            family=_error_family(exc),
            issue_source="wikidata",
            http_status_code=_http_status_code(exc),
            http_retry_after_seconds=_http_retry_after_seconds(exc),
        )

    if not candidates:
        return SourceResult(
            source="wikidata",
            status="empty",
            warning="Aucun film correspondant n'a été trouvé sur Wikidata.",
            family="empty",
            issue_source="wikidata",
        )

    if selected_qid is None:
        if len(candidates) > 1:
            return SourceResult(
                source="wikidata",
                status="selection_required",
                warning="Plusieurs films correspondent à cette recherche ; choisissez-en un.",
                candidates=candidates,
            )
        selected_film = candidates[0]
    else:
        selected_film = next(
            (
                candidate
                for candidate in candidates
                if candidate.film.qid == selected_qid
            ),
            None,
        )
        if selected_film is None:
            return SourceResult(
                source="wikidata",
                status="error",
                error="Le film sélectionné ne figure pas dans les résultats Wikidata.",
                candidates=candidates,
            )

    try:
        wikidata_details = wikidata.get_film_details(
            selected_film.film.qid,
            fallback_label=selected_film.film.label,
        )
    except RemoteRequestError as exc:
        return SourceResult(
            source="wikidata",
            status="error",
            error=f"Impossible de récupérer les détails depuis Wikidata : {exc}",
            family=_error_family(exc),
            issue_source="wikidata",
            http_status_code=_http_status_code(exc),
            http_retry_after_seconds=_http_retry_after_seconds(exc),
        )

    warning: str | None = None
    http_retry_after_seconds: int | None = None
    try:
        dbpedia_details = dbpedia.get_film_details(selected_film.film.qid)
    except RemoteRequestError as exc:
        dbpedia_details = None
        issue_family = _error_family(exc)
        http_status_code = _http_status_code(exc)
        http_retry_after_seconds = _http_retry_after_seconds(exc)
        warning = (
            f"DBpedia est indisponible ({exc}). "
            "Les données Wikidata sont conservées."
        )
    else:
        if dbpedia_details is None:
            issue_family = "empty"
            http_status_code = None
            warning = (
                "Aucune ressource DBpedia liée par un `owl:sameAs` non ambigu "
                "n'a été trouvée ; les données Wikidata sont conservées."
            )
        elif dbpedia_details.warnings:
            issue_family = None
            http_status_code = None
            warning = "Certaines informations DBpedia n'ont pas pu être lues"
        else:
            issue_family = None
            http_status_code = None

    data = _film_data(selected_film, wikidata_details, dbpedia_details)
    return SourceResult(
        source="wikidata",
        status="partial" if warning else "success",
        data=data,
        warning=warning,
        family=issue_family,
        issue_source="dbpedia" if issue_family is not None else None,
        http_status_code=http_status_code,
        http_retry_after_seconds=http_retry_after_seconds,
    )


def fetch_film_cached(
    title: str,
    selected_qid: str | None = None,
) -> SourceResult:
    """Compatibilité d'orchestration ; les réponses réseau sont cachées séparément."""
    return fetch_film(title, selected_qid)


def fetch_person(
    name: str,
    role: PersonRole,
    selected_qid: str | None = None,
) -> PersonSearchResult:
    """Recherche une personne, sa liste légère de films et un total borné."""
    if selected_qid is not None:
        try:
            selected_qid = validate_qid(selected_qid)
        except ValueError as exc:
            return PersonSearchResult(
                source="wikidata",
                status="error",
                error=f"Identifiant de personne sélectionné invalide : {exc}",
            )

    try:
        candidates = wikidata.search_people(name, role)
    except RemoteRequestError as exc:
        return PersonSearchResult(
            source="wikidata",
            status="error",
            error=f"Impossible de récupérer les résultats depuis Wikidata : {exc}",
            family=_error_family(exc),
            issue_source="wikidata",
            http_status_code=_http_status_code(exc),
            http_retry_after_seconds=_http_retry_after_seconds(exc),
        )

    if not candidates:
        return PersonSearchResult(
            source="wikidata",
            status="empty",
            warning="Aucune personne correspondante n'a été trouvée sur Wikidata.",
            family="empty",
            issue_source="wikidata",
        )

    if selected_qid is None:
        if len(candidates) > 1:
            return PersonSearchResult(
                source="wikidata",
                status="selection_required",
                warning=(
                    "Plusieurs personnes correspondent à cette recherche ; "
                    "choisissez-en une."
                ),
                candidates=candidates,
            )
        candidate = candidates[0]
    else:
        candidate = next(
            (person for person in candidates if person.person.qid == selected_qid),
            None,
        )
        if candidate is None:
            return PersonSearchResult(
                source="wikidata",
                status="error",
                error=(
                    "La personne sélectionnée ne figure pas dans les résultats "
                    "Wikidata."
                ),
                candidates=candidates,
            )

    return _fetch_person_candidate(candidate, role, candidates)


def fetch_person_candidate(
    candidate: wikidata.PersonCandidate,
    role: PersonRole,
) -> PersonSearchResult:
    """Charge une personne déjà validée sans refaire recherche ni validation."""
    return _fetch_person_candidate(candidate, role, (candidate,))


def _fetch_person_candidate(
    candidate: wikidata.PersonCandidate,
    role: PersonRole,
    candidates: tuple[wikidata.PersonCandidate, ...],
) -> PersonSearchResult:
    try:
        films = wikidata.get_person_films(candidate.person.qid, role)
    except RemoteRequestError as exc:
        return PersonSearchResult(
            source="wikidata",
            status="error",
            error=f"Impossible de récupérer les films depuis Wikidata : {exc}",
            candidates=candidates,
            family=_error_family(exc),
            issue_source="wikidata",
            http_status_code=_http_status_code(exc),
            http_retry_after_seconds=_http_retry_after_seconds(exc),
        )

    try:
        total_films = wikidata.get_person_film_total(candidate.person.qid, role)
    except RemoteRequestError as exc:
        data = PersonData(
            candidate=candidate,
            role=role,
            films=films,
            total_films=None,
            dbpedia=None,
            sources=("wikidata",),
        )
        return PersonSearchResult(
            source="wikidata",
            status="partial",
            data=data,
            warning=f"Le total des films n'a pas pu être déterminé : {exc}",
            candidates=candidates,
            family=_error_family(exc),
            issue_source="wikidata",
            http_status_code=_http_status_code(exc),
            http_retry_after_seconds=_http_retry_after_seconds(exc),
        )

    warning: str | None = None
    issue_family: ErrorFamily | None = None
    http_status_code: int | None = None
    retry_after_seconds: int | None = None
    try:
        dbpedia_details = dbpedia.get_person_details(candidate.person.qid)
    except RemoteRequestError as exc:
        dbpedia_details = None
        issue_family = _error_family(exc)
        http_status_code = _http_status_code(exc)
        retry_after_seconds = _http_retry_after_seconds(exc)
        warning = (
            f"DBpedia est indisponible ({exc}). "
            "Les données Wikidata sont conservées."
        )
    else:
        if dbpedia_details is None:
            issue_family = "empty"
            warning = (
                "Aucune ressource DBpedia liée par `owl:sameAs` non ambigu "
                "n'a été trouvée ; les données Wikidata sont conservées."
            )
        elif dbpedia_details.warnings:
            warning = "Certaines informations DBpedia n'ont pas pu être lues"

    sources = (
        ("wikidata", "dbpedia")
        if dbpedia_details is not None
        else ("wikidata",)
    )
    data = PersonData(
        candidate=candidate,
        role=role,
        films=films,
        total_films=total_films,
        dbpedia=dbpedia_details,
        sources=sources,
    )
    return PersonSearchResult(
        source="wikidata",
        status="partial" if warning else "success",
        data=data,
        warning=warning,
        candidates=candidates,
        family=issue_family,
        issue_source="dbpedia" if issue_family is not None else None,
        http_status_code=http_status_code,
        http_retry_after_seconds=retry_after_seconds,
    )


def fetch_person_cached(
    name: str,
    role: PersonRole,
    selected_qid: str | None = None,
) -> PersonSearchResult:
    """Compatibilité d'orchestration ; les réponses réseau sont cachées séparément."""
    return fetch_person(name, role, selected_qid)
