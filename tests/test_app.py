from pathlib import Path

import pytest
import requests
from streamlit.testing.v1 import AppTest

from cinegraph import fetch, graph_model, graph_view, sparql_client
from cinegraph.app_logic import (
    EXPLORED_NODE_IDS_KEY,
    MERGED_FILM_KEY,
    PENDING_EXPLORATION_NODE_KEY,
)
from cinegraph.config import EXPLORATION_NODE_LIMIT
from cinegraph.dbpedia import (
    DBpediaDuration,
    DBpediaFilmDetails,
    DBpediaPerson,
    DBpediaPersonDetails,
)
from cinegraph.fetch import ExplorationFetchData, ExplorationFetchResult
from cinegraph.graph_model import GraphEdge, GraphNode, KnowledgeGraph
from cinegraph.models import (
    FilmData,
    Person,
    PersonData,
    PersonSearchResult,
    SourceResult,
)
from cinegraph.wikidata import (
    FilmDetails,
    FilmSearchResult,
    PersonCandidate,
    PersonFilm,
    PersonFilmTotal,
    WikidataEntity,
)

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"
GRAPH_KEY = "cinegraph_graph"
SELECTED_NODE_KEY = "cinegraph_selected_node_id"
CANDIDATES_KEY = "cinegraph_candidates"
PENDING_TITLE_KEY = "cinegraph_pending_title"


def make_candidate(
    qid: str,
    label: str,
    director: str,
    year: int | None = 2010,
) -> FilmSearchResult:
    return FilmSearchResult(
        film=WikidataEntity(qid=qid, label=label),
        year=year,
        directors=(WikidataEntity(qid="Q25191", label=director),),
        search_label=label,
        exact_title=False,
    )


def make_film_data(
    dbpedia: DBpediaFilmDetails | None = None,
) -> FilmData:
    actors = tuple(
        Person(
            qid=f"Q{900000 + index}",
            label=f"Acteur {index + 1}",
            source="wikidata",
        )
        for index in range(20)
    )
    return FilmData(
        film=WikidataEntity(qid="Q25188", label="Inception"),
        year=2010,
        directors=(
            Person(
                qid="Q25191",
                label="Christopher Nolan",
                source="wikidata",
            ),
        ),
        producers=(),
        actors=actors,
        total_actors=21,
        genres=(WikidataEntity(qid="Q130232", label="drame"),),
        countries=(WikidataEntity(qid="Q30", label="États-Unis"),),
        release_date="2010-07-08T00:00:00Z",
        dbpedia=dbpedia,
        sources=("wikidata", "dbpedia") if dbpedia is not None else ("wikidata",),
    )


def make_dbpedia_data() -> DBpediaFilmDetails:
    return DBpediaFilmDetails(
        resource_uri="http://dbpedia.org/resource/Inception",
        description_fr=("film de Christopher Nolan, sorti en 2010",),
        description_en=("2010 film directed by Christopher Nolan",),
        runtimes=(DBpediaDuration(value="148", unit="minute"),),
        directors=(
            DBpediaPerson(
                uri="http://dbpedia.org/resource/Christopher_Nolan",
                qid="Q25191",
            ),
        ),
        producers=(),
        actors=(),
        wikidata_qid="Q25188",
    )


def make_success_result(
    dbpedia: DBpediaFilmDetails | None = None,
) -> SourceResult:
    return SourceResult(
        source="wikidata",
        status="success" if dbpedia is not None else "partial",
        data=make_film_data(dbpedia),
        warning=None if dbpedia is not None else "DBpedia indisponible (timeout).",
        family=None if dbpedia is not None else "connection",
        issue_source=None if dbpedia is not None else "dbpedia",
    )


