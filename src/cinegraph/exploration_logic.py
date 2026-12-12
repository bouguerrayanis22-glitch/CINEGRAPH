"""Décisions pures et limites applicables à une exploration du graphe."""

from __future__ import annotations

from dataclasses import dataclass
from typing import AbstractSet, Iterable

from cinegraph.config import EXPLORATION_NODE_LIMIT
from cinegraph.graph_model import (
    GraphEdge,
    GraphNode,
    KnowledgeGraph,
    add_to_graph,
)

_EXPLORABLE_TYPES = frozenset(
    {"Film", "Acteur", "Réalisateur", "Producteur"}
)
_FILM_NEIGHBOR_PRIORITY = {
    "Réalisateur": 0,
    "Producteur": 1,
    "Année de sortie": 2,
    "Pays": 3,
    "Genre": 4,
    "Acteur": 5,
}


@dataclass(frozen=True)
class ExplorationAvailability:
    button_visible: bool
    button_disabled: bool
    message: str | None = None


@dataclass(frozen=True)
class ExplorationBatch:
    nodes: tuple[GraphNode, ...]
    edges: tuple[GraphEdge, ...]
    omitted_node_count: int


def exploration_availability(
    node: GraphNode | None,
    explored_node_ids: AbstractSet[str],
) -> ExplorationAvailability:
    """Indique si le nœud sélectionné peut être exploré."""
    if node is None:
        return ExplorationAvailability(False, True)
    if node.type not in _EXPLORABLE_TYPES:
        return ExplorationAvailability(
            False,
            True,
            "Ce type de nœud ne peut pas être exploré.",
        )
    if node.id in explored_node_ids:
        return ExplorationAvailability(True, True, "Déjà exploré.")
    if node.type == "Film" and node.details_loaded:
        return ExplorationAvailability(True, True, "Détails déjà chargés.")
    qid = node.qid
    if qid is None and node.id.startswith("wd:"):
        qid = node.id[3:]
    if qid is None or not qid or node.id != f"wd:{qid}":
        return ExplorationAvailability(
            True,
            True,
            "Un identifiant Wikidata est requis pour explorer ce nœud.",
        )
    return ExplorationAvailability(True, False)


def limit_exploration_batch(
    graph: KnowledgeGraph,
    candidate_nodes: Iterable[GraphNode],
    candidate_edges: Iterable[GraphEdge],
    max_new_nodes: int = EXPLORATION_NODE_LIMIT,
) -> ExplorationBatch:
    """Priorise les voisins d'un film et limite les nouveaux nœuds par clic."""
    if isinstance(max_new_nodes, bool) or not isinstance(max_new_nodes, int):
        raise ValueError("max_new_nodes doit être un entier positif ou nul.")
    if max_new_nodes < 0:
        raise ValueError("max_new_nodes doit être un entier positif ou nul.")

    nodes = tuple(candidate_nodes)
    edges = tuple(candidate_edges)
    candidate_graph = KnowledgeGraph(nodes=dict(graph.nodes))
    add_to_graph(
        candidate_graph,
        nodes,
        (),
        max_nodes=len(graph.nodes) + len(nodes),
    )
    candidate_ids = tuple(dict.fromkeys(node.id for node in nodes))
    indexed_candidates = [
        (index, candidate_graph.nodes[node_id])
        for index, node_id in enumerate(candidate_ids)
        if node_id in candidate_graph.nodes
    ]
    existing_ids = set(graph.nodes)
    new_candidates = [
        item for item in indexed_candidates if item[1].id not in existing_ids
    ]
    prioritized_new = sorted(
        new_candidates,
        key=lambda item: (
            _FILM_NEIGHBOR_PRIORITY.get(item[1].type, 6),
            item[0],
        ),
    )
    admitted_ids = {
        node.id for _, node in prioritized_new[:max_new_nodes]
    }
    omitted_count = max(0, len(prioritized_new) - len(admitted_ids))
    included_ids = existing_ids | admitted_ids
    selected_nodes = tuple(
        node
        for _, node in sorted(
            indexed_candidates,
            key=lambda item: (
                _FILM_NEIGHBOR_PRIORITY.get(item[1].type, 6),
                item[0],
            ),
        )
        if node.id in included_ids
    )

    candidate_edge_graph = KnowledgeGraph(nodes=candidate_graph.nodes)
    add_to_graph(
        candidate_edge_graph,
        (),
        edges,
        max_nodes=len(candidate_edge_graph.nodes),
    )
    selected_edges = tuple(
        candidate_edge_graph.edges[key]
        for key in dict.fromkeys(
            (edge.source, edge.target, edge.label) for edge in edges
        )
        if key in candidate_edge_graph.edges
        and key[0] in included_ids
        and key[1] in included_ids
    )
    return ExplorationBatch(
        nodes=selected_nodes,
        edges=selected_edges,
        omitted_node_count=omitted_count,
    )
