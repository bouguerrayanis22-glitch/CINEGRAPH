"""Préparation et affichage Streamlit du graphe interactif."""

from __future__ import annotations

from dataclasses import dataclass

import streamlit as st
from streamlit_agraph import Config, Edge, Node, agraph

from cinegraph.config import GRAPH_NODE_LIMIT
from cinegraph.graph_model import GraphEdge, GraphNode, KnowledgeGraph
from cinegraph.models import SourcedValue, SourceName

NODE_TYPE_COLORS: dict[str, str] = {
    "Film": "#1E88E5",
    "Acteur": "#43A047",
    "Réalisateur": "#FB8C00",
    "Producteur": "#8E24AA",
    "Genre": "#E53935",
    "Pays": "#00ACC1",
    "Année de sortie": "#757575",
}

SOURCE_BORDER_COLORS: dict[str, str] = {
    "wikidata": "#00897B",
    "dbpedia": "#F4511E",
    "wikidata+dbpedia": "#5E35B1",
}

_LEGEND_COLOR_NAMES = {
    "Film": "blue",
    "Acteur": "green",
    "Réalisateur": "orange",
    "Producteur": "violet",
    "Genre": "red",
    "Pays": "blue",
    "Année de sortie": "gray",
}

_FIELD_LABELS = {
    "year": "Année",
    "release_date": "Date de sortie",
    "description": "Description",
    "runtime": "Durée",
}

# Largeur maximale du graphe sur un écran large, en pixels.
GRAPH_CANVAS_MAX_WIDTH_PX = 800
# La largeur suit la colonne étroite sans dépasser la largeur maximale.
GRAPH_CANVAS_WIDTH_CSS = f"min(100%, {GRAPH_CANVAS_MAX_WIDTH_PX}px)"
# Hauteur du graphe en pixels.
GRAPH_CANVAS_HEIGHT_PX = 620
# Taille de police des libellés de nœuds.
GRAPH_NODE_FONT_SIZE = 15
# Taille de police des libellés de relations.
GRAPH_EDGE_FONT_SIZE = 10
# Le redimensionnement automatique garde le canvas ajusté à son conteneur.
GRAPH_AUTO_RESIZE = True
# Solveur physique conservé pour espacer les nœuds du graphe.
GRAPH_PHYSICS_SOLVER = "barnesHut"
# Répulsion du solveur Barnes-Hut, négative et plus forte pour mieux séparer.
GRAPH_BARNES_HUT_GRAVITATIONAL_CONSTANT = -8000
# Gravité centrale réduite pour limiter le regroupement des nœuds.
GRAPH_BARNES_HUT_CENTRAL_GRAVITY = 0.15
# Longueur des ressorts qui relient les nœuds.
GRAPH_BARNES_HUT_SPRING_LENGTH = 180
# Raideur des ressorts entre les nœuds.
GRAPH_BARNES_HUT_SPRING_CONSTANT = 0.04
# Évite davantage le chevauchement en tenant compte de la taille des nœuds.
GRAPH_BARNES_HUT_AVOID_OVERLAP = 0.5


@dataclass(frozen=True)
class PreparedDetail:
    """Valeur destinée au panneau, avec ses qualificatifs de provenance."""

    label: str
    value: str
    source: SourceName | None = None
    language: str | None = None
    unit: str | None = None
    value_type: str | None = None
    datatype: str | None = None


@dataclass(frozen=True)
class PreparedNodeDetails:
    """Représentation pure des informations affichées pour un nœud."""

    label: str | None = None
    node_type: str | None = None
    sources: tuple[SourceName, ...] = ()
    identifiers: tuple[tuple[str, str], ...] = ()
    details: tuple[PreparedDetail, ...] = ()
    prompt: str | None = None
    exploration_message: str | None = None


@dataclass(frozen=True)
class NodeCountStatus:
    """Compteur de nœuds et état du plafond du graphe."""

    display: str
    limit_reached: bool
    warning: str | None = None


def _sources_label(sources: tuple[SourceName, ...]) -> str:
    return ", ".join(sources) if sources else "source non renseignée"


def _border_color(sources: tuple[SourceName, ...]) -> str:
    source_set = set(sources)
    if {"wikidata", "dbpedia"}.issubset(source_set):
        return SOURCE_BORDER_COLORS["wikidata+dbpedia"]
    if "wikidata" in source_set:
        return SOURCE_BORDER_COLORS["wikidata"]
    if "dbpedia" in source_set:
        return SOURCE_BORDER_COLORS["dbpedia"]
    return "#546E7A"


def display_node_label(node: GraphNode) -> str:
    """Fournit un libellé lisible sans modifier les données du nœud."""
    if (
        node.type == "Film"
        and node.qid is not None
        and node.label in {node.qid, node.id}
    ):
        return f"Sans titre ({node.qid})"
    return node.label


