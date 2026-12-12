"""Interface Streamlit de CineGraph."""

from __future__ import annotations

import sys
from pathlib import Path

SOURCE_DIRECTORY = Path(__file__).resolve().parent / "src"
if str(SOURCE_DIRECTORY) not in sys.path:
    sys.path.insert(0, str(SOURCE_DIRECTORY))

import streamlit as st

from cinegraph.app_logic import (
    ACTOR_WARNING_KEY as _ACTOR_WARNING_KEY,
    CANDIDATE_WIDGET_KEY as _CANDIDATE_WIDGET_KEY,
    CANDIDATES_KEY as _CANDIDATES_KEY,
    ERROR_KEY as _ERROR_KEY,
    EXPLORED_NODE_IDS_KEY as _EXPLORED_NODE_IDS_KEY,
    GRAPH_KEY as _GRAPH_KEY,
    INFO_KEY as _INFO_KEY,
    INPUT_WARNING_KEY as _INPUT_WARNING_KEY,
    MERGED_FILM_KEY as _MERGED_FILM_KEY,
    PENDING_EXPLORATION_NODE_KEY as _PENDING_EXPLORATION_NODE_KEY,
    PERSON_CANDIDATES_KEY as _PERSON_CANDIDATES_KEY,
    PERSON_CANDIDATE_WIDGET_KEY as _PERSON_CANDIDATE_WIDGET_KEY,
    PENDING_PERSON_NAME_KEY as _PENDING_PERSON_NAME_KEY,
    PENDING_PERSON_ROLE_KEY as _PENDING_PERSON_ROLE_KEY,
    PENDING_TITLE_KEY as _PENDING_TITLE_KEY,
    SELECTED_NODE_KEY as _SELECTED_NODE_KEY,
    SOURCES_KEY as _SOURCES_KEY,
    SUCCESS_KEY as _SUCCESS_KEY,
    WARNING_KEY as _WARNING_KEY,
    StatusMessage,
    choose_homonym,
    choose_person_homonym,
    initial_session_values,
    message_for_person_status,
    message_for_status,
    reset_session_state,
    select_graph_node,
)
from cinegraph.config import EXPLORATION_NODE_LIMIT, GRAPH_NODE_LIMIT
from cinegraph.fetch import (
    ExplorationFetchResult,
    fetch_exploration,
    fetch_film_cached,
    fetch_person_cached,
    fetch_person_candidate,
    film_data_from_exploration,
)
from cinegraph.graph_model import (
    GraphNode,
    KnowledgeGraph,
    add_to_graph,
    build_film_graph,
    build_person_exploration_graph,
    build_person_graph,
)
from cinegraph.graph_view import (
    render_graph_canvas,
    render_legend,
    render_node_count,
    render_node_details,
)
from cinegraph.exploration_logic import (
    exploration_availability,
    limit_exploration_batch,
)
from cinegraph.merge import merge_film_data
from cinegraph.models import FilmSearchResult, PersonSearchResult, SourceResult
from cinegraph.sparql_client import request_sequence
from cinegraph.wikidata import PersonCandidate, PersonRole


def _clear_result_state(*, clear_candidate_widget: bool = True) -> None:
    reset_state = reset_session_state(
        st.session_state,
        clear_candidate_widget=clear_candidate_widget,
    )
    for key in initial_session_values():
        st.session_state[key] = reset_state[key]
    if clear_candidate_widget:
        st.session_state.pop(_CANDIDATE_WIDGET_KEY, None)
        st.session_state.pop(_PERSON_CANDIDATE_WIDGET_KEY, None)


def _initialize_session_state() -> None:
    for key, value in initial_session_values().items():
        if key not in st.session_state:
            st.session_state[key] = value


def _candidate_label(candidate: FilmSearchResult) -> str:
    directors = ", ".join(person.label for person in candidate.directors)
    if not directors:
        directors = "non renseigné"
    return (
        f"{candidate.film.label} — {candidate.year_display} — "
        f"Réalisateur(s) : {directors} — QID {candidate.film.qid}"
    )


def _person_candidate_label(candidate: PersonCandidate) -> str:
    birth_year = (
        str(candidate.birth_year)
        if candidate.birth_year is not None
        else "naissance inconnue"
    )
    return (
        f"{candidate.person.label} — {birth_year} — "
        f"QID {candidate.person.qid}"
    )


