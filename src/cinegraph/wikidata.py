"""Recherche de films et récupération de leurs données Wikidata."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import urlparse

from cinegraph.config import (
    ACTOR_RESULT_LIMIT,
    USER_AGENT,
    WIKIDATA_API_ENDPOINT,
    WIKIDATA_SEARCH_LIMIT,
)
from cinegraph.sparql_client import (
    format_qid_values,
    InvalidSparqlResponseError,
    query_sparql,
    request_json,
    sparql_bindings,
    validate_qid,
)


@dataclass(frozen=True)
class WikidataEntity:
    """Entité Wikidata minimale, utilisable comme nœud du graphe."""

    qid: str
    label: str


@dataclass(frozen=True)
class FilmSearchResult:
    """Résumé d'un film trouvé par titre."""

    film: WikidataEntity
    year: int | None
    directors: tuple[WikidataEntity, ...]
    search_label: str
    exact_title: bool

    @property
    def year_display(self) -> str:
        return str(self.year) if self.year is not None else "année inconnue"


@dataclass(frozen=True)
class FilmDetails:
    """Détails séparés d'un film Wikidata."""

    film: WikidataEntity
    directors: tuple[WikidataEntity, ...]
    producers: tuple[WikidataEntity, ...]
    actors: tuple[WikidataEntity, ...]
    total_actors: int
    genres: tuple[WikidataEntity, ...]
    countries: tuple[WikidataEntity, ...]
    release_date: str | None

    @property
    def year_display(self) -> str:
        if self.release_date is None:
            return "année inconnue"
        year = _year_from_date(self.release_date)
        return str(year) if year is not None else "année inconnue"


PersonRole = Literal["Acteur", "Réalisateur", "Producteur"]

PERSON_ROLE_PROPERTIES: dict[PersonRole, str] = {
    "Acteur": "wdt:P161",
    "Réalisateur": "wdt:P57",
    "Producteur": "wdt:P162",
}

PERSON_FILM_TOTAL_LIMIT = 21


@dataclass(frozen=True)
class PersonCandidate:
    """Candidat humain validé par un crédit de film dans le rôle demandé."""

    person: WikidataEntity
    birth_year: int | None
    description: str | None
    description_language: str | None
    order: int


@dataclass(frozen=True)
class PersonFilm:
    """Film minimal issu de la liste d'une personne."""

    film: WikidataEntity
    year: int | None
    release_date: str | None


@dataclass(frozen=True)
class PersonFilmTotal:
    """Total exact jusqu'à 20, puis borne inférieure 21 (« 20+ »)."""

    value: int
    is_lower_bound: bool

    @property
    def display(self) -> str:
        return "20+" if self.is_lower_bound else str(self.value)


@dataclass(frozen=True)
class _SearchCandidate:
    qid: str
    label: str
    order: int


def _binding_value(binding: dict[str, Any], key: str) -> str | None:
    value = binding.get(key)
    if not isinstance(value, dict):
        return None
    literal = value.get("value")
    return literal if isinstance(literal, str) else None


def _qid_from_binding(binding: dict[str, Any], key: str) -> str:
    uri = _binding_value(binding, key)
    if uri is None:
        raise ValueError(f"Réponse Wikidata sans identifiant pour {key}.")
    qid = urlparse(uri).path.rsplit("/", 1)[-1]
    return validate_qid(qid)


def _label_from_binding(
    binding: dict[str, Any],
    prefix: str,
    *,
    fallback: str,
) -> str:
    for language in ("Fr", "En", "Mul"):
        label = _binding_value(binding, f"{prefix}Label{language}")
        if label:
            return label
    return fallback


def _entity_from_binding(
    binding: dict[str, Any],
    id_key: str,
    label_prefix: str,
) -> WikidataEntity:
    qid = _qid_from_binding(binding, id_key)
    return WikidataEntity(
        qid=qid,
        label=_label_from_binding(binding, label_prefix, fallback=qid),
    )


def _year_from_date(value: str) -> int | None:
    match = re.match(r"^([0-9]{4})", value)
    return int(match.group(1)) if match else None


def _date_key(value: str) -> tuple[int, str]:
    year = _year_from_date(value)
    return (year if year is not None else 9999, value)


def _normalized_title(value: str) -> str:
    return " ".join(value.split()).casefold()