def make_sparse_result(title: str, qid: str) -> SourceResult:
    data = FilmData(
        film=WikidataEntity(qid=qid, label=title),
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
    return SourceResult(
        source="wikidata",
        status="partial",
        data=data,
        warning="Aucune ressource DBpedia liée par `owl:sameAs` n'a été trouvée.",
        family="empty",
        issue_source="dbpedia",
    )


def make_person_candidate(
    qid: str = "Q25191",
    label: str = "Christopher Nolan",
) -> PersonCandidate:
    return PersonCandidate(
        person=WikidataEntity(qid=qid, label=label),
        birth_year=1970,
        description="Réalisateur britannique.",
        description_language="fr",
        order=0,
    )


def make_person_result(
    candidate: PersonCandidate | None = None,
) -> PersonSearchResult:
    candidate = candidate or make_person_candidate()
    data = PersonData(
        candidate=candidate,
        role="Réalisateur",
        films=(
            PersonFilm(
                film=WikidataEntity(qid="Q25188", label="Inception"),
                year=2010,
                release_date="2010-07-08T00:00:00Z",
            ),
        ),
        total_films=PersonFilmTotal(value=17, is_lower_bound=False),
        dbpedia=DBpediaPersonDetails(
            resource_uri="http://dbpedia.org/resource/Christopher_Nolan",
            description_fr=("Réalisateur britannique.",),
            description_en=("British filmmaker.",),
        ),
        sources=("wikidata", "dbpedia"),
    )
    return PersonSearchResult(
        source="wikidata",
        status="success",
        data=data,
    )


def click_button(at: AppTest, label: str) -> None:
    next(button for button in at.button if button.label == label).click().run()


def exploration_button(at: AppTest):
    return next(button for button in at.button if button.label == "Explorer ce nœud")


def run_search(at: AppTest, title: str = "Inception") -> AppTest:
    at.text_input[0].set_value(title)
    click_button(at, "Rechercher")
    return at


def test_empty_search_warns_without_fetching(monkeypatch):
    monkeypatch.setattr(
        fetch,
        "fetch_film_cached",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("Une recherche vide ne doit pas appeler fetch.")
        ),
    )
    at = AppTest.from_file(str(APP_FILE)).run()

    at.text_input[0].set_value("   ")
    click_button(at, "Rechercher")

    assert any("Saisissez un titre" in warning.value for warning in at.warning)
    assert not at.exception


def test_live_status_counts_real_calls_and_cached_search_has_no_calls_or_sleep(
    monkeypatch,
):
    calls = []
    sleeps = []

    def fake_get(url, *, params, headers, timeout):
        calls.append(params["step"])
        response = requests.Response()
        response.status_code = 200
        response.url = url
        response._content = b'{"ok": true}'
        return response

    def fake_search(_title):
        for step in (1, 2):
            sparql_client.request_json(
                "https://example.test/search",
                method="GET",
                headers={},
                params={"step": step},
            )
        return []

    monkeypatch.setattr(sparql_client.requests, "get", fake_get)
    monkeypatch.setattr(sparql_client, "sleep", sleeps.append)
    monkeypatch.setattr(fetch.wikidata, "search_films", fake_search)
    at = AppTest.from_file(str(APP_FILE)).run()

    run_search(at)

    assert at.status[0].label == "Chargement terminé : 2 appels effectués"
    assert calls == [1, 2]
    assert not sleeps

    click_button(at, "Rechercher")

    assert at.status[0].label == "Chargement terminé : 0 appels effectués"
    assert calls == [1, 2]
    assert not sleeps
    assert not at.exception


def test_no_results_shows_informational_message(monkeypatch):
    monkeypatch.setattr(
        fetch,
        "fetch_film_cached",
        lambda _title, **_kwargs: SourceResult(
            source="wikidata",
            status="empty",
            warning="Aucun film correspondant n'a été trouvé sur Wikidata.",
        ),
    )
    at = AppTest.from_file(str(APP_FILE)).run()

    run_search(at)

    assert any("Aucun film correspondant" in item.value for item in at.info)
    assert not at.exception


def test_french_title_is_rendered_from_mocked_result(monkeypatch):
    title = "Le Fabuleux Destin d'Amélie Poulain"
    monkeypatch.setattr(
        fetch,
        "fetch_film_cached",
        lambda _search_term, **_kwargs: make_sparse_result(
            title,
            "Q484048",
        ),
    )
    at = AppTest.from_file(str(APP_FILE)).run()

    run_search(at, title)

    assert at.session_state[GRAPH_KEY].nodes["wd:Q484048"].label == title
    assert any(f"Film chargé : {title}" in item.value for item in at.success)
    assert not at.exception