def _node_title(node: GraphNode) -> str:
    lines = [
        display_node_label(node),
        f"Type : {node.type}",
        f"Sources : {_sources_label(node.sources)}",
        f"Identifiant : {node.id}",
    ]
    if node.qid is not None:
        lines.append(f"QID : {node.qid}")
    if node.dbpedia_uri is not None:
        lines.append(f"DBpedia : {node.dbpedia_uri}")
    return "\n".join(lines)


def build_agraph_elements(
    graph: KnowledgeGraph,
) -> tuple[list[Node], list[Edge]]:
    """Convertit le graphe en objets streamlit-agraph sans doublons d'identifiant."""
    unique_nodes: dict[str, GraphNode] = {}
    for node in graph.nodes.values():
        unique_nodes.setdefault(node.id, node)

    nodes = [
        Node(
            id=node.id,
            label=display_node_label(node),
            title=_node_title(node),
            color={
                "background": NODE_TYPE_COLORS.get(node.type, "#757575"),
                "border": _border_color(node.sources),
                "highlight": {
                    "background": NODE_TYPE_COLORS.get(node.type, "#757575"),
                    "border": _border_color(node.sources),
                },
                "hover": {
                    "background": NODE_TYPE_COLORS.get(node.type, "#757575"),
                    "border": _border_color(node.sources),
                },
            },
            borderWidth=3,
            size=30 if node.type == "Film" else 22,
        )
        for node in unique_nodes.values()
    ]
    node_ids = set(unique_nodes)

    unique_edges: dict[tuple[str, str, str], GraphEdge] = {}
    for edge in graph.edges.values():
        if edge.source not in node_ids or edge.target not in node_ids:
            continue
        edge_key = (edge.source, edge.target, edge.label)
        unique_edges.setdefault(edge_key, edge)

    edges = [
        Edge(
            source=edge.source,
            target=edge.target,
            label=edge.label,
            title=f"Sources : {_sources_label(edge.sources)}",
            color="#64748B",
            font={"align": "middle", "size": 12},
        )
        for edge in unique_edges.values()
    ]
    return nodes, edges


def make_graph_config() -> Config:
    """Crée une configuration responsive avec zoom et déplacement."""
    config = Config(
        width=GRAPH_CANVAS_MAX_WIDTH_PX,
        height=GRAPH_CANVAS_HEIGHT_PX,
        directed=True,
        physics=True,
        hierarchical=False,
        solver=GRAPH_PHYSICS_SOLVER,
        stabilization=True,
        fit=True,
        minVelocity=0.75,
        maxVelocity=50,
        interaction={
            "dragNodes": True,
            "dragView": True,
            "zoomView": True,
            "hover": True,
        },
        nodes={"font": {"size": GRAPH_NODE_FONT_SIZE}},
        edges={
            "font": {"align": "middle", "size": GRAPH_EDGE_FONT_SIZE},
            "smooth": {"type": "dynamic"},
        },
        autoResize=GRAPH_AUTO_RESIZE,
    )
    config.width = GRAPH_CANVAS_WIDTH_CSS
    config.physics["barnesHut"] = {
        "gravitationalConstant": GRAPH_BARNES_HUT_GRAVITATIONAL_CONSTANT,
        "centralGravity": GRAPH_BARNES_HUT_CENTRAL_GRAVITY,
        "springLength": GRAPH_BARNES_HUT_SPRING_LENGTH,
        "springConstant": GRAPH_BARNES_HUT_SPRING_CONSTANT,
        "avoidOverlap": GRAPH_BARNES_HUT_AVOID_OVERLAP,
    }
    return config


def _detail_label(field: str) -> str:
    return _FIELD_LABELS.get(field, field.replace("_", " ").capitalize())


def prepare_node_details(
    node: GraphNode | None,
    *,
    exploration_message: str | None = None,
) -> PreparedNodeDetails:
    """Prépare les détails sourcés sans effectuer d'appel Streamlit."""
    if node is None:
        return PreparedNodeDetails(
            prompt="Cliquez sur un nœud du graphe pour afficher ses détails."
        )

    identifiers = [("Identifiant", node.id)]
    if node.qid is not None:
        identifiers.append(("QID", node.qid))
    if node.dbpedia_uri is not None:
        identifiers.append(("URI DBpedia", node.dbpedia_uri))

    raw_sourced_values = node.details.get("sourced_values", ())
    sourced_values = (
        raw_sourced_values
        if isinstance(raw_sourced_values, (tuple, list))
        else ()
    )
    details: list[PreparedDetail] = []
    represented_fields: set[str] = set()
    for value in sourced_values:
        if not isinstance(value, SourcedValue):
            continue
        represented_fields.add(value.field)
        details.append(
            PreparedDetail(
                label=_detail_label(value.field),
                value=value.value,
                source=value.source,
                language=value.language,
                unit=value.unit,
                value_type=value.value_type,
                datatype=value.datatype,
            )
        )

    roles = node.details.get("roles")
    if isinstance(roles, (tuple, list)) and roles:
        details.append(
            PreparedDetail(
                label="Rôles",
                value=", ".join(str(role) for role in roles),
            )
        )

    for field, label in (
        ("year", "Année"),
        ("release_date", "Date de sortie"),
    ):
        value = node.details.get(field)
        if value is not None and field not in represented_fields:
            details.append(PreparedDetail(label=label, value=str(value)))

    return PreparedNodeDetails(
        label=display_node_label(node),
        node_type=node.type,
        sources=node.sources,
        identifiers=tuple(identifiers),
        details=tuple(details),
        exploration_message=exploration_message,
    )