def _candidate_label(item: dict[str, Any]) -> str | None:
    label = item.get("label")
    if isinstance(label, str) and label:
        return label
    display = item.get("display")
    if isinstance(display, dict):
        display_label = display.get("label")
        if isinstance(display_label, dict):
            value = display_label.get("value")
            return value if isinstance(value, str) and value else None
    return None


def _search_entity_candidates(title: str) -> list[_SearchCandidate]:
    params: dict[str, str | int] = {
        "action": "wbsearchentities",
        "search": title,
        "language": "fr",
        "uselang": "fr",
        "type": "item",
        "limit": WIKIDATA_SEARCH_LIMIT,
        "format": "json",
    }
    payload = request_json(
        WIKIDATA_API_ENDPOINT,
        method="GET",
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        params=params,
        payload_validator=_parse_search_candidates,
    )
    return _parse_search_candidates(payload)


def _parse_search_candidates(payload: dict[str, Any]) -> list[_SearchCandidate]:
    results = payload.get("search")
    if not isinstance(results, list):
        raise ValueError("La réponse wbsearchentities ne contient pas de liste search.")

    candidates: list[_SearchCandidate] = []
    seen: set[str] = set()
    for order, item in enumerate(results):
        if not isinstance(item, dict):
            raise ValueError("Un candidat wbsearchentities a un format invalide.")
        qid = validate_qid(item.get("id"))
        if qid in seen:
            continue
        seen.add(qid)
        label = _candidate_label(item) or qid
        candidates.append(_SearchCandidate(qid=qid, label=label, order=order))
    return candidates


def search_films(title: str) -> list[FilmSearchResult]:
    """Recherche jusqu'à 50 candidats, puis ne conserve que les films Wikidata."""
    if not isinstance(title, str):
        raise TypeError("Le titre recherché doit être du texte.")
    if not title.strip():
        return []

    candidates = _search_entity_candidates(title)
    if not candidates:
        return []

    return _validate_film_candidates(candidates, title)


def _validate_film_candidates(
    candidates: list[_SearchCandidate],
    title: str,
) -> list[FilmSearchResult]:
    qids = [candidate.qid for candidate in candidates]
    payload = query_sparql(
        "film_candidats.rq",
        {"__FILM_QIDS__": format_qid_values(qids)},
    )
    return _parse_film_candidates(payload, candidates, title)


def _parse_film_candidates(
    payload: dict[str, Any],
    candidates: list[_SearchCandidate],
    title: str,
) -> list[FilmSearchResult]:
    candidate_by_qid = {candidate.qid: candidate for candidate in candidates}
    films: dict[str, dict[str, Any]] = {}
    for row in sparql_bindings(payload):
        qid = _qid_from_binding(row, "film")
        candidate = candidate_by_qid.get(qid)
        if candidate is None:
            continue
        label = _label_from_binding(row, "film", fallback=candidate.label)
        film_data = films.setdefault(
            qid,
            {
                "candidate": candidate,
                "label": label,
                "dates": set(),
                "directors": {},
            },
        )
        film_data["label"] = _label_from_binding(
            row,
            "film",
            fallback=film_data["label"],
        )
        release_date = _binding_value(row, "releaseDate")
        if release_date:
            film_data["dates"].add(release_date)
        if _binding_value(row, "director"):
            director_qid = _qid_from_binding(row, "director")
            film_data["directors"][director_qid] = WikidataEntity(
                qid=director_qid,
                label=_label_from_binding(row, "director", fallback=director_qid),
            )

    candidate_order = {candidate.qid: candidate.order for candidate in candidates}
    normalized_input = _normalized_title(title)
    results: list[FilmSearchResult] = []
    for qid, data in films.items():
        candidate = data["candidate"]
        label = data["label"]
        exact = (
            _normalized_title(label) == normalized_input
            or _normalized_title(candidate.label) == normalized_input
        )
        dates = data["dates"]
        minimum_date = min(dates, key=_date_key) if dates else None
        directors = tuple(
            sorted(data["directors"].values(), key=lambda entity: entity.qid)
        )
        results.append(
            FilmSearchResult(
                film=WikidataEntity(qid=qid, label=label),
                year=_year_from_date(minimum_date) if minimum_date else None,
                directors=directors,
                search_label=candidate.label,
                exact_title=exact,
            )
        )

    results.sort(
        key=lambda result: (
            not result.exact_title,
            candidate_order[result.film.qid],
        )
    )
    return results


