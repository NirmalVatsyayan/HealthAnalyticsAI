"""
The graph explorer: pick users with filters, and draw them with what they are connected to.

You choose what to draw around each user (city, profession, health issues, ...). Each choice
adds one COLLECT { MATCH p = ... RETURN p } to the query: a list of the user's paths of that
kind. One row per user keeps the query small, even when a user has many health issues.

No LLM is involved. Mobile numbers are hidden in the result (see privacy.py, used by db.py).
"""

from typing import Literal

from pydantic import BaseModel

from backend.db import run_read_graph
from backend.filters import Filters, count_users, where_clause

Show = Literal["city", "language", "profession", "health_issues", "health_groups", "goals", "referrals"]

# What can be drawn around a user, as the pattern of its paths
PATTERNS = {
    "city": "(u)-[:LIVES_IN]->(:City)-[:IN_STATE]->(:State)",
    "language": "(u)-[:PREFERS_LANGUAGE]->(:Language)",
    "profession": "(u)-[:WORKS_AS]->(:Profession)",
    "health_issues": "(u)-[:HAS_HEALTH_ISSUE {status: 'active'}]->(:HealthIssue)",
    "health_groups": "(u)-[:HAS_HEALTH_ISSUE {status: 'active'}]->(:HealthIssue)-[:IN_GROUP]->(:HealthGroup)",
    "goals": "(u)-[:HAS_GOAL]->(:Goal)",
    # only referrals between the users that are drawn
    "referrals": "(u)-[:REFERRED]->(other:User) WHERE other IN users",
}

MAX_USERS = 150


class ExploreRequest(BaseModel):
    filters: Filters = Filters()
    show: list[Show] = ["city", "health_issues"]
    limit: int = 50  # how many users to draw


def explore(request):
    """Returns the graph to draw, the number of matching users, and the query."""
    where, params = where_clause(request.filters)
    limit = max(1, min(request.limit, MAX_USERS))

    collects = ",\n       ".join(
        f"COLLECT {{ MATCH p = {PATTERNS[name]} RETURN p }} AS {name}" for name in request.show
    )
    cypher = (
        f"MATCH (u:User)\n{where}\n"
        "WITH u ORDER BY u.user_id LIMIT $limit\n"
        "WITH collect(u) AS users\n"  # all drawn users, so referrals can stay among them
        "UNWIND users AS u\n"
        "RETURN u" + (f",\n       {collects}" if collects else "")
    )

    graph = run_read_graph(cypher, limit=limit, **params)
    return {
        **graph,
        "matching_users": count_users(request.filters)["users"],
        "drawn_users": sum(1 for node in graph["nodes"] if "User" in node["labels"]),
        "cypher": cypher,
    }