def test_sparse_film_builds_a_reduced_graph_without_invented_year(monkeypatch):
    monkeypatch.setattr(
        fetch,
        "fetch_film_cached",
        lambda _title, **_kwargs: make_sparse_result(
            "Film peu documenté",
            "Q123456",
        ),
    )
    at = AppTest.from_file(str(APP_FILE)).run()

    run_search(at, "Film peu documenté")

    graph = at.session_state[GRAPH_KEY]
    assert list(graph.nodes) == ["wd:Q123456"]
    assert graph.nodes["wd:Q123456"].label == "Film peu documenté"
    assert graph.edges == {}
    assert not any(node_id.startswith("year:") for node_id in graph.nodes)
    assert any("Aucune ressource DBpedia liée" in item.value for item in at.warning)
    assert not at.exception


def test_homonyms_are_displayed_and_selected_qid_is_loaded(monkeypatch):
    candidates = (
        make_candidate("Q123001", "Film homonyme", "Réalisateur A", None),
        make_candidate("Q123002", "Film homonyme", "Réalisateur B", 2020),
    )
    calls = []

    def fake_fetch(title, selected_qid=None):
        calls.append((title, selected_qid))
        if selected_qid is None:
            return SourceResult(
                source="wikidata",
                status="selection_required",
                warning="Plusieurs films correspondent ; choisissez-en un.",
                candidates=candidates,
            )
        return make_success_result(make_dbpedia_data())

    monkeypatch.setattr(fetch, "fetch_film_cached", fake_fetch)
    at = AppTest.from_file(str(APP_FILE)).run()

    run_search(at, "Film homonyme")

    assert any("Plusieurs films correspondent" in item.value for item in at.info)
    candidate_options = list(at.selectbox[1].options)
    assert "Film homonyme" in candidate_options[0]
    assert "année inconnue" in candidate_options[0]
    assert "Réalisateur A" in candidate_options[0]
    assert "Film homonyme" in candidate_options[1]
    assert "2020" in candidate_options[1]
    assert "Réalisateur B" in candidate_options[1]
    at.selectbox[1].select(candidate_options[1])
    at.run()

    assert calls == [
        ("Film homonyme", None),
        ("Film homonyme", "Q123002"),
    ]
    assert at.session_state[GRAPH_KEY].nodes
    assert not at.exception


def test_success_merges_data_and_shows_actor_limit_and_sources(monkeypatch):
    monkeypatch.setattr(
        fetch,
        "fetch_film_cached",
        lambda _title, **_kwargs: make_success_result(
            make_dbpedia_data()
        ),
    )
    at = AppTest.from_file(str(APP_FILE)).run()

    run_search(at)

    graph = at.session_state[GRAPH_KEY]
    assert len(graph.nodes) == 25
    assert at.session_state[MERGED_FILM_KEY] is not None
    assert graph.nodes["wd:Q25188"].sources == ("wikidata", "dbpedia")
    assert any("Film chargé : Inception" in item.value for item in at.success)
    assert any("20 acteurs affichés sur 21" in item.value for item in at.warning)
    assert any(
        "Sources du graphe : Wikidata et DBpedia" in item.value
        for item in at.caption
    )
    assert not at.exception


def test_dbpedia_degraded_mode_warns_but_keeps_wikidata_graph(monkeypatch):
    monkeypatch.setattr(
        fetch,
        "fetch_film_cached",
        lambda _title, **_kwargs: make_success_result(),
    )
    at = AppTest.from_file(str(APP_FILE)).run()

    run_search(at)

    graph = at.session_state[GRAPH_KEY]
    assert graph.nodes
    assert graph.nodes["wd:Q25188"].sources == ("wikidata",)
    assert any("Connexion impossible à DBpedia" in item.value for item in at.warning)
    assert any("Sources du graphe : Wikidata" in item.value for item in at.caption)
    assert not at.exception


def test_malformed_dbpedia_details_show_discreet_warning_and_keep_source(monkeypatch):
    details = make_dbpedia_data()
    details = DBpediaFilmDetails(
        resource_uri=details.resource_uri,
        description_fr=details.description_fr,
        description_en=details.description_en,
        runtimes=details.runtimes,
        directors=details.directors,
        producers=details.producers,
        actors=details.actors,
        wikidata_qid=details.wikidata_qid,
        warnings=("http://dbpedia.org/ontology/director",),
    )
    warning = "Certaines informations DBpedia n'ont pas pu être lues"
    monkeypatch.setattr(
        fetch,
        "fetch_film_cached",
        lambda _title, **_kwargs: SourceResult(
            source="wikidata",
            status="partial",
            data=make_film_data(details),
            warning=warning,
        ),
    )
    at = AppTest.from_file(str(APP_FILE)).run()

    run_search(at)

    assert at.session_state[GRAPH_KEY].nodes["wd:Q25188"].sources == (
        "wikidata",
        "dbpedia",
    )
    assert any(warning in item.value for item in at.warning)
    assert not at.exception


