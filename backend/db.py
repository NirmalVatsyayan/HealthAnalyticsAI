"""
Everything that talks to Neo4j.

- run_read()         run a query that may only read. Neo4j itself refuses writes here.
- run_write()        run one of our own fixed write queries.
- get_schema_text()  describe the graph as text, so the LLM knows what it can query.
"""

import json
import os
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase, unit_of_work
from neo4j.graph import Node, Path as GraphPath, Relationship

from backend.privacy import hide_mobile_numbers

# Read settings from .env in the project folder. A shared .env in a parent folder is
# read too; the closest file wins, because load_dotenv never replaces existing values.
PROJECT_FOLDER = Path(__file__).resolve().parent.parent
for folder in [PROJECT_FOLDER, *PROJECT_FOLDER.parents]:
    load_dotenv(folder / ".env")

# One driver (a pool of connections) is shared by the whole app.
driver = GraphDatabase.driver(
    os.environ["NEO4J_URI"],
    auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"]),
    notifications_min_severity="OFF",  # hide hints such as "this label does not exist yet"
)

MAX_ROWS = 50
TIMEOUT_SECONDS = 20

# Short lists, such as the professions, are written out in full in the schema text,
# so the LLM uses the exact names. Users are never listed.
MAX_LISTED_VALUES = 40


def run_read(cypher, max_rows=MAX_ROWS, **params):
    """Run a query in a read transaction. Returns at most max_rows rows, as dictionaries."""

    @unit_of_work(timeout=TIMEOUT_SECONDS)
    def work(tx):
        result = tx.run(cypher, params)
        return [record.data() for record in result.fetch(max_rows)]

    with driver.session() as session:
        return session.execute_read(work)


# --- Graph pictures (see graph_view.py) ---------------------------------------------

MAX_GRAPH_ROWS = 200
MAX_GRAPH_NODES = 300  # more circles than this are too many to read


def run_read_graph(cypher, **params):
    """Run a query in a read transaction and return the nodes and relationships it returned.

    Rows are ignored; only nodes, relationships and paths (also inside lists) are kept.
    What the query returns under the name "highlight" (RETURN p, r AS highlight) is where the
    answer comes from; the browser draws it in a different colour.
    Returns {"nodes", "relationships", "highlight", "cut_off"}, ready to send as JSON.
    """

    @unit_of_work(timeout=TIMEOUT_SECONDS)
    def work(tx):
        nodes, relationships, highlight = {}, {}, set()
        for record in tx.run(cypher, params).fetch(MAX_GRAPH_ROWS):
            for key, value in record.items():
                collect_graph(value, nodes, relationships)
                if key == "highlight":
                    found_nodes, found_relationships = {}, {}
                    collect_graph(value, found_nodes, found_relationships)
                    # A highlighted relationship marks only itself, not the nodes at its ends.
                    highlight.update(found_relationships or found_nodes)
        return graph_to_json(nodes, relationships, highlight)

    with driver.session() as session:
        return session.execute_read(work)


def collect_graph(value, nodes, relationships):
    """Add every node and relationship found in one returned value. Keys are Neo4j's own ids."""
    if isinstance(value, GraphPath):
        for node in value.nodes:
            nodes[node.element_id] = node
        for relationship in value.relationships:
            relationships[relationship.element_id] = relationship
    elif isinstance(value, Node):
        nodes[value.element_id] = value
    elif isinstance(value, Relationship):
        relationships[value.element_id] = value
        for node in (value.start_node, value.end_node):
            nodes.setdefault(node.element_id, node)
    elif isinstance(value, list):
        for item in value:
            collect_graph(item, nodes, relationships)


def graph_to_json(nodes, relationships, highlight):
    kept = list(nodes.values())[:MAX_GRAPH_NODES]
    kept_ids = {node.element_id for node in kept}
    return {
        "nodes": [
            {"id": node.element_id, "labels": sorted(node.labels), "properties": plain_properties(node)}
            for node in kept
        ],
        "relationships": [
            {
                "id": rel.element_id,
                "type": rel.type,
                "start": rel.start_node.element_id,
                "end": rel.end_node.element_id,
                "properties": plain_properties(rel),
            }
            for rel in relationships.values()
            if rel.start_node.element_id in kept_ids and rel.end_node.element_id in kept_ids
        ],
        "highlight": sorted(highlight),
        "cut_off": len(nodes) > MAX_GRAPH_NODES,
    }