def _person_role(search_type: str) -> PersonRole | None:
    if search_type == "Acteur":
        return "Acteur"
    if search_type == "Réalisateur":
        return "Réalisateur"
    if search_type == "Producteur":
        return "Producteur"
    return None


def _actor_limit_message(displayed: int, total: int) -> str:
    noun = "acteur affiché" if displayed == 1 else "acteurs affichés"
    return f"{displayed} {noun} sur {total}."


def _store_status_message(message: StatusMessage) -> None:
    message_keys = {
        "info": _INFO_KEY,
        "warning": _WARNING_KEY,
        "error": _ERROR_KEY,
    }
    st.session_state[message_keys[message.level]] = message.text


def _apply_fetch_result(title: str, result: SourceResult) -> None:
    message = message_for_status(result)
    if message is not None:
        _store_status_message(message)

    if result.status == "selection_required":
        if not result.candidates:
            return
        st.session_state[_CANDIDATES_KEY] = result.candidates
        st.session_state[_PENDING_TITLE_KEY] = title
        return

    if result.status in {"empty", "error"}:
        return

    if result.status not in {"success", "partial"} or result.data is None:
        if message is None:
            st.session_state[_ERROR_KEY] = (
                "La recherche n'a fourni aucune donnée exploitable."
            )
        return

    merged_film = merge_film_data(result.data)
    nodes, edges = build_film_graph(merged_film)
    graph = KnowledgeGraph()
    add_to_graph(graph, nodes, edges)

    st.session_state[_GRAPH_KEY] = graph
    st.session_state[_MERGED_FILM_KEY] = merged_film
    st.session_state[_SELECTED_NODE_KEY] = None
    st.session_state[_CANDIDATES_KEY] = ()
    st.session_state[_PENDING_TITLE_KEY] = ""
    st.session_state[_SOURCES_KEY] = merged_film.sources
    st.session_state[_SUCCESS_KEY] = f"Film chargé : {merged_film.label}."
    st.session_state[_ACTOR_WARNING_KEY] = (
        _actor_limit_message(len(result.data.actors), result.data.total_actors)
        if result.data.total_actors > len(result.data.actors)
        else None
    )


def _apply_person_result(
    name: str,
    role: PersonRole,
    result: PersonSearchResult,
) -> None:
    message = message_for_person_status(result)
    if message is not None:
        _store_status_message(message)

    if result.status == "selection_required":
        if not result.candidates:
            return
        st.session_state[_PERSON_CANDIDATES_KEY] = result.candidates
        st.session_state[_PENDING_PERSON_NAME_KEY] = name
        st.session_state[_PENDING_PERSON_ROLE_KEY] = role
        return

    if result.status in {"empty", "error"} or result.data is None:
        return

    nodes, edges = build_person_graph(result.data)
    graph = KnowledgeGraph()
    add_to_graph(graph, nodes, edges)
    person_node_id = f"wd:{result.data.candidate.person.qid}"
    st.session_state[_GRAPH_KEY] = graph
    st.session_state[_MERGED_FILM_KEY] = None
    st.session_state[_SELECTED_NODE_KEY] = person_node_id
    st.session_state[_CANDIDATES_KEY] = ()
    st.session_state[_PENDING_TITLE_KEY] = ""
    st.session_state[_PERSON_CANDIDATES_KEY] = ()
    st.session_state[_PENDING_PERSON_NAME_KEY] = ""
    st.session_state[_PENDING_PERSON_ROLE_KEY] = None
    st.session_state[_SOURCES_KEY] = result.data.sources
    st.session_state[_SUCCESS_KEY] = (
        f"Personne chargée : {result.data.candidate.person.label}."
    )
    total_films = result.data.total_films
    if total_films is not None and (
        total_films.is_lower_bound or total_films.value > len(result.data.films)
    ):
        film_noun = (
            "film affiché"
            if len(result.data.films) == 1
            else "films affichés"
        )
        st.session_state[_ACTOR_WARNING_KEY] = (
            f"{len(result.data.films)} {film_noun} sur "
            f"{total_films.display}."
        )


def _search_film(title: str, selected_qid: str | None = None) -> None:
    _clear_result_state()
    with st.status(
        "Chargement des données : 0 appels effectués",
        expanded=False,
    ) as progress:
        with request_sequence(
            lambda count: progress.update(
                label=f"Chargement des données : {count} appels effectués"
            )
        ) as sequence:
            result = fetch_film_cached(title, selected_qid=selected_qid)
        progress.update(
            label=(
                "Chargement terminé : "
                f"{sequence.request_count} appels effectués"
            ),
            state="complete",
        )
    _apply_fetch_result(title, result)