def test_wikidata_error_is_shown_without_creating_a_graph(monkeypatch):
    monkeypatch.setattr(
        fetch,
        "fetch_film_cached",
        lambda _title, **_kwargs: SourceResult(
            source="wikidata",
            status="error",
            error="Impossible de récupérer les détails depuis Wikidata : timeout.",
            family="read_timeout",
            issue_source="wikidata",
        ),
    )
    at = AppTest.from_file(str(APP_FILE)).run()

    run_search(at)

    assert any(
        "Wikidata" in item.value and "délai de lecture" in item.value
        for item in at.error
    )
    assert not at.session_state[GRAPH_KEY].nodes
    assert not at.exception


def test_wikidata_http_error_shows_status_and_advice(monkeypatch):
    monkeypatch.setattr(
        fetch,
        "fetch_film_cached",
        lambda _title, **_kwargs: SourceResult(
            source="wikidata",
            status="error",
            error="Erreur HTTP 429.",
            family="http",
            issue_source="wikidata",
            http_status_code=429,
        ),
    )
    at = AppTest.from_file(str(APP_FILE)).run()

    run_search(at)

    assert any(
        "HTTP 429" in item.value
        and "Attendez une minute" in item.value
        for item in at.error
    )
    assert not at.session_state[GRAPH_KEY].nodes
    assert not at.exception


def test_real_502_error_fixture_shows_wikidata_service_message(monkeypatch):
    error_body = (
        Path(__file__).parent
        / "fixtures"
        / "reelle_wikidata_erreur_502.html"
    ).read_bytes()

    class FixtureResponse:
        status_code = 502

        def raise_for_status(self):
            raise sparql_client.requests.exceptions.HTTPError("502 Bad Gateway")

    response = FixtureResponse()
    monkeypatch.setattr(
        sparql_client.requests,
        "post",
        lambda *_args, **_kwargs: response,
    )
    monkeypatch.setattr(
        fetch.wikidata,
        "search_films",
        lambda _title: sparql_client.request_json(
            "https://query.wikidata.org/sparql",
            method="POST",
            headers={},
            data={"query": "SELECT * WHERE {} LIMIT 1"},
        ),
    )
    monkeypatch.setattr(
        fetch,
        "fetch_film_cached",
        lambda title, selected_qid=None: fetch.fetch_film(title, selected_qid),
    )
    response.content = error_body

    at = AppTest.from_file(str(APP_FILE)).run()
    run_search(at)

    assert b"502 Bad Gateway" in response.content
    assert any(
        "Service Wikidata indisponible (HTTP 502)" in item.value
        and "Réessayez plus tard" in item.value
        for item in at.error
    )
    assert not at.session_state[GRAPH_KEY].nodes
    assert not at.exception


def test_clicked_node_is_stored_and_shown_in_details(monkeypatch):
    fetch_calls = []
    graph_build_calls = []
    clicked_node_id = {"value": "wd:Q900000"}

    def fake_fetch(title, **kwargs):
        fetch_calls.append((title, kwargs))
        return make_success_result(make_dbpedia_data())

    original_build_graph = graph_model.build_film_graph

    def count_graph_builds(merged_film):
        graph_build_calls.append(merged_film.id)
        return original_build_graph(merged_film)

    monkeypatch.setattr(
        fetch,
        "fetch_film_cached",
        fake_fetch,
    )
    monkeypatch.setattr(
        graph_model,
        "build_film_graph",
        count_graph_builds,
    )
    monkeypatch.setattr(
        graph_view,
        "agraph",
        lambda _nodes, _edges, _config: clicked_node_id["value"],
    )
    at = AppTest.from_file(str(APP_FILE)).run()

    run_search(at)
    assert at.session_state[SELECTED_NODE_KEY] == "wd:Q900000"

    clicked_node_id["value"] = "wd:Q900001"
    at.run()
    assert at.session_state[SELECTED_NODE_KEY] == "wd:Q900001"
    at.run()

    assert fetch_calls == [("Inception", {"selected_qid": None})]
    assert len(graph_build_calls) == 1
    assert any(item.value == "Acteur 2" for item in at.markdown)
    assert any("QID : Q900001" in item.value for item in at.markdown)
    assert any("Sources : wikidata" in item.value for item in at.markdown)
    assert not at.exception


