"""
Facts that are added to the graph through the chat.

Safety principle: the LLM never writes Cypher that changes data. It only fills in the
Pydantic models below. Our own fixed queries, at the bottom of this file, do the writing.

Only a few things may change through the chat (see ALLOWED_RELATIONS). Profile details
such as name, mobile number, date of birth, city and language may not.

Life of a fact:  LLM fills a model -> check_fact() -> fact_exists()
                 -> person clicks Confirm -> check_fact() again -> write_fact()
"""

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel

from backend.db import run_read, run_write

# --- Fact models -------------------------------------------------------------------

Label = Literal[
    "User", "HealthIssue", "HealthGroup", "Goal", "Profession", "City", "State", "Country", "Language"
]  # fmt: skip


class Entity(BaseModel):
    """One node. Users are found by user_id, because many users share a name."""

    label: Label
    name: str
    user_id: str | None = None  # filled in by our code, not by the LLM


class AliasFact(BaseModel):
    """Another name for something. Example: Thyroid is also called "Hashimoto"."""

    type: Literal["alias"]
    entity: Entity
    alias: str


class RelationFact(BaseModel):
    """A connection between two nodes. Example: user U00042 HAS_HEALTH_ISSUE Knee Pain."""

    type: Literal["relation"]
    subject: Entity
    relation: str
    object: Entity


Fact = AliasFact | RelationFact


class ExtractedFacts(BaseModel):
    """What the LLM returns. Plain lists work with every LLM provider."""

    aliases: list[AliasFact]
    relations: list[RelationFact]
    contains_question: bool


class ProposedFact(BaseModel):
    """A fact plus what the confirmation card shows."""

    fact: Fact
    text: str  # readable form
    status: Literal["new", "already_exists"]
    original_text: str  # the sentence that was typed


# --- Rules -------------------------------------------------------------------------

# The only relationships the chat may add, and the labels they connect
ALLOWED_RELATIONS = {
    "HAS_HEALTH_ISSUE": ("User", "HealthIssue"),
    "HAS_GOAL": ("User", "Goal"),
    "WORKS_AS": ("User", "Profession"),
    "REFERRED": ("User", "User"),
    "RELATED_TO": ("HealthIssue", "HealthIssue"),
}

# A health issue or goal that is not in the graph yet may be created. Everything else must exist.
CAN_BE_CREATED = {"HealthIssue", "Goal"}

NOT_ALLOWED = (
    "the chat can only add a user's health issues, goals, profession and referrals, related "
    "health issues, and other names. Profile details such as name, mobile number, date of "
    "birth, city and language can only be changed by the user in their profile"
)


def get_entities(fact):
    """The one or two entities a fact mentions."""
    return [fact.subject, fact.object] if fact.type == "relation" else [fact.entity]


def check_fact(fact):
    """Return the reason why a fact is not allowed, or None if it is fine."""
    if not all(entity.name.strip() for entity in get_entities(fact)):
        return "a name is missing"

    if fact.type == "alias":
        if not fact.alias.strip():
            return "the other name is empty"
        if fact.entity.label == "User":
            return NOT_ALLOWED

    if fact.type == "relation":
        if fact.relation not in ALLOWED_RELATIONS:
            return NOT_ALLOWED
        start, end = ALLOWED_RELATIONS[fact.relation]
        if (fact.subject.label, fact.object.label) != (start, end):
            return f"{fact.relation} must go from a {start} to a {end}"
    return None


def find_missing(fact):
    """Return the first entity that must exist but is not in the graph, or None."""
    for entity in get_entities(fact):
        if entity.label in CAN_BE_CREATED:
            continue
        if not run_read(f"MATCH {node(entity, 'n')} RETURN 1", **key(entity, "n")):
            return entity
    return None


def describe(fact):
    """Readable form. Example: Priya Sharma (U00042) —HAS_HEALTH_ISSUE→ Knee Pain (HealthIssue)"""
    names = [f"{e.name} ({e.user_id or e.label})" for e in get_entities(fact)]
    if fact.type == "alias":
        return f"{names[0]} is also called {fact.alias}"
    return f"{names[0]} —{fact.relation}→ {names[1]}"