def _search_person(
    name: str,
    role: PersonRole,
    candidate: PersonCandidate | None = None,
) -> None:
    _clear_result_state()
    with st.status(
        "Chargement des données : 0 appels effectués",
        expanded=False,
    ) as progress:
        with request_sequence(
            lambda count: progress.update(
                label=f"Chargement des données : {count} appels effectués"
            )
        ) as sequence:
            if candidate is None:
                result = fetch_person_cached(name, role)
            else:
                result = fetch_person_candidate(candidate, role)
        progress.update(
            label=(
                "Chargement terminé : "
                f"{sequence.request_count} appels effectués"
            ),
            state="complete",
        )
    _apply_person_result(name, role, result)


def _exploration_error_message(result: ExplorationFetchResult) -> str:
    message = result.error or "L'exploration a échoué depuis Wikidata."
    if result.http_status_code == 429:
        retry_after = result.http_retry_after_seconds
        if retry_after is None:
            message += " Attendez une minute avant de réessayer."
        elif retry_after == 0:
            message += " Le serveur autorise une nouvelle tentative immédiate."
        elif retry_after % 60 == 0:
            minutes = retry_after // 60
            unit = "minute" if minutes == 1 else "minutes"
            message += f" Réessayez dans {minutes} {unit}."
        else:
            unit = "seconde" if retry_after == 1 else "secondes"
            message += f" Réessayez dans {retry_after} {unit}."
    elif (
        result.http_status_code is not None
        and 500 <= result.http_status_code <= 599
    ):
        message += " Réessayez plus tard."
    return message


def _explore_selected_node(node: GraphNode) -> None:
    availability = exploration_availability(
        node,
        set(st.session_state[_EXPLORED_NODE_IDS_KEY]),
    )
    if not availability.button_visible or availability.button_disabled:
        if availability.message is not None:
            st.session_state[_INFO_KEY] = availability.message
        return

    for key in (_SUCCESS_KEY, _INFO_KEY, _ERROR_KEY, _WARNING_KEY, _ACTOR_WARNING_KEY):
        st.session_state[key] = None

    with st.status(
        "Exploration : 0 tentatives réseau effectuées",
        expanded=False,
    ) as progress:
        result = fetch_exploration(
            node,
            lambda count: progress.update(
                label=f"Exploration : {count} tentatives réseau effectuées"
            ),
        )
        progress.update(
            label=(
                f"Exploration terminée : {result.attempts_made} "
                "tentatives réseau effectuées"
                if result.succeeded
                else f"Exploration arrêtée : {result.attempts_made} "
                "tentatives réseau effectuées"
            ),
            state="complete" if result.succeeded else "error",
        )

    if not result.succeeded or result.data is None:
        st.session_state[_ERROR_KEY] = _exploration_error_message(result)
        return

    graph: KnowledgeGraph = st.session_state[_GRAPH_KEY]
    try:
        if node.type == "Film":
            if result.data.film_details is None:
                raise ValueError(
                    "La réponse ne contient pas les détails complets du film."
                )
            film_data = film_data_from_exploration(result.data.film_details)
            merged_film = merge_film_data(film_data)
            new_nodes, new_edges = build_film_graph(merged_film)
        else:
            role = _person_role(node.type)
            if role is None:
                raise ValueError(
                    "Le type de personne sélectionné n'est pas pris en charge."
                )
            new_nodes, new_edges = build_person_exploration_graph(
                node,
                role,
                result.data.person_films,
            )
        batch = limit_exploration_batch(graph, new_nodes, new_edges)
    except ValueError as exc:
        error = (
            f"Les données récupérées ne peuvent pas être ajoutées au graphe : {exc}"
        )
        st.session_state[_ERROR_KEY] = error
        return

    staged_graph = KnowledgeGraph(
        nodes=dict(graph.nodes),
        edges=dict(graph.edges),
    )
    add_to_graph(
        staged_graph,
        batch.nodes,
        batch.edges,
        max_nodes=GRAPH_NODE_LIMIT,
    )
    added_count = len(set(staged_graph.nodes) - set(graph.nodes))
    st.session_state[_GRAPH_KEY] = staged_graph
    st.session_state[_EXPLORED_NODE_IDS_KEY] = (
        set(st.session_state[_EXPLORED_NODE_IDS_KEY]) | {node.id}
    )
    st.session_state[_SOURCES_KEY] = tuple(
        dict.fromkeys((*st.session_state[_SOURCES_KEY], "wikidata"))
    )
    if batch.omitted_node_count:
        st.session_state[_SUCCESS_KEY] = (
            f"{added_count} nœuds ajoutés, {batch.omitted_node_count} "
            f"non ajoutés (plafond de {EXPLORATION_NODE_LIMIT} par exploration)"
        )
    else:
        noun = "nœud ajouté" if added_count == 1 else "nœuds ajoutés"
        st.session_state[_SUCCESS_KEY] = f"{added_count} {noun}."


