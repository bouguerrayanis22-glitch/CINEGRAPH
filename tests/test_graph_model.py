from cinegraph.dbpedia import DBpediaFilmDetails, DBpediaPerson, DBpediaPersonDetails
from cinegraph.graph_model import (
    GraphEdge,
    GraphNode,
    KnowledgeGraph,
    add_to_graph,
    build_film_graph,
    build_person_graph,
)
from cinegraph.merge import merge_film
from cinegraph.models import FilmData, Person, PersonData, SourcedValue
from cinegraph.wikidata import (
    PersonCandidate,
    PersonFilm,
    PersonFilmTotal,
    WikidataEntity,
)


def make_reference_fusion():
    wikidata_data = FilmData(
        film=WikidataEntity(qid="Q25188", label="Inception"),
        year=2010,
        directors=(Person(qid="Q25191", label="Christopher Nolan", source="wikidata"),),
        producers=(Person(qid="Q25191", label="Christopher Nolan", source="wikidata"),),
        actors=(Person(qid="Q38111", label="Leonardo DiCaprio", source="wikidata"),),
        total_actors=1,
        genres=(WikidataEntity(qid="Q130232", label="drame"),),
        countries=(WikidataEntity(qid="Q30", label="États-Unis"),),
        release_date="2010-07-08T00:00:00Z",
        dbpedia=None,
        sources=("wikidata",),
    )
    dbpedia_data = DBpediaFilmDetails(
        resource_uri="http://dbpedia.org/resource/Inception",
        description_fr=(),
        description_en=(),
        runtimes=(),
        directors=(
            DBpediaPerson(
                uri="http://dbpedia.org/resource/Christopher_Nolan",
                qid="Q25191",
            ),
        ),
        producers=(
            DBpediaPerson(
                uri="http://dbpedia.org/resource/Christopher_Nolan",
                qid="Q25191",
            ),
        ),
        actors=(),
        wikidata_qid="Q25188",
    )

    return merge_film(wikidata_data, dbpedia_data)


def test_builds_reference_inception_graph_with_exact_nodes_edges_and_sources():
    merged = make_reference_fusion()

    nodes, edges = build_film_graph(merged)
    nodes_by_id = {node.id: node for node in nodes}

    assert len(nodes) == 6
    assert len(edges) == 6
    assert {node.type for node in nodes} == {
        "Film",
        "Réalisateur",
        "Acteur",
        "Genre",
        "Pays",
        "Année de sortie",
    }
    assert {
        edge.label for edge in edges
    } == {
        "réalisé par",
        "avec",
        "produit par",
        "genre",
        "produit dans",
        "sorti en",
    }
    assert set(nodes_by_id) == {
        "wd:Q25188",
        "wd:Q25191",
        "wd:Q38111",
        "wd:Q130232",
        "wd:Q30",
        "year:2010",
    }

    person = nodes_by_id["wd:Q25191"]
    assert person.qid == "Q25191"
    assert person.dbpedia_uri == "http://dbpedia.org/resource/Christopher_Nolan"
    assert person.sources == ("wikidata", "dbpedia")
    assert person.details["roles"] == ("réalisateur", "producteur")
    assert nodes_by_id["wd:Q38111"].sources == ("wikidata",)
    assert nodes_by_id["wd:Q130232"].type == "Genre"
    assert nodes_by_id["wd:Q30"].type == "Pays"
    assert nodes_by_id["year:2010"].sources == ("wikidata",)
    assert nodes_by_id["wd:Q25188"].details_loaded is True
    assert nodes_by_id["wd:Q25188"].dbpedia_uri == (
        "http://dbpedia.org/resource/Inception"
    )

    role_edges = {
        edge.label: edge
        for edge in edges
        if edge.target == "wd:Q25191"
    }
    assert set(role_edges) == {"réalisé par", "produit par"}
    assert all(edge.sources == ("wikidata", "dbpedia") for edge in role_edges.values())
    assert all(edge.source == "wd:Q25188" for edge in edges)


def test_build_person_graph_uses_only_light_film_data_and_stable_ids():
    person = PersonCandidate(
        person=WikidataEntity(qid="Q25191", label="Christopher Nolan"),
        birth_year=1970,
        description="Réalisateur britannique.",
        description_language="fr",
        order=0,
    )
    dbpedia = DBpediaPersonDetails(
        resource_uri="http://dbpedia.org/resource/Christopher_Nolan",
        description_fr=("Réalisateur britannique.",),
        description_en=("British filmmaker.",),
    )
    person_data = PersonData(
        candidate=person,
        role="Réalisateur",
        films=(
            PersonFilm(
                film=WikidataEntity(qid="Q25188", label="Inception"),
                year=2010,
                release_date="2010-07-08T00:00:00Z",
            ),
            PersonFilm(
                film=WikidataEntity(qid="Q13417189", label="Interstellar"),
                year=None,
                release_date=None,
            ),
        ),
        total_films=PersonFilmTotal(value=2, is_lower_bound=False),
        dbpedia=dbpedia,
        sources=("wikidata", "dbpedia"),
    )

    nodes, edges = build_person_graph(person_data)
    nodes_by_id = {node.id: node for node in nodes}

    assert len(nodes) == 4
    assert len(edges) == 3
    assert set(nodes_by_id) == {
        "wd:Q25191",
        "wd:Q25188",
        "wd:Q13417189",
        "year:2010",
    }
    assert nodes_by_id["wd:Q25191"].type == "Réalisateur"
    assert nodes_by_id["wd:Q25191"].sources == ("wikidata", "dbpedia")
    assert nodes_by_id["wd:Q25191"].dbpedia_uri == dbpedia.resource_uri
    assert nodes_by_id["wd:Q25191"].details["roles"] == ("réalisateur",)
    assert nodes_by_id["wd:Q25188"].details == {"year": 2010}
    assert nodes_by_id["wd:Q25188"].details_loaded is False
    assert "year" not in nodes_by_id["wd:Q13417189"].details
    assert {edge.label for edge in edges} == {"réalisé par", "sorti en"}
    assert all(edge.source.startswith("wd:Q") for edge in edges)