def _parse_people(payload: dict[str, Any]) -> tuple[tuple[WikidataEntity, ...], tuple[WikidataEntity, ...]]:
    grouped: dict[str, dict[str, WikidataEntity]] = {
        "réalisateur": {},
        "producteur": {},
    }
    for row in sparql_bindings(payload):
        relation = _binding_value(row, "relation")
        if relation not in grouped:
            continue
        person = _entity_from_binding(row, "person", "person")
        grouped[relation][person.qid] = person
    return (
        tuple(sorted(grouped["réalisateur"].values(), key=lambda entity: entity.qid)),
        tuple(sorted(grouped["producteur"].values(), key=lambda entity: entity.qid)),
    )


def _parse_distribution(payload: dict[str, Any]) -> tuple[tuple[WikidataEntity, ...], int]:
    actors: dict[str, WikidataEntity] = {}
    total_actors = 0
    for row in sparql_bindings(payload):
        total_value = _binding_value(row, "totalActors")
        if total_value and total_value.isdigit():
            total_actors = int(total_value)
        if _binding_value(row, "actor"):
            actor = _entity_from_binding(row, "actor", "actor")
            actors[actor.qid] = actor
    return tuple(list(actors.values())[:ACTOR_RESULT_LIMIT]), total_actors


def _parse_labeled_entities(payload: dict[str, Any]) -> tuple[WikidataEntity, ...]:
    label_priority = {"fr": 0, "en": 1, "mul": 2}
    entities: dict[str, tuple[int, str]] = {}
    for row in sparql_bindings(payload):
        if not _binding_value(row, "entity"):
            continue
        qid = _qid_from_binding(row, "entity")
        label_binding = row.get("entityLabel")
        label = _binding_value(row, "entityLabel")
        language = label_binding.get("xml:lang") if isinstance(label_binding, dict) else None
        priority = label_priority.get(language, 3)
        candidate = (priority, label or qid)
        if qid not in entities or candidate[0] < entities[qid][0]:
            entities[qid] = candidate
    return tuple(
        WikidataEntity(qid=qid, label=label)
        for qid, (_, label) in sorted(entities.items())
    )


def _parse_release_date(payload: dict[str, Any]) -> str | None:
    release_dates: set[str] = set()
    for row in sparql_bindings(payload):
        release_date = _binding_value(row, "releaseDate")
        if release_date:
            release_dates.add(release_date)
    return min(release_dates, key=_date_key) if release_dates else None


def _person_role_property(role: str) -> str:
    for supported_role, property_path in PERSON_ROLE_PROPERTIES.items():
        if role == supported_role:
            return property_path
    raise ValueError(f"Rôle de personne non pris en charge : {role!r}")


def _parse_person_candidates(
    payload: dict[str, Any],
    candidates: list[_SearchCandidate],
) -> tuple[PersonCandidate, ...]:
    candidates_by_qid = {candidate.qid: candidate for candidate in candidates}
    validated: dict[str, PersonCandidate] = {}
    for row in sparql_bindings(payload):
        qid = _qid_from_binding(row, "person")
        candidate = candidates_by_qid.get(qid)
        if candidate is None:
            continue

        birth_year_value = _binding_value(row, "birthYear")
        birth_year = (
            int(birth_year_value)
            if birth_year_value is not None and birth_year_value.isdigit()
            else None
        )
        description = None
        description_language = None
        for language in ("Fr", "En", "Mul"):
            value = _binding_value(row, f"description{language}")
            if value:
                description = value
                description_language = language.lower()
                break

        validated[qid] = PersonCandidate(
            person=_entity_from_binding(row, "person", "person"),
            birth_year=birth_year,
            description=description,
            description_language=description_language,
            order=candidate.order,
        )
    return tuple(sorted(validated.values(), key=lambda item: item.order))


def search_people(name: str, role: PersonRole) -> tuple[PersonCandidate, ...]:
    """Cherche puis valide des humains ayant un film dans le rôle demandé."""
    if not isinstance(name, str):
        raise TypeError("Le nom recherché doit être du texte.")
    if not name.strip():
        return ()
    role_property = _person_role_property(role)
    candidates = _search_entity_candidates(name.strip())
    if not candidates:
        return ()

    payload = query_sparql(
        "wikidata_personnes_validation.rq",
        {
            "__PERSON_QID_VALUES__": format_qid_values(
                [candidate.qid for candidate in candidates]
            ),
            "__ROLE_PROPERTY__": role_property,
        },
    )
    return _parse_person_candidates(payload, candidates)