# --- Building the queries --------------------------------------------------------------
#
# Labels and relationship types cannot be query parameters in Cypher, so they are placed in
# the query text. That is safe: Pydantic only accepts the labels listed above, and
# check_fact() only accepts the relationship types in ALLOWED_RELATIONS.


def node(entity, variable):
    """The Cypher pattern for one entity. Example: (a:User {user_id: $a})"""
    property_name = "user_id" if entity.label == "User" else "name"
    return f"({variable}:{entity.label} {{{property_name}: ${variable}}})"


def key(entity, variable):
    """The parameter that goes with node(). Example: {"a": "U00042"}"""
    return {variable: entity.user_id if entity.label == "User" else entity.name}


def fact_exists(fact):
    if fact.type == "alias":
        query = f"MATCH {node(fact.entity, 'a')} WHERE $alias IN a.aliases RETURN 1"
        return bool(run_read(query, alias=fact.alias, **key(fact.entity, "a")))
    query = f"MATCH {node(fact.subject, 'a')}-[:{fact.relation}]->{node(fact.object, 'b')} RETURN 1"
    return bool(run_read(query, **key(fact.subject, "a"), **key(fact.object, "b")))


# --- Writing -------------------------------------------------------------------------
#
# Everything added through the chat is labelled with where it came from:
#   new node or relationship   source, added_at, original_text
#   other name of a node       aliases_source, aliases_added_at, aliases_original_text


def write_fact(fact, original_text):
    """Write one fact. check_fact() must have approved it first."""
    stamp = {
        "added_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "original_text": original_text,
    }
    for entity in get_entities(fact):
        if entity.label in CAN_BE_CREATED:
            create_node_if_missing(entity, stamp)

    if fact.type == "alias":
        write_alias(fact, stamp)
    else:
        write_relation(fact, stamp)


def create_node_if_missing(entity, stamp):
    run_write(
        f"""
        MERGE {node(entity, 'n')}
        ON CREATE SET n.search_text = n.name, n.source = 'user',
                      n.added_at = $added_at, n.original_text = $original_text
        """,
        **key(entity, "n"),
        **stamp,
    )


def write_alias(fact, stamp):
    # user_aliases remembers which other names came from the chat, so they can be removed.
    # Adding the alias to search_text is what makes it searchable.
    run_write(
        f"""
        MATCH {node(fact.entity, 'n')}
        WHERE NOT $alias IN coalesce(n.aliases, [])
        SET n.aliases = coalesce(n.aliases, []) + $alias,
            n.user_aliases = coalesce(n.user_aliases, []) + $alias,
            n.search_text = n.search_text + ' ' + $alias,
            n.aliases_source = 'user',
            n.aliases_added_at = $added_at,
            n.aliases_original_text = $original_text
        """,
        alias=fact.alias,
        **key(fact.entity, "n"),
        **stamp,
    )


def write_relation(fact, stamp):
    params = {**key(fact.subject, "a"), **key(fact.object, "b"), **stamp}

    # A user has at most one profession, so a new one replaces the old one.
    if fact.relation == "WORKS_AS":
        run_write(f"MATCH {node(fact.subject, 'a')}-[old:WORKS_AS]->() DELETE old", **params)

    run_write(
        f"""
        MATCH {node(fact.subject, 'a')}
        MATCH {node(fact.object, 'b')}
        MERGE (a)-[r:{fact.relation}]->(b)
        ON CREATE SET r.source = 'user', r.added_at = $added_at, r.original_text = $original_text
        """,
        **params,
    )

    # A health issue reported now is a current one
    if fact.relation == "HAS_HEALTH_ISSUE":
        run_write(
            f"MATCH {node(fact.subject, 'a')}-[r:HAS_HEALTH_ISSUE]->{node(fact.object, 'b')} "
            "SET r.status = 'active'",
            **params,
        )
