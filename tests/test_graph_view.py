from streamlit_agraph import Config, Edge, Node

from cinegraph.graph_model import GraphEdge, GraphNode, KnowledgeGraph
from cinegraph.graph_view import (
    NODE_TYPE_COLORS,
    SOURCE_BORDER_COLORS,
    build_agraph_elements,
    display_node_label,
    make_graph_config,
    prepare_node_count,
    prepare_node_details,
)
from cinegraph.models import SourcedValue


def test_builds_streamlit_agraph_objects_with_colors_labels_and_sources():
    film = GraphNode(
        id="wd:Q25188",
        label="Inception",
        type="Film",
        sources=("wikidata", "dbpedia"),
        qid="Q25188",
        dbpedia_uri="http://dbpedia.org/resource/Inception",
    )
    actor = GraphNode(
        id="wd:Q38111",
        label="Leonardo DiCaprio",
        type="Acteur",
        sources=("wikidata",),
        qid="Q38111",
    )
    edge = GraphEdge(
        source=film.id,
        target=actor.id,
        label="avec",
        sources=("wikidata",),
    )
    graph = KnowledgeGraph(
        nodes={film.id: film, actor.id: actor},
        edges={(edge.source, edge.target, edge.label): edge},
    )

    nodes, edges = build_agraph_elements(graph)

    assert len(nodes) == 2
    assert len(edges) == 1
    assert all(isinstance(node, Node) for node in nodes)
    assert isinstance(edges[0], Edge)
    nodes_by_id = {node.id: node for node in nodes}
    assert nodes_by_id[film.id].label == "Inception"
    assert nodes_by_id[film.id].color["background"] == NODE_TYPE_COLORS["Film"]
    assert (
        nodes_by_id[film.id].color["border"]
        == SOURCE_BORDER_COLORS["wikidata+dbpedia"]
    )
    assert nodes_by_id[actor.id].color["background"] == NODE_TYPE_COLORS["Acteur"]
    assert nodes_by_id[actor.id].color["border"] == SOURCE_BORDER_COLORS["wikidata"]
    assert "Sources : wikidata, dbpedia" in nodes_by_id[film.id].title
    assert "QID : Q25188" in nodes_by_id[film.id].title
    assert edges[0].label == "avec"
    assert "Sources : wikidata" in edges[0].title


def test_agraph_conversion_deduplicates_nodes_and_edges():
    node = GraphNode(
        id="wd:Q1",
        label="Film",
        type="Film",
        sources=("wikidata",),
    )
    edge = GraphEdge(
        source=node.id,
        target=node.id,
        label="genre",
        sources=("wikidata",),
    )
    graph = KnowledgeGraph(
        nodes={"first": node, "duplicate-key": node},
        edges={
            ("first", "edge"): edge,
            ("duplicate", "edge"): edge,
        },
    )

    nodes, edges = build_agraph_elements(graph)

    assert [item.id for item in nodes] == [node.id]
    assert len(edges) == 1


def test_untitled_film_uses_a_presentation_label_without_changing_node_data():
    film = GraphNode(
        id="wd:Q124758311",
        label="Q124758311",
        type="Film",
        sources=("wikidata",),
        qid="Q124758311",
    )
    graph = KnowledgeGraph(nodes={film.id: film})

    nodes, _ = build_agraph_elements(graph)
    prepared = prepare_node_details(film)

    assert display_node_label(film) == "Sans titre (Q124758311)"
    assert nodes[0].label == "Sans titre (Q124758311)"
    assert nodes[0].title.startswith("Sans titre (Q124758311)\n")
    assert prepared.label == "Sans titre (Q124758311)"
    assert film.label == "Q124758311"


def test_graph_config_uses_responsive_canvas_and_spaced_labels():
    config = make_graph_config()

    assert isinstance(config, Config)
    assert config.width == "min(100%, 800px)"
    assert config.height == "620px"
    assert config.interaction == {
        "dragNodes": True,
        "dragView": True,
        "zoomView": True,
        "hover": True,
    }
    assert config.nodes["font"]["size"] == 15
    assert config.edges["font"]["size"] == 10
    assert config.physics["enabled"] is True
    assert config.physics["stabilization"]["fit"] is True
    assert config.physics["barnesHut"] == {
        "gravitationalConstant": -8000,
        "centralGravity": 0.15,
        "springLength": 180,
        "springConstant": 0.04,
        "avoidOverlap": 0.5,
    }
    assert config.autoResize is True