def plain_properties(item):
    """The properties as plain JSON values (dates become text), without bookkeeping ones,
    and with mobile numbers hidden (see privacy.py)."""
    properties = {key: value for key, value in dict(item).items() if not is_internal(key)}
    return hide_mobile_numbers(json.loads(json.dumps(properties, default=str)))


def run_write(cypher, **params):
    """Run a query in a write transaction. Never pass LLM-written Cypher to this function."""
    with driver.session() as session:
        return session.execute_write(lambda tx: tx.run(cypher, params).data())


# --- Schema text -------------------------------------------------------------------

_schema_text = None  # cached, because building it takes several queries


def get_schema_text():
    """Return the schema text, building it on the first call."""
    if _schema_text is None:
        refresh_schema_text()
    return _schema_text


def refresh_schema_text():
    """Rebuild the schema text. Called after new facts are written to the graph."""
    global _schema_text

    with driver.session() as session:
        labels = session.run("CALL db.labels() YIELD label RETURN label ORDER BY label").value()
        types = session.run(
            "CALL db.relationshipTypes() YIELD relationshipType AS type RETURN type ORDER BY type"
        ).value()
        node_properties = session.run(
            "CALL db.schema.nodeTypeProperties() YIELD nodeLabels, propertyName, propertyTypes "
            "UNWIND nodeLabels AS owner RETURN owner, propertyName, propertyTypes"
        ).data()
        relationship_properties = session.run(
            "CALL db.schema.relTypeProperties() YIELD relType, propertyName, propertyTypes "
            "RETURN replace(replace(relType, ':', ''), '`', '') AS owner, propertyName, propertyTypes"
        ).data()
        # Which labels does each relationship connect, and in which direction?
        connections = session.run(
            "MATCH (a)-[r]->(b) RETURN DISTINCT labels(a)[0] AS start, type(r) AS type, labels(b)[0] AS end"
        ).data()
        # The names in each short list, e.g. every profession
        short_lists = session.run(
            "MATCH (n) WHERE NOT n:User AND n.name IS NOT NULL "
            "WITH labels(n)[0] AS label, collect(n {.name, .state, .aliases}) AS nodes "
            "WHERE size(nodes) <= $limit RETURN label, nodes ORDER BY label",
            limit=MAX_LISTED_VALUES,
        ).data()

    lines = ["Nodes:"]
    for label in labels:
        properties = format_properties(node_properties, label)
        if properties:  # a label without properties has no nodes yet
            lines.append(f"  (:{label}{properties})")

    lines.append("Relationships:")
    for type_ in types:
        properties = format_properties(relationship_properties, type_)
        for c in connections:
            if c["type"] == type_:
                lines.append(f"  (:{c['start']})-[:{type_}{properties}]->(:{c['end']})")

    lines.append("All names of the short lists, with [other names]:")
    for row in short_lists:
        names = sorted(format_name(node) for node in row["nodes"])
        lines.append(f"  {row['label']}: " + ", ".join(names))

    _schema_text = "\n".join(lines)


def format_name(node):
    """Example: "PCOD/PCOS [PCOD, PCOS]", or "Aurangabad (state: Bihar)" for a city."""
    text = node["name"]
    if node["state"]:
        text += f" (state: {node['state']})"
    if node["aliases"]:
        text += " [" + ", ".join(node["aliases"]) + "]"
    return text


def format_properties(rows, owner):
    """Example: " {name: STRING, birth_year: INTEGER}". Empty if there are none."""
    properties = {}
    for row in rows:
        name = row["propertyName"]
        types = [t for t in row["propertyTypes"] or [] if "NOTHING" not in t]  # NOTHING: an empty list
        if row["owner"] == owner and name and types and not is_internal(name):
            properties[name] = types[0].replace(" NOT NULL", "")
    if not properties:
        return ""
    return " {" + ", ".join(f"{name}: {type_}" for name, type_ in sorted(properties.items())) + "}"


def is_internal(property_name):
    """Bookkeeping properties that would only distract the LLM (see facts.py)."""
    return property_name == "search_text" or property_name.endswith(
        ("_source", "_added_at", "_original_text")
    )