def get_person_films(qid: str, role: PersonRole) -> tuple[PersonFilm, ...]:
    """Récupère au plus 20 films légers pour une personne et un rôle."""
    qid = validate_qid(qid)
    role_property = _person_role_property(role)
    payload = query_sparql(
        "wikidata_personne_films.rq",
        {
            "__PERSON_QID__": f"wd:{qid}",
            "__ROLE_PROPERTY__": role_property,
        },
    )

    films: dict[str, PersonFilm] = {}
    for row in sparql_bindings(payload):
        film_qid = _qid_from_binding(row, "film")
        release_date = _binding_value(row, "releaseDate")
        current = films.get(film_qid)
        candidate = PersonFilm(
            film=_entity_from_binding(row, "film", "film"),
            year=_year_from_date(release_date) if release_date else None,
            release_date=release_date,
        )
        if current is None or (
            current.release_date is None
            and candidate.release_date is not None
        ):
            films[film_qid] = candidate

    defined = sorted(
        (film for film in films.values() if film.release_date is not None),
        key=lambda film: (film.release_date or "", film.film.qid),
        reverse=True,
    )
    undated = sorted(
        (film for film in films.values() if film.release_date is None),
        key=lambda film: film.film.qid,
    )
    return tuple((defined + undated)[:20])


def get_person_film_total(qid: str, role: PersonRole) -> PersonFilmTotal:
    """Compte au plus 21 films ; 21 indique un total d'au moins 21."""
    qid = validate_qid(qid)
    role_property = _person_role_property(role)
    payload = query_sparql(
        "wikidata_personne_films_total.rq",
        {
            "__PERSON_QID__": f"wd:{qid}",
            "__ROLE_PROPERTY__": role_property,
        },
    )
    bindings = sparql_bindings(payload)
    if len(bindings) != 1:
        raise InvalidSparqlResponseError(
            "La réponse au total de films ne contient pas une ligne unique."
        )
    total_value = _binding_value(bindings[0], "total")
    if total_value is None or not total_value.isdigit():
        raise InvalidSparqlResponseError(
            "La réponse au total de films n'est pas un entier valide."
        )
    total = int(total_value)
    if total > PERSON_FILM_TOTAL_LIMIT:
        raise InvalidSparqlResponseError(
            "Le total de films dépasse la borne configurée."
        )
    return PersonFilmTotal(
        value=total,
        is_lower_bound=total == PERSON_FILM_TOTAL_LIMIT,
    )


def _parse_film_details(
    qid: str,
    people_payload: dict[str, Any],
    distribution_payload: dict[str, Any],
    genres_payload: dict[str, Any],
    countries_payload: dict[str, Any],
    release_date_payload: dict[str, Any],
    fallback_label: str,
) -> FilmDetails:
    directors, producers = _parse_people(people_payload)
    actors, total_actors = _parse_distribution(distribution_payload)
    genres = _parse_labeled_entities(genres_payload)
    countries = _parse_labeled_entities(countries_payload)
    release_date = _parse_release_date(release_date_payload)
    return FilmDetails(
        film=WikidataEntity(qid=qid, label=fallback_label),
        directors=directors,
        producers=producers,
        actors=actors,
        total_actors=total_actors,
        genres=genres,
        countries=countries,
        release_date=release_date,
    )


def get_film_details(qid: str, fallback_label: str) -> FilmDetails:
    """Récupère les détails et utilise le titre connu par la recherche comme libellé."""
    qid = validate_qid(qid)
    if not isinstance(fallback_label, str) or not fallback_label.strip():
        raise ValueError("Le libellé connu par la recherche doit être renseigné.")
    fallback_label = fallback_label.strip()
    replacement = {"__FILM_QID__": f"wd:{qid}"}
    people_payload = query_sparql("film_personnes.rq", replacement)
    distribution_payload = query_sparql("film_distribution.rq", replacement)
    genres_payload = query_sparql("film_genres.rq", replacement)
    countries_payload = query_sparql("film_pays.rq", replacement)
    release_date_payload = query_sparql("film_date_sortie.rq", replacement)
    return _parse_film_details(
        qid,
        people_payload,
        distribution_payload,
        genres_payload,
        countries_payload,
        release_date_payload,
        fallback_label,
    )
