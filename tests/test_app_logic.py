import pytest

from cinegraph.app_logic import (
    CANDIDATE_WIDGET_KEY,
    CANDIDATES_KEY,
    ERROR_KEY,
    EXPLORED_NODE_IDS_KEY,
    GRAPH_KEY,
    INFO_KEY,
    MERGED_FILM_KEY,
    PENDING_EXPLORATION_NODE_KEY,
    PENDING_TITLE_KEY,
    SELECTED_NODE_KEY,
    SOURCES_KEY,
    SUCCESS_KEY,
    WARNING_KEY,
    choose_homonym,
    initial_session_values,
    message_for_person_status,
    message_for_status,
    reset_session_state,
    select_graph_node,
)
from cinegraph.graph_model import GraphNode, KnowledgeGraph
from cinegraph.models import FilmData, PersonSearchResult, SourceResult
from cinegraph.wikidata import FilmSearchResult, WikidataEntity


def make_candidate(qid: str, title: str) -> FilmSearchResult:
    return FilmSearchResult(
        film=WikidataEntity(qid=qid, label=title),
        year=2010,
        directors=(),
        search_label=title,
        exact_title=True,
    )


def make_graph() -> KnowledgeGraph:
    return KnowledgeGraph(
        nodes={
            "wd:Q1": GraphNode(
                id="wd:Q1",
                label="Inception",
                type="Film",
                sources=("wikidata",),
                qid="Q1",
            )
        }
    )


def make_film_data() -> FilmData:
    return FilmData(
        film=WikidataEntity(qid="Q1", label="Inception"),
        year=None,
        directors=(),
        producers=(),
        actors=(),
        total_actors=0,
        genres=(),
        countries=(),
        release_date=None,
        dbpedia=None,
        sources=("wikidata",),
    )


def test_choose_homonym_returns_only_the_matching_qid():
    first = make_candidate("Q1", "Dune")
    second = make_candidate("Q2", "Dune")

    assert choose_homonym((first, second), "Q2") is second

    with pytest.raises(ValueError, match="Q3"):
        choose_homonym((first, second), "Q3")


def test_select_graph_node_uses_click_and_preserves_only_valid_selection():
    graph = make_graph()

    assert select_graph_node(graph, "wd:Q1") == "wd:Q1"
    assert select_graph_node(graph, "unknown", "wd:Q1") == "wd:Q1"
    assert select_graph_node(graph, "unknown", "missing") is None


def test_reset_session_state_returns_fresh_defaults_without_mutating_input():
    existing_graph = make_graph()
    current_state = {
        GRAPH_KEY: existing_graph,
        MERGED_FILM_KEY: object(),
        SELECTED_NODE_KEY: "wd:Q1",
        EXPLORED_NODE_IDS_KEY: {"wd:Q1"},
        PENDING_EXPLORATION_NODE_KEY: "wd:Q1",
        CANDIDATES_KEY: (make_candidate("Q2", "Dune"),),
        PENDING_TITLE_KEY: "Dune",
        SOURCES_KEY: ("wikidata",),
        SUCCESS_KEY: "old success",
        INFO_KEY: "old info",
        ERROR_KEY: "old error",
        WARNING_KEY: "old warning",
        CANDIDATE_WIDGET_KEY: "Q2",
        "unrelated": "keep",
    }

    reset = reset_session_state(current_state)

    assert reset[GRAPH_KEY] == KnowledgeGraph()
    assert reset[GRAPH_KEY] is not existing_graph
    assert reset[MERGED_FILM_KEY] is None
    assert reset[SELECTED_NODE_KEY] is None
    assert reset[EXPLORED_NODE_IDS_KEY] == set()
    assert reset[PENDING_EXPLORATION_NODE_KEY] is None
    assert reset[CANDIDATES_KEY] == ()
    assert reset[PENDING_TITLE_KEY] == ""
    assert reset[SOURCES_KEY] == ()
    assert reset[SUCCESS_KEY] is None
    assert reset[INFO_KEY] is None
    assert reset[ERROR_KEY] is None
    assert reset[WARNING_KEY] is None
    assert CANDIDATE_WIDGET_KEY not in reset
    assert reset["unrelated"] == "keep"
    assert current_state[GRAPH_KEY] is existing_graph
    assert current_state[SELECTED_NODE_KEY] == "wd:Q1"


