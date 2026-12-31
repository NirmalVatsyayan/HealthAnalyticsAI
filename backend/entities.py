"""
Finds the graph node that a typed name refers to.

People type "priya sharma", "Bombay" or "kne pain". Two steps bridge the gap:

1. The full-text index returns nodes whose name or other names share a similar word
   (fuzzy search: "kne" still finds "knee").
2. name_matches() keeps only the nodes where EVERY typed word fits.
   "Priya Sharma" fits "Priya Sharma", but not "Priya Patel".

Many users share a name, so a user found this way comes with their user id and city.
"""

import re
from difflib import SequenceMatcher

from backend.db import run_read

# The limit is high because common words match many nodes ("Priya" matches about 100 users).
SEARCH_QUERY = """
CALL db.index.fulltext.queryNodes('entity_search', $search, {limit: 50}) YIELD node
WHERE labels(node)[0] IN $labels
RETURN labels(node)[0] AS label, node.name AS name, node.user_id AS user_id, node.state AS state,
       coalesce(node.aliases, []) AS aliases, node.search_text AS search_text,
       COLLECT { MATCH (node)-[:LIVES_IN]->(city:City) RETURN city.name }[0] AS city
"""


def find_entities(name, label):
    """Return the matching nodes as dictionaries. Empty if nothing fits."""
    words = get_words(name)
    if not words:
        return []

    # "~" means fuzzy: "kne~" also finds "knee". Short words stay exact.
    search = " ".join(f"{word} {word}~" if len(word) > 3 else word for word in words)
    nodes = run_read(SEARCH_QUERY, search=search, labels=[label])

    # An exact name, other name or user id beats everything else.
    exact = [n for n in nodes if name.lower() in [x.lower() for x in all_names(n)]]
    return exact or [n for n in nodes if name_matches(name, n["search_text"])]


def all_names(node):
    return [node["name"], *node["aliases"], *([node["user_id"]] if node["user_id"] else [])]


def name_matches(typed, known):
    """True if every typed word fits some word of the known name."""
    known_words = get_words(known)
    return all(any(word_matches(t, k) for k in known_words) for t in get_words(typed))


def word_matches(typed, known):
    return SequenceMatcher(None, typed, known).ratio() >= 0.8  # 1 means identical


def get_words(text):
    # Letters and digits only: this also removes characters that are special in a search.
    return re.findall(r"\w+", text.lower())


# A node picked with "@" in the chat, found by its exact key: no guessing needed.
MENTION_QUERY = """
MATCH (node:$($label)) WHERE {condition}
RETURN labels(node)[0] AS label, node.name AS name, node.user_id AS user_id, node.state AS state,
       COLLECT { MATCH (node)-[:LIVES_IN]->(city:City) RETURN city.name }[0] AS city
LIMIT 1
"""


def find_mention(label, name, user_id=None):
    """The node that was picked with "@", like find_entities() returns it, or None if it is not
    in the graph. A user is found by user id, a city by "name, state", the rest by name."""
    if label == "User":
        condition, params = "node.user_id = $user_id", {"user_id": user_id}
    elif label == "City" and ", " in name:
        city, state = name.rsplit(", ", 1)
        condition, params = "node.name = $name AND node.state = $state", {"name": city, "state": state}
    else:
        condition, params = "node.name = $name", {"name": name}
    rows = run_read(MENTION_QUERY.replace("{condition}", condition), label=label, **params)
    return rows[0] if rows else None


def describe_node(node):
    """How a node is shown to people: users get their id and city, cities their state."""
    if node["label"] == "User":
        return f"{node['name']} ({node['user_id']}, {node['city']})"
    if node["label"] == "City":
        return f"{node['name']} ({node['state']})"
    return node["name"]