def _queue_exploration(node_id: str) -> None:
    st.session_state[_PENDING_EXPLORATION_NODE_KEY] = node_id


def _process_pending_exploration() -> None:
    node_id = st.session_state[_PENDING_EXPLORATION_NODE_KEY]
    if not isinstance(node_id, str):
        return
    st.session_state[_PENDING_EXPLORATION_NODE_KEY] = None
    graph: KnowledgeGraph = st.session_state[_GRAPH_KEY]
    node = graph.nodes.get(node_id)
    if node is None:
        st.session_state[_ERROR_KEY] = (
            "Le nœud sélectionné n'est plus présent dans le graphe."
        )
        return
    _explore_selected_node(node)


def _load_selected_candidate() -> None:
    candidates = st.session_state[_CANDIDATES_KEY]
    selected_qid = st.session_state.get(_CANDIDATE_WIDGET_KEY)
    if not candidates or not isinstance(selected_qid, str):
        return

    try:
        candidate = choose_homonym(candidates, selected_qid)
    except ValueError as exc:
        st.session_state[_ERROR_KEY] = str(exc)
        return

    _search_film(
        st.session_state[_PENDING_TITLE_KEY],
        selected_qid=candidate.film.qid,
    )


def _render_candidate_picker() -> None:
    candidates = st.session_state[_CANDIDATES_KEY]
    if not candidates:
        return

    candidate_by_qid = {
        candidate.film.qid: candidate for candidate in candidates
    }
    st.selectbox(
        "Choisissez le film",
        options=list(candidate_by_qid),
        format_func=lambda qid: _candidate_label(candidate_by_qid[qid]),
        key=_CANDIDATE_WIDGET_KEY,
        index=None,
        placeholder="Choisissez un film pour le charger",
        on_change=_load_selected_candidate,
    )


def _load_selected_person_candidate() -> None:
    candidates = st.session_state[_PERSON_CANDIDATES_KEY]
    selected_qid = st.session_state.get(_PERSON_CANDIDATE_WIDGET_KEY)
    role = st.session_state.get(_PENDING_PERSON_ROLE_KEY)
    name = st.session_state.get(_PENDING_PERSON_NAME_KEY)
    if (
        not candidates
        or not isinstance(selected_qid, str)
        or not isinstance(role, str)
        or not isinstance(name, str)
    ):
        return
    person_role = _person_role(role)
    if person_role is None:
        return
    try:
        candidate = choose_person_homonym(candidates, selected_qid)
    except ValueError as exc:
        st.session_state[_ERROR_KEY] = str(exc)
        return
    _search_person(
        name,
        person_role,
        candidate=candidate,
    )


def _render_person_candidate_picker() -> None:
    candidates = st.session_state[_PERSON_CANDIDATES_KEY]
    if not candidates:
        return
    candidate_by_qid = {
        candidate.person.qid: candidate for candidate in candidates
    }
    st.selectbox(
        "Choisissez la personne",
        options=list(candidate_by_qid),
        format_func=lambda qid: _person_candidate_label(candidate_by_qid[qid]),
        key=_PERSON_CANDIDATE_WIDGET_KEY,
        index=None,
        placeholder="Choisissez une personne pour charger ses films",
        on_change=_load_selected_person_candidate,
    )