def test_explore_person_appends_and_selection_or_refresh_never_fetch(monkeypatch):
    clicked_node_id = {"value": None}
    exploration_calls = []
    graph_render_calls = []
    added_film = PersonFilm(
        film=WikidataEntity(qid="Q990001", label="Film ajouté"),
        year=2009,
        release_date="2009-01-02T00:00:00Z",
    )

    def fake_explore(node, on_progress=None):
        exploration_calls.append(node.id)
        if on_progress is not None:
            on_progress(1)
        return ExplorationFetchResult(
            data=ExplorationFetchData(person_films=(added_film,)),
            error=None,
            error_type=None,
            family=None,
            http_status_code=None,
            http_retry_after_seconds=None,
            attempts_made=1,
        )

    monkeypatch.setattr(
        fetch,
        "fetch_person_cached",
        lambda _name, _role: make_person_result(),
    )
    monkeypatch.setattr(fetch, "fetch_exploration", fake_explore)

    def fake_graph_render(_nodes, _edges, _config):
        graph_render_calls.append(True)
        return clicked_node_id["value"]

    monkeypatch.setattr(
        graph_view,
        "agraph",
        fake_graph_render,
    )
    at = AppTest.from_file(str(APP_FILE)).run()

    at.selectbox[0].select("Réalisateur")
    at.run()
    at.text_input[0].set_value("Christopher Nolan")
    click_button(at, "Rechercher")

    assert exploration_calls == []
    assert not exploration_button(at).disabled
    clicked_node_id["value"] = "wd:Q25188"
    at.run()
    at.run()
    clicked_node_id["value"] = "wd:Q25191"
    at.run()
    assert exploration_calls == []
    renders_before_exploration = len(graph_render_calls)

    click_button(at, "Explorer ce nœud")

    graph = at.session_state[GRAPH_KEY]
    assert exploration_calls == ["wd:Q25191"]
    assert len(graph_render_calls) == renders_before_exploration + 1
    assert "wd:Q990001" in graph.nodes
    assert graph.nodes["wd:Q990001"].details == {"year": 2009}
    assert graph.nodes["wd:Q990001"].details_loaded is False
    assert graph.edges[("wd:Q990001", "wd:Q25191", "réalisé par")]
    assert at.session_state[EXPLORED_NODE_IDS_KEY] == {"wd:Q25191"}
    assert exploration_button(at).disabled
    assert any("1 nœud ajouté" in item.value for item in at.success)
    assert not at.exception

    at.run()
    assert exploration_calls == ["wd:Q25191"]


def test_failed_exploration_keeps_graph_intact_and_does_not_mark_node(monkeypatch):
    clicked_node_id = {"value": "wd:Q25191"}
    exploration_calls = []

    def fake_explore(node, _on_progress=None):
        exploration_calls.append(node.id)
        return ExplorationFetchResult(
            data=None,
            error="Impossible de terminer l'exploration depuis Wikidata : timeout.",
            error_type="remote",
            family="read_timeout",
            http_status_code=None,
            http_retry_after_seconds=None,
            attempts_made=1,
        )

    monkeypatch.setattr(
        fetch,
        "fetch_person_cached",
        lambda _name, _role: make_person_result(),
    )
    monkeypatch.setattr(fetch, "fetch_exploration", fake_explore)
    monkeypatch.setattr(
        graph_view,
        "agraph",
        lambda _nodes, _edges, _config: clicked_node_id["value"],
    )
    at = AppTest.from_file(str(APP_FILE)).run()
    at.selectbox[0].select("Réalisateur")
    at.run()
    at.text_input[0].set_value("Christopher Nolan")
    click_button(at, "Rechercher")
    original_graph = at.session_state[GRAPH_KEY]
    original_nodes = dict(original_graph.nodes)
    original_edges = dict(original_graph.edges)

    click_button(at, "Explorer ce nœud")

    assert exploration_calls == ["wd:Q25191"]
    assert at.session_state[GRAPH_KEY].nodes == original_nodes
    assert at.session_state[GRAPH_KEY].edges == original_edges
    assert at.session_state[EXPLORED_NODE_IDS_KEY] == set()
    assert any("timeout" in item.value for item in at.error)
    assert not at.exception

    at.run()
    assert exploration_calls == ["wd:Q25191"]
    assert at.session_state[GRAPH_KEY].nodes == original_nodes