def test_reset_session_state_can_preserve_candidate_widget():
    state = {CANDIDATE_WIDGET_KEY: "Q2"}

    reset = reset_session_state(state, clear_candidate_widget=False)

    assert reset[CANDIDATE_WIDGET_KEY] == "Q2"
    assert reset[GRAPH_KEY] == initial_session_values()[GRAPH_KEY]


def test_message_for_empty_and_error_statuses_uses_french_fallbacks():
    empty = message_for_status(SourceResult(source="wikidata", status="empty"))
    error = message_for_status(SourceResult(source="wikidata", status="error"))

    assert empty is not None
    assert (empty.level, empty.text) == (
        "info",
        "Aucun film correspondant n'a été trouvé.",
    )
    assert error is not None
    assert (error.level, error.text) == (
        "error",
        "La recherche a échoué depuis Wikidata.",
    )


def test_person_empty_status_does_not_say_that_no_film_was_found():
    message = message_for_person_status(
        PersonSearchResult(
            source="wikidata",
            status="empty",
            family="empty",
            issue_source="wikidata",
        )
    )

    assert message is not None
    assert message.level == "info"
    assert "Aucune personne" in message.text


@pytest.mark.parametrize(
    ("family", "expected_text"),
    [
        ("connection", "Connexion impossible"),
        ("read_timeout", "délai de lecture"),
        ("http", "erreur HTTP"),
        ("invalid_response", "réponse reçue"),
        ("empty", "Aucun film correspondant"),
    ],
)
@pytest.mark.parametrize("source", ["wikidata", "dbpedia"])
def test_message_for_each_error_family_and_source(family, expected_text, source):
    if source == "wikidata" and family == "empty":
        result = SourceResult(
            source="wikidata",
            status="empty",
            warning="Aucun film correspondant.",
            family=family,
            issue_source="wikidata",
        )
    elif source == "wikidata":
        result = SourceResult(
            source="wikidata",
            status="error",
            error="Erreur de récupération.",
            family=family,
            issue_source="wikidata",
        )
    else:
        expected_text = (
            "owl:sameAs" if family == "empty" else expected_text
        )
        result = SourceResult(
            source="wikidata",
            status="partial",
            data=make_film_data(),
            warning="Avertissement DBpedia.",
            family=family,
            issue_source="dbpedia",
        )

    message = message_for_status(result)

    assert message is not None
    assert expected_text in message.text
    if source == "wikidata":
        assert message.level == ("info" if family == "empty" else "error")
        assert "Wikidata" in message.text
    else:
        assert message.level == "warning"
        assert "DBpedia" in message.text
        assert "Wikidata" in message.text


@pytest.mark.parametrize(
    ("status_code", "expected_text"),
    [
        (400, "Requête incorrecte envoyée à Wikidata (HTTP 400)"),
        (429, "Attendez une minute avant de réessayer"),
        (503, "Service Wikidata indisponible (HTTP 503)"),
    ],
)
def test_http_error_message_includes_code_and_specific_advice(
    status_code,
    expected_text,
):
    message = message_for_status(
        SourceResult(
            source="wikidata",
            status="error",
            error=f"Erreur HTTP {status_code}.",
            family="http",
            issue_source="wikidata",
            http_status_code=status_code,
        )
    )

    assert message is not None
    assert message.level == "error"
    assert expected_text in message.text


def test_message_for_homonym_status_requires_candidates():
    no_candidates = message_for_status(
        SourceResult(source="wikidata", status="selection_required")
    )
    with_candidates = message_for_status(
        SourceResult(
            source="wikidata",
            status="selection_required",
            candidates=(make_candidate("Q2", "Dune"),),
            warning="Choisissez Dune.",
        )
    )

    assert no_candidates is not None
    assert no_candidates.level == "error"
    assert "aucun candidat" in no_candidates.text
    assert with_candidates is not None
    assert (with_candidates.level, with_candidates.text) == ("info", "Choisissez Dune.")


def test_message_for_partial_and_success_statuses():
    partial = message_for_status(
        SourceResult(
            source="wikidata",
            status="partial",
            data=make_film_data(),
            warning="DBpedia indisponible.",
        )
    )
    success = message_for_status(
        SourceResult(
            source="wikidata",
            status="success",
            data=make_film_data(),
        )
    )

    assert partial is not None
    assert (partial.level, partial.text) == ("warning", "DBpedia indisponible.")
    assert success is None


def test_success_without_data_has_an_error_message():
    message = message_for_status(
        SourceResult(source="wikidata", status="success")
    )

    assert message is not None
    assert message.level == "error"
    assert message.text == "La recherche n'a fourni aucune donnée exploitable."
