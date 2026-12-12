"""Helpers purs pour les décisions d'état de l'interface CineGraph."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Mapping

from cinegraph.graph_model import KnowledgeGraph
from cinegraph.models import (
    ErrorFamily,
    PersonSearchResult,
    SourceName,
    SourceResult,
)
from cinegraph.wikidata import FilmSearchResult, PersonCandidate

GRAPH_KEY = "cinegraph_graph"
MERGED_FILM_KEY = "cinegraph_merged_film"
SELECTED_NODE_KEY = "cinegraph_selected_node_id"
EXPLORED_NODE_IDS_KEY = "cinegraph_explored_node_ids"
PENDING_EXPLORATION_NODE_KEY = "cinegraph_pending_exploration_node_id"
CANDIDATES_KEY = "cinegraph_candidates"
PENDING_TITLE_KEY = "cinegraph_pending_title"
SOURCES_KEY = "cinegraph_sources"
SUCCESS_KEY = "cinegraph_success_message"
INFO_KEY = "cinegraph_info_message"
ERROR_KEY = "cinegraph_error_message"
WARNING_KEY = "cinegraph_source_warning"
ACTOR_WARNING_KEY = "cinegraph_actor_warning"
INPUT_WARNING_KEY = "cinegraph_input_warning"
CANDIDATE_WIDGET_KEY = "cinegraph_candidate_qid"
PERSON_CANDIDATES_KEY = "cinegraph_person_candidates"
PENDING_PERSON_NAME_KEY = "cinegraph_pending_person_name"
PENDING_PERSON_ROLE_KEY = "cinegraph_pending_person_role"
PERSON_CANDIDATE_WIDGET_KEY = "cinegraph_person_candidate_qid"


@dataclass(frozen=True)
class StatusMessage:
    """Message préparé sans dépendance à Streamlit."""

    level: Literal["info", "warning", "error"]
    text: str


def _family_message(
    family: ErrorFamily,
    source: SourceName,
    http_status_code: int | None = None,
    retry_after_seconds: int | None = None,
) -> StatusMessage:
    source_label = {"wikidata": "Wikidata", "dbpedia": "DBpedia"}[source]
    if family == "connection":
        text = f"Connexion impossible à {source_label}."
        level: Literal["info", "warning", "error"] = (
            "error" if source == "wikidata" else "warning"
        )
    elif family == "read_timeout":
        text = f"Le délai de lecture de {source_label} a expiré."
        level = "error" if source == "wikidata" else "warning"
    elif family == "http":
        if http_status_code == 400:
            text = f"Requête incorrecte envoyée à {source_label} (HTTP 400)."
        elif http_status_code == 429:
            text = f"Limite de requêtes atteinte chez {source_label} (HTTP 429)."
            if retry_after_seconds is not None:
                if retry_after_seconds == 0:
                    text += " Le serveur autorise une nouvelle tentative immédiate."
                elif retry_after_seconds % 60 == 0:
                    minutes = retry_after_seconds // 60
                    unit = "minute" if minutes == 1 else "minutes"
                    text += f" Réessayez dans {minutes} {unit}."
                else:
                    unit = "seconde" if retry_after_seconds == 1 else "secondes"
                    text += f" Réessayez dans {retry_after_seconds} {unit}."
            else:
                text += " Attendez une minute avant de réessayer."
        elif (
            http_status_code is not None
            and 500 <= http_status_code <= 599
        ):
            text = (
                f"Service {source_label} indisponible "
                f"(HTTP {http_status_code}). Réessayez plus tard."
            )
        elif http_status_code is not None:
            text = (
                f"{source_label} a répondu avec une erreur HTTP "
                f"{http_status_code}."
            )
        else:
            text = f"{source_label} a répondu avec une erreur HTTP."
        level = "error" if source == "wikidata" else "warning"
    elif family == "invalid_response":
        text = f"La réponse reçue de {source_label} est invalide."
        level = "error" if source == "wikidata" else "warning"
    elif family == "empty":
        if source == "wikidata":
            return StatusMessage(
                "info",
                "Aucun film correspondant n'a été trouvé sur Wikidata.",
            )
        return StatusMessage(
            "warning",
            "Aucune ressource DBpedia liée par `owl:sameAs` n'a été trouvée ; "
            "le graphe Wikidata est conservé.",
        )
    else:
        raise ValueError(f"Famille d'erreur inconnue : {family!r}")

    if source == "dbpedia":
        text += " Les données Wikidata sont conservées."
    return StatusMessage(level, text)


def choose_homonym(
    candidates: tuple[FilmSearchResult, ...],
    selected_qid: str,
) -> FilmSearchResult:
    """Renvoie le candidat explicitement sélectionné par son QID."""
    for candidate in candidates:
        if candidate.film.qid == selected_qid:
            return candidate
    raise ValueError(f"Aucun film candidat ne correspond au QID {selected_qid!r}.")


def choose_person_homonym(
    candidates: tuple[PersonCandidate, ...],
    selected_qid: str,
) -> PersonCandidate:
    """Renvoie le candidat personne explicitement sélectionné par son QID."""
    for candidate in candidates:
        if candidate.person.qid == selected_qid:
            return candidate
    raise ValueError(
        f"Aucune personne candidate ne correspond au QID {selected_qid!r}."
    )


def select_graph_node(
    graph: KnowledgeGraph,
    clicked_node_id: str | None,
    selected_node_id: str | None = None,
) -> str | None:
    """Accepte un clic connu, sinon conserve une sélection encore valide."""
    if clicked_node_id in graph.nodes:
        return clicked_node_id
    if selected_node_id in graph.nodes:
        return selected_node_id
    return None


def initial_session_values() -> dict[str, object]:
    """Construit les valeurs initiales de session sans modifier un état existant."""
    return {
        GRAPH_KEY: KnowledgeGraph(),
        MERGED_FILM_KEY: None,
        SELECTED_NODE_KEY: None,
        EXPLORED_NODE_IDS_KEY: set(),
        PENDING_EXPLORATION_NODE_KEY: None,
        CANDIDATES_KEY: (),
        PENDING_TITLE_KEY: "",
        PERSON_CANDIDATES_KEY: (),
        PENDING_PERSON_NAME_KEY: "",
        PENDING_PERSON_ROLE_KEY: None,
        SOURCES_KEY: (),
        SUCCESS_KEY: None,
        INFO_KEY: None,
        ERROR_KEY: None,
        WARNING_KEY: None,
        ACTOR_WARNING_KEY: None,
        INPUT_WARNING_KEY: None,
    }


def reset_session_state(
    current_state: Mapping[str, object],
    *,
    clear_candidate_widget: bool = True,
) -> dict[str, object]:
    """Renvoie un état réinitialisé en préservant les clés sans rapport."""
    reset_state = dict(current_state)
    reset_state.update(initial_session_values())
    if clear_candidate_widget:
        reset_state.pop(CANDIDATE_WIDGET_KEY, None)
    return reset_state


def message_for_status(result: SourceResult) -> StatusMessage | None:
    """Prépare le message utilisateur associé au statut de récupération."""
    if result.status == "selection_required":
        if not result.candidates:
            return StatusMessage(
                "error",
                "Plusieurs résultats sont attendus, mais aucun candidat n'a été fourni.",
            )
        return StatusMessage(
            "info",
            result.warning or "Choisissez le film correspondant à votre recherche.",
        )

    if result.status == "empty":
        if result.family is not None:
            return _family_message(
                result.family,
                result.issue_source or result.source,
                result.http_status_code,
                result.http_retry_after_seconds,
            )
        return StatusMessage(
            "info",
            result.warning or "Aucun film correspondant n'a été trouvé.",
        )

    if result.status == "error":
        if result.family is not None:
            return _family_message(
                result.family,
                result.issue_source or result.source,
                result.http_status_code,
                result.http_retry_after_seconds,
            )
        return StatusMessage(
            "error",
            result.error or "La recherche a échoué depuis Wikidata.",
        )

    if result.status in {"success", "partial"} and result.data is None:
        return StatusMessage(
            "error",
            "La recherche n'a fourni aucune donnée exploitable.",
        )

    if result.status == "partial" and result.warning:
        if result.family is not None:
            return _family_message(
                result.family,
                result.issue_source or "dbpedia",
                result.http_status_code,
                result.http_retry_after_seconds,
            )
        return StatusMessage("warning", result.warning)

    return None


def message_for_person_status(
    result: PersonSearchResult,
) -> StatusMessage | None:
    """Prépare un message en français pour une recherche par personne."""
    if result.status == "selection_required":
        if not result.candidates:
            return StatusMessage(
                "error",
                "Plusieurs personnes sont attendues, mais aucun candidat n'a été fourni.",
            )
        return StatusMessage(
            "info",
            result.warning or "Choisissez la personne correspondante.",
        )

    if result.status == "empty":
        if result.family == "empty" and result.issue_source == "wikidata":
            return StatusMessage(
                "info",
                "Aucune personne correspondante n'a été trouvée sur Wikidata.",
            )
        if result.family is not None:
            return _family_message(
                result.family,
                result.issue_source or result.source,
                result.http_status_code,
                result.http_retry_after_seconds,
            )
        return StatusMessage(
            "info",
            result.warning or "Aucune personne correspondante n'a été trouvée.",
        )

    if result.status == "error":
        if result.family is not None:
            return _family_message(
                result.family,
                result.issue_source or result.source,
                result.http_status_code,
                result.http_retry_after_seconds,
            )
        return StatusMessage(
            "error",
            result.error or "La recherche de personne a échoué depuis Wikidata.",
        )

    if result.status == "partial" and result.warning:
        if result.family is not None:
            return _family_message(
                result.family,
                result.issue_source or "wikidata",
                result.http_status_code,
                result.http_retry_after_seconds,
            )
        return StatusMessage("warning", result.warning)

    if result.status in {"success", "partial"} and result.data is None:
        return StatusMessage(
            "error",
            "La recherche de personne n'a fourni aucune donnée exploitable.",
        )
    return None