def test_full_search_film_has_disabled_explorer_button(monkeypatch):
    monkeypatch.setattr(
        fetch,
        "fetch_film_cached",
        lambda _title, **_kwargs: make_success_result(),
    )
    monkeypatch.setattr(
        fetch,
        "fetch_exploration",
        lambda *_args, **_kwargs: pytest.fail(
            "Les détails complets d'un film ne sont pas rechargés."
        ),
    )
    monkeypatch.setattr(
        graph_view,
        "agraph",
        lambda _nodes, _edges, _config: "wd:Q25188",
    )
    at = AppTest.from_file(str(APP_FILE)).run()

    run_search(at)

    assert exploration_button(at).disabled
    assert any("Détails déjà chargés." in item.value for item in at.info)
    assert at.session_state[GRAPH_KEY].nodes["wd:Q25188"].details_loaded is True
    assert not at.exception


def test_light_film_becomes_disabled_after_successful_exploration(monkeypatch):
    clicked_node_id = {"value": "wd:Q25188"}
    exploration_calls = []
    details = FilmDetails(
        film=WikidataEntity(qid="Q25188", label="Inception"),
        directors=(),
        producers=(),
        actors=(),
        total_actors=0,
        genres=(),
        countries=(),
        release_date=None,
    )
    monkeypatch.setattr(
        fetch,
        "fetch_person_cached",
        lambda _name, _role: make_person_result(),
    )

    def fake_explore(node, _on_progress=None):
        exploration_calls.append(node.id)
        return ExplorationFetchResult(
            data=ExplorationFetchData(film_details=details),
            error=None,
            error_type=None,
            family=None,
            http_status_code=None,
            http_retry_after_seconds=None,
            attempts_made=5,
        )

    monkeypatch.setattr(fetch, "fetch_exploration", fake_explore)
    monkeypatch.setattr(
        graph_view,
        "agraph",
        lambda _nodes, _edges, _config: clicked_node_id["value"],
    )
    at = AppTest.from_file(str(APP_FILE)).run()
    at.selectbox[0].select("Réalisateur")
    at.run()
    at.text_input[0].set_value("Christopher Nolan")
    click_button(at, "Rechercher")

    assert not exploration_button(at).disabled
    click_button(at, "Explorer ce nœud")

    film_node = at.session_state[GRAPH_KEY].nodes["wd:Q25188"]
    assert exploration_calls == ["wd:Q25188"]
    assert film_node.details_loaded is True
    assert at.session_state[EXPLORED_NODE_IDS_KEY] == {"wd:Q25188"}
    assert exploration_button(at).disabled
    assert any("Déjà exploré." in item.value for item in at.info)
    at.run()
    assert exploration_calls == ["wd:Q25188"]
    assert not at.exception


@pytest.mark.parametrize(
    ("node_id", "label", "node_type"),
    (
        ("wd:Q130232", "Drame", "Genre"),
        ("wd:Q30", "États-Unis", "Pays"),
        ("year:2010", "2010", "Année de sortie"),
    ),
)
def test_non_explorable_types_show_details_notice_without_button(
    monkeypatch, node_id, label, node_type
):
    node = GraphNode(
        id=node_id,
        label=label,
        type=node_type,
        sources=("wikidata",),
        qid="Q130232" if node_type == "Genre" else "Q30"
        if node_type == "Pays"
        else None,
    )
    monkeypatch.setattr(
        graph_view,
        "agraph",
        lambda _nodes, _edges, _config: node_id,
    )
    at = AppTest.from_file(str(APP_FILE)).run()
    at.session_state[GRAPH_KEY] = KnowledgeGraph(nodes={node_id: node})
    at.session_state[SELECTED_NODE_KEY] = node_id

    at.run()

    assert not any(button.label == "Explorer ce nœud" for button in at.button)
    assert any(
        "Ce type de nœud ne peut pas être exploré." in item.value
        for item in at.info
    )
    assert not at.exception