def test_prepares_details_for_wikidata_only_node():
    node = GraphNode(
        id="wd:Q38111",
        label="Leonardo DiCaprio",
        type="Acteur",
        sources=("wikidata",),
        details={
            "roles": ("acteur",),
            "sourced_values": (
                SourcedValue(
                    field="description",
                    value="Acteur américain",
                    source="wikidata",
                    language="fr",
                ),
            ),
        },
        qid="Q38111",
    )

    prepared = prepare_node_details(node)

    assert prepared.label == "Leonardo DiCaprio"
    assert prepared.node_type == "Acteur"
    assert prepared.sources == ("wikidata",)
    assert prepared.identifiers == (
        ("Identifiant", "wd:Q38111"),
        ("QID", "Q38111"),
    )
    assert prepared.details[0].source == "wikidata"
    assert prepared.details[0].language == "fr"
    assert prepared.details[1].label == "Rôles"


def test_prepares_details_for_fused_node_with_unit_and_language():
    node = GraphNode(
        id="wd:Q25188",
        label="Inception",
        type="Film",
        sources=("wikidata", "dbpedia"),
        details={
            "sourced_values": (
                SourcedValue(
                    field="description",
                    value="film de Christopher Nolan",
                    source="dbpedia",
                    language="fr",
                ),
                SourcedValue(
                    field="runtime",
                    value="148",
                    source="dbpedia",
                    unit="minute",
                    value_type="number",
                    datatype="http://dbpedia.org/datatype/minute",
                ),
            )
        },
        qid="Q25188",
        dbpedia_uri="http://dbpedia.org/resource/Inception",
    )

    prepared = prepare_node_details(node)

    assert prepared.sources == ("wikidata", "dbpedia")
    assert ("QID", "Q25188") in prepared.identifiers
    assert (
        "URI DBpedia",
        "http://dbpedia.org/resource/Inception",
    ) in prepared.identifiers
    assert prepared.details[0].language == "fr"
    assert prepared.details[1].unit == "minute"
    assert prepared.details[1].value_type == "number"
    assert prepared.details[1].datatype == "http://dbpedia.org/datatype/minute"
    assert all(
        detail.source == "dbpedia"
        for detail in prepared.details
    )


def test_prepares_dbpedia_only_node_without_qid():
    node = GraphNode(
        id="db:Amélie_Poulain",
        label="Amélie Poulain",
        type="Acteur",
        sources=("dbpedia",),
        dbpedia_uri="http://dbpedia.org/resource/Am%C3%A9lie_Poulain",
    )

    prepared = prepare_node_details(node)

    assert prepared.sources == ("dbpedia",)
    assert prepared.identifiers == (
        ("Identifiant", "db:Amélie_Poulain"),
        ("URI DBpedia", "http://dbpedia.org/resource/Am%C3%A9lie_Poulain"),
    )
    assert prepared.details == ()


def test_prepares_prompt_when_no_node_is_selected():
    prepared = prepare_node_details(None)

    assert prepared.prompt == (
        "Cliquez sur un nœud du graphe pour afficher ses détails."
    )
    assert prepared.label is None
    assert prepared.details == ()


def test_prepares_exploration_notice_without_streamlit_rendering():
    node = GraphNode(
        id="wd:Q130232",
        label="Drame",
        type="Genre",
        sources=("wikidata",),
        qid="Q130232",
    )

    prepared = prepare_node_details(
        node,
        exploration_message="Ce type de nœud ne peut pas être exploré.",
    )

    assert prepared.label == "Drame"
    assert prepared.exploration_message == (
        "Ce type de nœud ne peut pas être exploré."
    )


def test_prepares_reached_node_limit_display():
    status = prepare_node_count(150)

    assert status.display == "150 / 150"
    assert status.limit_reached is True
    assert status.warning == "Plafond de nœuds atteint : 150 / 150."