def _render_messages() -> None:
    input_warning = st.session_state[_INPUT_WARNING_KEY]
    if input_warning is not None:
        st.warning(input_warning)

    error = st.session_state[_ERROR_KEY]
    if error is not None:
        st.error(error)

    info = st.session_state[_INFO_KEY]
    if info is not None:
        st.info(info)

    success = st.session_state[_SUCCESS_KEY]
    if success is not None:
        st.success(success)

    source_warning = st.session_state[_WARNING_KEY]
    if source_warning is not None:
        st.warning(source_warning)

    actor_warning = st.session_state[_ACTOR_WARNING_KEY]
    if actor_warning is not None:
        st.warning(actor_warning)


def _render_graph_area() -> None:
    graph: KnowledgeGraph = st.session_state[_GRAPH_KEY]
    st.subheader("Graphe")
    if not graph.nodes:
        st.info("Le graphe apparaîtra ici après une recherche.")
        return

    source_labels = {
        "wikidata": "Wikidata",
        "dbpedia": "DBpedia",
    }
    sources = " et ".join(
        source_labels[source]
        for source in st.session_state[_SOURCES_KEY]
        if source in source_labels
    )
    st.caption(f"Sources du graphe : {sources}")

    graph_column, details_column = st.columns((2, 1), gap="medium")
    with graph_column:
        render_node_count(graph)
        previous_node_id = st.session_state[_SELECTED_NODE_KEY]
        clicked_node_id = render_graph_canvas(
            graph,
            previous_node_id,
        )
        selected_node_id = select_graph_node(
            graph,
            clicked_node_id,
            previous_node_id,
        )
        if selected_node_id != previous_node_id:
            st.session_state[_SELECTED_NODE_KEY] = selected_node_id

    with details_column:
        selected_node = graph.nodes.get(
            selected_node_id
        )
        availability = exploration_availability(
            selected_node,
            set(st.session_state[_EXPLORED_NODE_IDS_KEY]),
        )
        render_node_details(
            selected_node,
            exploration_message=availability.message,
        )
        if availability.button_visible and selected_node is not None:
            st.button(
                "Explorer ce nœud",
                disabled=availability.button_disabled,
                key="explore_node",
                on_click=_queue_exploration,
                args=(selected_node.id,),
            )

    with st.expander("Légende des types et des sources", expanded=False):
        render_legend()


st.set_page_config(page_title="CineGraph", page_icon="🎬", layout="wide")
_initialize_session_state()

st.title("CineGraph")
st.write(
    "Explorez les liens entre les films et les personnes à partir "
    "de Wikidata et DBpedia."
)

search_type = st.selectbox(
    "Type de recherche",
    options=["Film", "Acteur", "Réalisateur", "Producteur"],
    key="search_type",
)
search_term = st.text_input(
    "Titre du film" if search_type == "Film" else "Nom de la personne",
    placeholder=(
        "Ex. Inception"
        if search_type == "Film"
        else "Ex. Christopher Nolan"
    ),
    key="film_title",
)
search_column, reset_column = st.columns((1, 1))
with search_column:
    search_clicked = st.button("Rechercher", key="search")
with reset_column:
    reset_clicked = st.button("Réinitialiser le graphe", key="reset_graph")

if reset_clicked:
    _clear_result_state()
elif search_clicked:
    if not search_term.strip():
        st.session_state[_INPUT_WARNING_KEY] = (
            "Saisissez un titre de film ou un nom de personne pour lancer la recherche."
        )
        for key in (_INFO_KEY, _ERROR_KEY, _WARNING_KEY, _ACTOR_WARNING_KEY):
            st.session_state[key] = None
        st.session_state[_CANDIDATES_KEY] = ()
        st.session_state[_PENDING_TITLE_KEY] = ""
        st.session_state[_PERSON_CANDIDATES_KEY] = ()
        st.session_state[_PENDING_PERSON_NAME_KEY] = ""
        st.session_state[_PENDING_PERSON_ROLE_KEY] = None
        st.session_state.pop(_CANDIDATE_WIDGET_KEY, None)
        st.session_state.pop(_PERSON_CANDIDATE_WIDGET_KEY, None)
    else:
        if search_type == "Film":
            _search_film(search_term.strip())
        else:
            role = _person_role(search_type)
            if role is None:
                st.session_state[_ERROR_KEY] = (
                    "Le type de recherche sélectionné n'est pas pris en charge."
                )
            else:
                _search_person(search_term.strip(), role)

if search_type == "Film":
    _render_candidate_picker()
else:
    _render_person_candidate_picker()
_process_pending_exploration()
_render_messages()
_render_graph_area()