def test_film_exploration_shows_exact_20_node_limit_message(monkeypatch):
    # Données synthétiques uniquement : ce cas exerce le message du plafond UI.
    clicked_node_id = "wd:Q25188"
    root = GraphNode(
        id=clicked_node_id,
        label="Inception",
        type="Film",
        sources=("wikidata",),
        qid="Q25188",
        details={"year": 2010},
        details_loaded=False,
    )
    director = GraphNode(
        id="wd:Q25191",
        label="Christopher Nolan",
        type="Réalisateur",
        sources=("wikidata",),
        qid="Q25191",
        details={"roles": ("réalisateur", "producteur")},
    )
    year = GraphNode(
        id="year:2010",
        label="2010",
        type="Année de sortie",
        sources=("wikidata",),
    )
    existing_graph = KnowledgeGraph(
        nodes={
            root.id: root,
            director.id: director,
            year.id: year,
        },
        edges={
            (root.id, director.id, "réalisé par"): GraphEdge(
                root.id,
                director.id,
                "réalisé par",
                ("wikidata",),
            ),
            (root.id, year.id, "sorti en"): GraphEdge(
                root.id,
                year.id,
                "sorti en",
                ("wikidata",),
            ),
        },
    )
    details = FilmDetails(
        film=WikidataEntity(qid="Q25188", label="Inception"),
        directors=(WikidataEntity(qid="Q25191", label="Christopher Nolan"),),
        producers=(WikidataEntity(qid="Q800001", label="Producteur"),),
        actors=tuple(
            WikidataEntity(qid=f"Q{810000 + index}", label=f"Acteur {index}")
            for index in range(25)
        ),
        total_actors=25,
        genres=(WikidataEntity(qid="Q130232", label="Drame"),),
        countries=(WikidataEntity(qid="Q30", label="États-Unis"),),
        release_date="2010-07-08T00:00:00Z",
    )
    monkeypatch.setattr(
        fetch,
        "fetch_exploration",
        lambda *_args, **_kwargs: ExplorationFetchResult(
            data=ExplorationFetchData(film_details=details),
            error=None,
            error_type=None,
            family=None,
            http_status_code=None,
            http_retry_after_seconds=None,
            attempts_made=5,
        ),
    )
    monkeypatch.setattr(
        graph_view,
        "agraph",
        lambda _nodes, _edges, _config: clicked_node_id,
    )
    at = AppTest.from_file(str(APP_FILE)).run()
    at.session_state[GRAPH_KEY] = existing_graph
    at.session_state[SELECTED_NODE_KEY] = clicked_node_id
    at.run()

    click_button(at, "Explorer ce nœud")

    graph = at.session_state[GRAPH_KEY]
    assert len(set(graph.nodes) - set(existing_graph.nodes)) == EXPLORATION_NODE_LIMIT
    assert any(
        "20 nœuds ajoutés, 8 non ajoutés "
        "(plafond de 20 par exploration)" == item.value
        for item in at.success
    )
    assert all(
        edge.source in graph.nodes and edge.target in graph.nodes
        for edge in graph.edges.values()
    )
    assert not at.exception


def test_reset_clears_graph_selection_and_candidates(monkeypatch):
    monkeypatch.setattr(
        fetch,
        "fetch_film_cached",
        lambda _title, **_kwargs: make_success_result(
            make_dbpedia_data()
        ),
    )
    monkeypatch.setattr(
        graph_view,
        "agraph",
        lambda _nodes, _edges, _config: "wd:Q900000",
    )
    at = AppTest.from_file(str(APP_FILE)).run()
    run_search(at)

    assert at.session_state[GRAPH_KEY].nodes
    at.session_state[CANDIDATES_KEY] = (
        make_candidate("Q60834962", "Dune", "Denis Villeneuve"),
    )
    at.session_state[PENDING_TITLE_KEY] = "Dune"
    at.session_state[EXPLORED_NODE_IDS_KEY] = {"wd:Q900000"}
    at.session_state[PENDING_EXPLORATION_NODE_KEY] = "wd:Q900000"
    click_button(at, "Réinitialiser le graphe")

    assert not at.session_state[GRAPH_KEY].nodes
    assert at.session_state[MERGED_FILM_KEY] is None
    assert at.session_state[SELECTED_NODE_KEY] is None
    assert at.session_state[CANDIDATES_KEY] == ()
    assert at.session_state[PENDING_TITLE_KEY] == ""
    assert at.session_state[EXPLORED_NODE_IDS_KEY] == set()
    assert at.session_state[PENDING_EXPLORATION_NODE_KEY] is None
    assert not at.exception