def render_node_details(
    node: GraphNode | None,
    *,
    exploration_message: str | None = None,
) -> None:
    """Affiche en français le nœud sélectionné ou une invite de sélection."""
    prepared = prepare_node_details(
        node,
        exploration_message=exploration_message,
    )
    st.subheader("Détails du nœud")
    if prepared.prompt is not None:
        st.info(prepared.prompt)
        return

    st.write(prepared.label)
    st.write(f"Type : {prepared.node_type}")
    st.write(f"Sources : {_sources_label(prepared.sources)}")
    for label, value in prepared.identifiers:
        st.write(f"{label} : {value}")

    for detail in prepared.details:
        qualifiers = []
        if detail.source is not None:
            qualifiers.append(f"source : {detail.source}")
        if detail.language is not None:
            qualifiers.append(f"langue : {detail.language}")
        if detail.value_type is not None:
            type_label = "nombre" if detail.value_type == "number" else "littéral"
            qualifiers.append(f"type : {type_label}")
        if detail.unit is not None:
            qualifiers.append(f"unité : {detail.unit}")
        if detail.datatype is not None:
            qualifiers.append(f"datatype : {detail.datatype}")
        suffix = f" ({'; '.join(qualifiers)})" if qualifiers else ""
        st.write(f"{detail.label} : {detail.value}{suffix}")
    if prepared.exploration_message is not None:
        st.info(prepared.exploration_message)


def prepare_node_count(
    node_count: int,
    max_nodes: int = GRAPH_NODE_LIMIT,
) -> NodeCountStatus:
    """Calcule le compteur et le message d'avertissement sans effet Streamlit."""
    if (
        isinstance(node_count, bool)
        or not isinstance(node_count, int)
        or node_count < 0
    ):
        raise ValueError("node_count doit être un entier positif ou nul.")
    if isinstance(max_nodes, bool) or not isinstance(max_nodes, int) or max_nodes < 0:
        raise ValueError("max_nodes doit être un entier positif ou nul.")

    reached = node_count >= max_nodes
    warning = (
        f"Plafond de nœuds atteint : {node_count} / {max_nodes}."
        if reached
        else None
    )
    return NodeCountStatus(
        display=f"{node_count} / {max_nodes}",
        limit_reached=reached,
        warning=warning,
    )


def render_node_count(
    graph: KnowledgeGraph,
    max_nodes: int = GRAPH_NODE_LIMIT,
) -> None:
    """Affiche le nombre de nœuds et avertit lorsque le plafond est atteint."""
    status = prepare_node_count(len(graph.nodes), max_nodes)
    st.caption(f"Nœuds : {status.display}")
    if status.warning is not None:
        st.warning(status.warning)


def render_legend() -> None:
    """Affiche les couleurs des types de nœuds et des sources en bordure."""
    st.subheader("Légende")
    st.markdown("**Couleur de fond : type de nœud**")
    for node_type, color in NODE_TYPE_COLORS.items():
        streamlit_color = _LEGEND_COLOR_NAMES[node_type]
        st.markdown(
            f":{streamlit_color}[●] **{node_type}** — `{color}`"
        )

    st.markdown("**Couleur de bordure : provenance**")
    for source_label, color, streamlit_color in (
        ("wikidata", SOURCE_BORDER_COLORS["wikidata"], "green"),
        ("dbpedia", SOURCE_BORDER_COLORS["dbpedia"], "orange"),
        (
            "wikidata + dbpedia",
            SOURCE_BORDER_COLORS["wikidata+dbpedia"],
            "violet",
        ),
    ):
        st.markdown(
            f":{streamlit_color}[●] **{source_label}** — `{color}`"
        )


def render_graph_canvas(
    graph: KnowledgeGraph,
    selected_node_id: str | None = None,
) -> str | None:
    """Affiche uniquement le graphe et renvoie le nœud cliqué, s'il y en a un."""
    nodes, edges = build_agraph_elements(graph)
    clicked_node_id = agraph(nodes, edges, make_graph_config())
    return clicked_node_id if isinstance(clicked_node_id, str) else selected_node_id


def render_graph(
    graph: KnowledgeGraph,
    selected_node_id: str | None = None,
    max_nodes: int = GRAPH_NODE_LIMIT,
) -> str | None:
    """Affiche le graphe, le compteur, la légende et les détails de sélection."""
    render_node_count(graph, max_nodes)
    render_legend()
    selected_node_id = render_graph_canvas(graph, selected_node_id)

    selected_node = (
        graph.nodes.get(selected_node_id)
        if selected_node_id is not None
        else None
    )
    render_node_details(selected_node)
    return selected_node_id
