"""Structures et conversion des données fusionnées en graphe de connaissances."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from cinegraph.config import GRAPH_NODE_LIMIT
from cinegraph.models import (
    MergedEntity,
    MergedFilm,
    MergedPerson,
    PersonData,
    SourceName,
    SourcedValue,
)
from cinegraph.sparql_client import validate_qid
from cinegraph.wikidata import PersonFilm, PersonRole

_SOURCE_ORDER: tuple[SourceName, ...] = ("wikidata", "dbpedia")
_ROLE_NODE_TYPES = {
    "réalisateur": "Réalisateur",
    "producteur": "Producteur",
    "acteur": "Acteur",
}
_PERSON_SEARCH_ROLES = {
    "Acteur": ("acteur", "avec"),
    "Réalisateur": ("réalisateur", "réalisé par"),
    "Producteur": ("producteur", "produit par"),
}


@dataclass(frozen=True)
class GraphNode:
    """Nœud indexé par un identifiant stable, avec provenance et identifiants."""

    id: str
    label: str
    type: str
    sources: tuple[SourceName, ...]
    details: dict[str, object] = field(default_factory=dict)
    qid: str | None = None
    dbpedia_uri: str | None = None
    details_loaded: bool = False


@dataclass(frozen=True)
class GraphEdge:
    """Relation orientée entre deux identifiants de nœuds du graphe."""

    source: str
    target: str
    label: str
    sources: tuple[SourceName, ...]


@dataclass
class KnowledgeGraph:
    """Graphe de session, indexé par identifiant de nœud et clé de relation."""

    nodes: dict[str, GraphNode] = field(default_factory=dict)
    edges: dict[tuple[str, str, str], GraphEdge] = field(default_factory=dict)


def _ordered_sources(*source_groups: tuple[SourceName, ...]) -> tuple[SourceName, ...]:
    return tuple(
        source
        for source in _SOURCE_ORDER
        if any(source in group for group in source_groups)
    )


def _merge_nodes(existing: GraphNode, incoming: GraphNode) -> GraphNode:
    details = dict(existing.details)
    for key, value in incoming.details.items():
        if key in {"roles", "sourced_values"} and isinstance(value, tuple):
            old_values = details.get(key, ())
            if isinstance(old_values, tuple):
                details[key] = tuple(dict.fromkeys(old_values + value))
            else:
                details[key] = value
        else:
            details.setdefault(key, value)
    return GraphNode(
        id=existing.id,
        label=existing.label,
        type=existing.type,
        sources=_ordered_sources(existing.sources, incoming.sources),
        details=details,
        qid=existing.qid or incoming.qid,
        dbpedia_uri=existing.dbpedia_uri or incoming.dbpedia_uri,
        details_loaded=existing.details_loaded or incoming.details_loaded,
    )


def _merge_edges(existing: GraphEdge, incoming: GraphEdge) -> GraphEdge:
    return GraphEdge(
        source=existing.source,
        target=existing.target,
        label=existing.label,
        sources=_ordered_sources(existing.sources, incoming.sources),
    )


def _entity_node(entity: MergedEntity, entity_type: str | None = None) -> GraphNode:
    return GraphNode(
        id=entity.id,
        label=entity.label,
        type=entity_type or entity.type,
        sources=entity.sources,
        details={"sourced_values": entity.details},
        qid=entity.qid,
        dbpedia_uri=entity.dbpedia_uri,
    )


def build_film_graph(merged_film: MergedFilm) -> tuple[list[GraphNode], list[GraphEdge]]:
    """Convertit uniquement les entités et relations présentes dans la fusion."""
    nodes_by_id: dict[str, GraphNode] = {}
    edges: list[GraphEdge] = []

    film_details: dict[str, object] = {
        "sourced_values": merged_film.details,
    }
    if merged_film.year is not None:
        film_details["year"] = merged_film.year
    if merged_film.release_date is not None:
        film_details["release_date"] = merged_film.release_date
    nodes_by_id[merged_film.id] = GraphNode(
        id=merged_film.id,
        label=merged_film.label,
        type="Film",
        sources=merged_film.sources,
        details=film_details,
        qid=merged_film.qid,
        dbpedia_uri=merged_film.dbpedia_uri,
        details_loaded=True,
    )

    relations: tuple[
        tuple[str, str, tuple[MergedPerson, ...]], ...
    ] = (
        ("réalisateur", "réalisé par", merged_film.directors),
        ("acteur", "avec", merged_film.actors),
        ("producteur", "produit par", merged_film.producers),
    )
    for role, relation_label, people in relations:
        for person in people:
            roles = tuple(dict.fromkeys(person.roles + (role,)))
            person_node = GraphNode(
                id=person.id,
                label=person.label,
                type=_ROLE_NODE_TYPES[role],
                sources=person.sources,
                details={
                    "sourced_values": person.details,
                    "roles": roles,
                },
                qid=person.qid,
                dbpedia_uri=person.dbpedia_uri,
            )
            existing = nodes_by_id.get(person.id)
            nodes_by_id[person.id] = (
                _merge_nodes(existing, person_node)
                if existing is not None
                else person_node
            )
            edges.append(
                GraphEdge(
                    source=merged_film.id,
                    target=person.id,
                    label=relation_label,
                    sources=person.sources,
                )
            )

    for entity in merged_film.genres:
        nodes_by_id.setdefault(entity.id, _entity_node(entity, "Genre"))
        edges.append(
            GraphEdge(
                source=merged_film.id,
                target=entity.id,
                label="genre",
                sources=entity.sources,
            )
        )

    for entity in merged_film.countries:
        nodes_by_id.setdefault(entity.id, _entity_node(entity, "Pays"))
        edges.append(
            GraphEdge(
                source=merged_film.id,
                target=entity.id,
                label="produit dans",
                sources=entity.sources,
            )
        )

    if merged_film.year is not None:
        year_id = f"year:{merged_film.year}"
        year_values = tuple(
            detail
            for detail in merged_film.details
            if detail.field == "year" and detail.value == str(merged_film.year)
        )
        year_sources = _ordered_sources(
            tuple(value.source for value in year_values)
        ) or ("wikidata",)
        nodes_by_id[year_id] = GraphNode(
            id=year_id,
            label=str(merged_film.year),
            type="Année de sortie",
            sources=year_sources,
            details={"sourced_values": year_values},
        )
        edges.append(
            GraphEdge(
                source=merged_film.id,
                target=year_id,
                label="sorti en",
                sources=year_sources,
            )
        )

    return list(nodes_by_id.values()), edges


def build_person_graph(person_data: PersonData) -> tuple[list[GraphNode], list[GraphEdge]]:
    """Construit un graphe léger depuis une personne et sa liste de films."""
    try:
        person_role, relation_label = _PERSON_SEARCH_ROLES[person_data.role]
    except KeyError as exc:
        raise ValueError(
            f"Rôle de personne non pris en charge : {person_data.role!r}"
        ) from exc

    person = person_data.candidate.person
    person_qid = validate_qid(person.qid)
    person_id = f"wd:{person_qid}"
    person_values: list[SourcedValue] = []
    candidate = person_data.candidate
    if candidate.birth_year is not None:
        person_values.append(
            SourcedValue(
                field="year",
                value=str(candidate.birth_year),
                source="wikidata",
            )
        )
    if candidate.description and candidate.description_language:
        person_values.append(
            SourcedValue(
                field="description",
                value=candidate.description,
                source="wikidata",
                language=candidate.description_language,
            )
        )
    dbpedia = person_data.dbpedia
    if dbpedia is not None and candidate.description is None:
        person_values.extend(
            SourcedValue(
                field="description",
                value=description,
                source="dbpedia",
                language="fr",
            )
            for description in dbpedia.description_fr
        )
        person_values.extend(
            SourcedValue(
                field="description",
                value=description,
                source="dbpedia",
                language="en",
            )
            for description in dbpedia.description_en
        )

    nodes_by_id: dict[str, GraphNode] = {
        person_id: GraphNode(
            id=person_id,
            label=person.label,
            type=person_data.role,
            sources=person_data.sources,
            details={
                "roles": (person_role,),
                "sourced_values": tuple(dict.fromkeys(person_values)),
            },
            qid=person_qid,
            dbpedia_uri=dbpedia.resource_uri if dbpedia is not None else None,
        )
    }
    edges_by_key: dict[tuple[str, str, str], GraphEdge] = {}
    for film in person_data.films:
        film_qid = validate_qid(film.film.qid)
        film_id = f"wd:{film_qid}"
        film_details: dict[str, object] = {}
        if film.year is not None:
            film_details["year"] = film.year
        nodes_by_id.setdefault(
            film_id,
            GraphNode(
                id=film_id,
                label=film.film.label,
                type="Film",
                sources=("wikidata",),
                details=film_details,
                qid=film_qid,
                details_loaded=False,
            ),
        )
        edge = GraphEdge(
            source=film_id,
            target=person_id,
            label=relation_label,
            sources=("wikidata",),
        )
        edges_by_key[(edge.source, edge.target, edge.label)] = edge

        if film.year is not None:
            year_id = f"year:{film.year}"
            year_value = SourcedValue(
                field="year",
                value=str(film.year),
                source="wikidata",
            )
            nodes_by_id.setdefault(
                year_id,
                GraphNode(
                    id=year_id,
                    label=str(film.year),
                    type="Année de sortie",
                    sources=("wikidata",),
                    details={"sourced_values": (year_value,)},
                ),
            )
            year_edge = GraphEdge(
                source=film_id,
                target=year_id,
                label="sorti en",
                sources=("wikidata",),
            )
            edges_by_key[(year_edge.source, year_edge.target, year_edge.label)] = (
                year_edge
            )

    return list(nodes_by_id.values()), list(edges_by_key.values())


def build_person_exploration_graph(
    person_node: GraphNode,
    role: PersonRole,
    films: tuple[PersonFilm, ...],
) -> tuple[list[GraphNode], list[GraphEdge]]:
    """Construit seulement les films légers et leurs relations vers la personne."""
    role_configuration = {
        "Acteur": ("Acteur", "avec"),
        "Réalisateur": ("Réalisateur", "réalisé par"),
        "Producteur": ("Producteur", "produit par"),
    }
    expected_type, relation_label = role_configuration[role]
    if person_node.type != expected_type:
        raise ValueError(
            f"Le rôle {role!r} ne correspond pas au type du nœud "
            f"{person_node.type!r}."
        )
    if person_node.qid is None or person_node.id != f"wd:{person_node.qid}":
        raise ValueError("Le nœud personne doit avoir un QID Wikidata cohérent.")

    nodes_by_id: dict[str, GraphNode] = {}
    edges_by_key: dict[tuple[str, str, str], GraphEdge] = {}
    for film in films:
        qid = validate_qid(film.film.qid)
        film_id = f"wd:{qid}"
        details: dict[str, object] = {}
        if film.year is not None:
            details["year"] = film.year
        nodes_by_id.setdefault(
            film_id,
            GraphNode(
                id=film_id,
                label=film.film.label,
                type="Film",
                sources=("wikidata",),
                details=details,
                qid=qid,
                details_loaded=False,
            ),
        )
        edge = GraphEdge(
            source=film_id,
            target=person_node.id,
            label=relation_label,
            sources=("wikidata",),
        )
        edges_by_key[(edge.source, edge.target, edge.label)] = edge

    return list(nodes_by_id.values()), list(edges_by_key.values())


def add_to_graph(
    graph: KnowledgeGraph,
    new_nodes: Iterable[GraphNode],
    new_edges: Iterable[GraphEdge],
    max_nodes: int = GRAPH_NODE_LIMIT,
) -> bool:
    """Ajoute les éléments sans doublon et renvoie True si le plafond est atteint."""
    if isinstance(max_nodes, bool) or not isinstance(max_nodes, int) or max_nodes < 0:
        raise ValueError("max_nodes doit être un entier positif ou nul.")

    for node in new_nodes:
        existing = graph.nodes.get(node.id)
        if existing is not None:
            graph.nodes[node.id] = _merge_nodes(existing, node)
        elif len(graph.nodes) < max_nodes:
            graph.nodes[node.id] = node

    for edge in new_edges:
        if edge.source not in graph.nodes or edge.target not in graph.nodes:
            continue
        edge_key = (edge.source, edge.target, edge.label)
        existing_edge = graph.edges.get(edge_key)
        graph.edges[edge_key] = (
            _merge_edges(existing_edge, edge)
            if existing_edge is not None
            else edge
        )

    return len(graph.nodes) >= max_nodes