def test_person_search_builds_light_graph_with_role_sources_and_total(monkeypatch):
    candidate = make_person_candidate()
    monkeypatch.setattr(
        fetch,
        "fetch_person_cached",
        lambda name, role: make_person_result(candidate),
    )
    at = AppTest.from_file(str(APP_FILE)).run()

    at.selectbox[0].select("Réalisateur")
    at.run()
    at.text_input[0].set_value("Christopher Nolan")
    click_button(at, "Rechercher")

    graph = at.session_state[GRAPH_KEY]
    assert set(graph.nodes) == {"wd:Q25191", "wd:Q25188", "year:2010"}
    assert graph.nodes["wd:Q25191"].type == "Réalisateur"
    assert graph.nodes["wd:Q25191"].sources == ("wikidata", "dbpedia")
    assert graph.nodes["wd:Q25188"].details == {"year": 2010}
    assert graph.edges[("wd:Q25188", "wd:Q25191", "réalisé par")]
    assert graph.edges[("wd:Q25188", "year:2010", "sorti en")]
    assert at.session_state[SELECTED_NODE_KEY] == "wd:Q25191"
    assert any("Personne chargée : Christopher Nolan" in item.value for item in at.success)
    assert any("1 film affiché sur 17" in item.value for item in at.warning)
    assert not at.exception


def test_person_search_with_no_match_shows_person_message_without_graph(monkeypatch):
    monkeypatch.setattr(
        fetch,
        "fetch_person_cached",
        lambda _name, _role: PersonSearchResult(
            source="wikidata",
            status="empty",
            family="empty",
            issue_source="wikidata",
        ),
    )
    at = AppTest.from_file(str(APP_FILE)).run()

    at.selectbox[0].select("Acteur")
    at.run()
    at.text_input[0].set_value("zzzxqqq")
    click_button(at, "Rechercher")

    assert any("Aucune personne" in item.value for item in at.info)
    assert not any("Aucun film" in item.value for item in at.info)
    assert not at.session_state[GRAPH_KEY].nodes
    assert not at.exception


def test_person_homonym_selection_does_not_repeat_candidate_search(monkeypatch):
    candidates = (
        make_person_candidate("Q25191", "Christopher Nolan"),
        make_person_candidate("Q141597709", "Christopher Nolan (homonyme)"),
    )
    search_calls = []
    selected_calls = []
    monkeypatch.setattr(
        fetch,
        "fetch_person_cached",
        lambda name, role: (
            search_calls.append((name, role))
            or PersonSearchResult(
                source="wikidata",
                status="selection_required",
                candidates=candidates,
                warning="Choisissez la personne.",
            )
        ),
    )
    monkeypatch.setattr(
        fetch,
        "fetch_person_candidate",
        lambda candidate, role: (
            selected_calls.append((candidate.person.qid, role))
            or make_person_result(candidate)
        ),
    )
    at = AppTest.from_file(str(APP_FILE)).run()

    at.selectbox[0].select("Réalisateur")
    at.run()
    at.text_input[0].set_value("Christopher Nolan")
    click_button(at, "Rechercher")

    options = list(at.selectbox[1].options)
    assert "Christopher Nolan" in options[0]
    assert "QID Q25191" in options[0]
    assert "QID Q141597709" in options[1]
    at.selectbox[1].select(options[1])
    at.run()

    assert search_calls == [("Christopher Nolan", "Réalisateur")]
    assert selected_calls == [("Q141597709", "Réalisateur")]
    assert at.session_state[GRAPH_KEY].nodes["wd:Q141597709"].label == (
        "Christopher Nolan (homonyme)"
    )
    assert not at.exception