def test_add_to_graph_merges_duplicates_and_is_idempotent():
    nodes, edges = build_film_graph(make_reference_fusion())
    graph = KnowledgeGraph()

    assert add_to_graph(graph, nodes, edges) is False
    assert add_to_graph(graph, nodes, edges) is False
    assert len(graph.nodes) == 6
    assert len(graph.edges) == 6
    assert graph.nodes["wd:Q25191"].details["roles"] == (
        "réalisateur",
        "producteur",
    )
    assert graph.nodes["wd:Q25191"].sources == ("wikidata", "dbpedia")


def test_add_to_graph_conserves_details_when_merging_the_same_id():
    graph = KnowledgeGraph()
    wikidata_value = SourcedValue(
        field="description",
        value="Description Wikidata",
        source="wikidata",
    )
    dbpedia_value = SourcedValue(
        field="description",
        value="Description DBpedia",
        source="dbpedia",
    )
    add_to_graph(
        graph,
        (
            GraphNode(
                id="wd:Q25191",
                label="Christopher Nolan",
                type="Réalisateur",
                sources=("wikidata",),
                details={
                    "roles": ("réalisateur",),
                    "sourced_values": (wikidata_value,),
                },
                qid="Q25191",
            ),
        ),
        (),
    )

    add_to_graph(
        graph,
        (
            GraphNode(
                id="wd:Q25191",
                label="Christopher Nolan",
                type="Réalisateur",
                sources=("dbpedia",),
                details={
                    "roles": ("producteur",),
                    "sourced_values": (dbpedia_value,),
                },
                qid="Q25191",
                dbpedia_uri="http://dbpedia.org/resource/Christopher_Nolan",
            ),
        ),
        (),
    )

    node = graph.nodes["wd:Q25191"]
    assert node.sources == ("wikidata", "dbpedia")
    assert node.details["roles"] == ("réalisateur", "producteur")
    assert node.details["sourced_values"] == (wikidata_value, dbpedia_value)
    assert node.dbpedia_uri == "http://dbpedia.org/resource/Christopher_Nolan"


def test_add_to_graph_preserves_loaded_details_when_merging_light_and_full_nodes():
    graph = KnowledgeGraph()
    light = GraphNode(
        id="wd:Q25188",
        label="Inception",
        type="Film",
        sources=("wikidata",),
        qid="Q25188",
        details_loaded=False,
    )
    full = GraphNode(
        id="wd:Q25188",
        label="Inception",
        type="Film",
        sources=("wikidata", "dbpedia"),
        qid="Q25188",
        details_loaded=True,
    )

    add_to_graph(graph, (light,), ())
    add_to_graph(graph, (full,), ())
    add_to_graph(graph, (light,), ())

    assert graph.nodes["wd:Q25188"].details_loaded is True


def test_add_to_graph_enforces_limit_and_skips_orphan_edges():
    graph = KnowledgeGraph(
        nodes={
            f"existing:{index}": GraphNode(
                id=f"existing:{index}",
                label=str(index),
                type="Film",
                sources=("wikidata",),
            )
            for index in range(149)
        }
    )
    accepted = GraphNode(
        id="wd:Q1",
        label="Nœud accepté",
        type="Acteur",
        sources=("wikidata",),
    )
    rejected = GraphNode(
        id="wd:Q2",
        label="Nœud refusé",
        type="Acteur",
        sources=("wikidata",),
    )
    edges = [
        GraphEdge("existing:0", accepted.id, "avec", ("wikidata",)),
        GraphEdge(accepted.id, rejected.id, "avec", ("wikidata",)),
    ]

    limit_reached = add_to_graph(
        graph,
        (accepted, rejected),
        edges,
        max_nodes=150,
    )

    assert limit_reached is True
    assert len(graph.nodes) == 150
    assert set(graph.edges) == {("existing:0", "wd:Q1", "avec")}
    assert all(
        edge.source in graph.nodes and edge.target in graph.nodes
        for edge in graph.edges.values()
    )


def test_build_film_graph_omits_year_when_missing():
    merged_without_year = merge_film(
        FilmData(
            film=WikidataEntity(qid="Q25188", label="Inception"),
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
        ),
        None,
    )

    nodes, edges = build_film_graph(merged_without_year)

    assert not any(node.id.startswith("year:") for node in nodes)
    assert not any(edge.label == "sorti en" for edge in edges)
