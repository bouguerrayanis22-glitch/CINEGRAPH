import pytest

from cinegraph.exploration_logic import (
    exploration_availability,
    limit_exploration_batch,
)
from cinegraph.graph_model import (
    GraphEdge,
    GraphNode,
    KnowledgeGraph,
    build_person_exploration_graph,
)
from cinegraph.wikidata import PersonFilm, WikidataEntity


@pytest.mark.parametrize(
    ("node_type", "visible", "disabled", "message"),
    (
        ("Film", True, False, None),
        ("Acteur", True, False, None),
        ("Réalisateur", True, False, None),
        ("Producteur", True, False, None),
        ("Genre", False, True, "Ce type de nœud ne peut pas être exploré."),
        ("Pays", False, True, "Ce type de nœud ne peut pas être exploré."),
        (
            "Année de sortie",
            False,
            True,
            "Ce type de nœud ne peut pas être exploré.",
        ),
    ),
)
def test_exploration_availability_for_all_seven_node_types(
    node_type, visible, disabled, message
):
    node = GraphNode(
        id="wd:Q1",
        label="Nœud de test",
        type=node_type,
        sources=("wikidata",),
    )

    availability = exploration_availability(node, set())

    assert availability.button_visible is visible
    assert availability.button_disabled is disabled
    assert availability.message == message


def test_fully_loaded_search_film_is_not_explorable():
    node = GraphNode(
        id="wd:Q1",
        label="Film complet",
        type="Film",
        sources=("wikidata",),
        qid="Q1",
        details_loaded=True,
    )

    availability = exploration_availability(node, set())

    assert availability.button_visible is True
    assert availability.button_disabled is True
    assert availability.message == "Détails déjà chargés."


def test_light_film_becomes_non_explorable_after_successful_exploration():
    node = GraphNode(
        id="wd:Q1",
        label="Film léger",
        type="Film",
        sources=("wikidata",),
        qid="Q1",
        details_loaded=False,
    )

    available = exploration_availability(node, set())
    explored = exploration_availability(node, {node.id})

    assert available.button_disabled is False
    assert explored.button_disabled is True
    assert explored.message == "Déjà exploré."


def test_person_without_qid_is_disabled_without_network_exploration():
    node = GraphNode(
        id="db:Christopher_Nolan",
        label="Christopher Nolan",
        type="Réalisateur",
        sources=("dbpedia",),
        dbpedia_uri="http://dbpedia.org/resource/Christopher_Nolan",
    )

    availability = exploration_availability(node, set())

    assert availability.button_visible is True
    assert availability.button_disabled is True
    assert availability.message == (
        "Un identifiant Wikidata est requis pour explorer ce nœud."
    )


@pytest.mark.parametrize(
    ("role", "node_type", "relation"),
    (
        ("Acteur", "Acteur", "avec"),
        ("Réalisateur", "Réalisateur", "réalisé par"),
        ("Producteur", "Producteur", "produit par"),
    ),
)
def test_builds_light_person_neighbor_films_for_the_selected_role(
    role, node_type, relation
):
    person = GraphNode(
        id="wd:Q10",
        label="Personne",
        type=node_type,
        sources=("wikidata",),
        qid="Q10",
        details={"roles": ("acteur", "réalisateur", "producteur")},
    )
    film = PersonFilm(
        film=WikidataEntity(qid="Q20", label="Film léger"),
        year=2010,
        release_date="2010-01-02T00:00:00Z",
    )

    nodes, edges = build_person_exploration_graph(person, role, (film,))

    assert len(nodes) == 1
    assert nodes[0].id == "wd:Q20"
    assert nodes[0].details == {"year": 2010}
    assert nodes[0].details_loaded is False
    assert edges == [
        GraphEdge("wd:Q20", "wd:Q10", relation, ("wikidata",))
    ]


def test_person_exploration_rejects_a_role_not_matching_the_selected_node():
    person = GraphNode(
        id="wd:Q10",
        label="Personne",
        type="Réalisateur",
        sources=("wikidata",),
        qid="Q10",
    )

    with pytest.raises(ValueError, match="ne correspond pas au type"):
        build_person_exploration_graph(person, "Acteur", ())


@pytest.fixture
def synthetique_film_over_20_neighbors():
    # Fixture synthétique (aucune réponse Wikidata réelle) pour éprouver l'ordre
    # de priorité et la limite de 20 nouveaux nœuds par exploration.
    root = GraphNode(
        id="wd:Q1",
        label="Film",
        type="Film",
        sources=("wikidata",),
        qid="Q1",
        details_loaded=False,
    )
    ordered_types = (
        ("Acteur", 25),
        ("Genre", 4),
        ("Pays", 3),
        ("Année de sortie", 1),
        ("Producteur", 1),
        ("Réalisateur", 2),
    )
    nodes = []
    edges = []
    serial = 2
    for node_type, count in ordered_types:
        for _ in range(count):
            node_id = f"wd:Q{serial}"
            node = GraphNode(
                id=node_id,
                label=f"{node_type} {serial}",
                type=node_type,
                sources=("wikidata",),
                qid=f"Q{serial}",
            )
            nodes.append(node)
            edges.append(
                GraphEdge(
                    source=root.id,
                    target=node.id,
                    label={
                        "Acteur": "avec",
                        "Genre": "genre",
                        "Pays": "produit dans",
                        "Année de sortie": "sorti en",
                        "Producteur": "produit par",
                        "Réalisateur": "réalisé par",
                    }[node_type],
                    sources=("wikidata",),
                )
            )
            serial += 1
    return root, nodes, edges


def test_film_neighbors_over_20_follow_priority_and_keep_no_orphan_edges(
    synthetique_film_over_20_neighbors,
):
    root, candidates, edges = synthetique_film_over_20_neighbors
    graph = KnowledgeGraph(nodes={root.id: root})

    batch = limit_exploration_batch(graph, candidates, edges)

    assert len(batch.nodes) == 20
    assert batch.omitted_node_count == 16
    assert [node.type for node in batch.nodes[:11]] == [
        "Réalisateur",
        "Réalisateur",
        "Producteur",
        "Année de sortie",
        "Pays",
        "Pays",
        "Pays",
        "Genre",
        "Genre",
        "Genre",
        "Genre",
    ]
    assert [node.id for node in batch.nodes[11:]] == [
        f"wd:Q{serial}" for serial in range(2, 11)
    ]
    all_ids = set(graph.nodes) | {node.id for node in batch.nodes}
    assert all(
        edge.source in all_ids and edge.target in all_ids
        for edge in batch.edges
    )
    assert len(batch.edges) == 20
