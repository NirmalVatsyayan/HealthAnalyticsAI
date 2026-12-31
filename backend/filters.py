"""
Filters pick a group of users, for example "women aged 25 to 35 in Pune with back pain".

The analytics, notifications and graph explorer pages share one filter form. Here the
filters are turned into the WHERE part of a Cypher query, by our own code: no LLM is
involved, and every value is passed as a query parameter ($cities, $age_min, ...), so a
filter value can never change the query itself.

Health issues count only when their status is "active".
"""

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel

from backend.db import run_read

NOT_GIVEN = "Not given"  # the profession filter value for users without a profession


class Filters(BaseModel):
    """Every field is optional. An empty list means "no filter on this"."""

    user_ids: list[str] = []  # particular users, picked with the search box (see search_users)
    cities: list[str] = []  # written as "Pune, Maharashtra", because two cities are called Aurangabad
    states: list[str] = []
    countries: list[str] = []
    genders: list[str] = []
    age_min: int | None = None
    age_max: int | None = None
    languages: list[str] = []
    professions: list[str] = []  # NOT_GIVEN picks users without a profession
    health_issues: list[str] = []
    health_issue_match: Literal["any", "all"] = "any"  # any of the issues, or all of them
    health_groups: list[str] = []
    severities: list[str] = []  # mild, moderate, severe
    goals: list[str] = []
    joined_from: date | None = None  # the day the user gave consent
    joined_to: date | None = None


def where_clause(filters):
    """Returns ("WHERE ... AND ...", parameters) for a query that has a (u:User). Empty without filters."""
    conditions, params = [], {}

    def add(condition, **values):
        conditions.append(condition)
        params.update(values)

    f = filters
    if f.user_ids:
        add("u.user_id IN $user_ids", user_ids=f.user_ids)
    if f.cities:
        add("EXISTS { (u)-[:LIVES_IN]->(c:City) WHERE c.name + ', ' + c.state IN $cities }", cities=f.cities)
    if f.states:
        add("EXISTS { (u)-[:LIVES_IN]->(:City)-[:IN_STATE]->(s:State) WHERE s.name IN $states }", states=f.states)
    if f.countries:
        add(
            "EXISTS { (u)-[:LIVES_IN]->(:City)-[:IN_STATE]->(:State)-[:IN_COUNTRY]->(c:Country) "
            "WHERE c.name IN $countries }",
            countries=f.countries,
        )
    if f.genders:
        add("u.gender IN $genders", genders=f.genders)
    if f.age_min is not None:
        add("duration.between(u.dob, date()).years >= $age_min", age_min=f.age_min)
    if f.age_max is not None:
        add("duration.between(u.dob, date()).years <= $age_max", age_max=f.age_max)
    if f.languages:
        add("EXISTS { (u)-[:PREFERS_LANGUAGE]->(l:Language) WHERE l.name IN $languages }", languages=f.languages)
    if f.professions:
        add(
            "(EXISTS { (u)-[:WORKS_AS]->(p:Profession) WHERE p.name IN $professions } "
            "OR ($not_given IN $professions AND NOT EXISTS { (u)-[:WORKS_AS]->() }))",
            professions=f.professions,
            not_given=NOT_GIVEN,
        )

    # The severity filter goes with the health issues: "Back Pain, severe" means severe back pain.
    severity = "AND (size($severities) = 0 OR r.severity IN $severities)"
    params["severities"] = f.severities
    if f.health_issues and f.health_issue_match == "all":
        add(
            "all(issue IN $health_issues WHERE EXISTS { "
            f"(u)-[r:HAS_HEALTH_ISSUE]->(h:HealthIssue) WHERE r.status = 'active' AND h.name = issue {severity} }})",
            health_issues=f.health_issues,
        )
    elif f.health_issues:
        add(
            "EXISTS { (u)-[r:HAS_HEALTH_ISSUE]->(h:HealthIssue) "
            f"WHERE r.status = 'active' AND h.name IN $health_issues {severity} }}",
            health_issues=f.health_issues,
        )
    elif f.severities:
        add("EXISTS { (u)-[r:HAS_HEALTH_ISSUE]->() WHERE r.status = 'active' AND r.severity IN $severities }")
    if f.health_groups:
        add(
            "EXISTS { (u)-[r:HAS_HEALTH_ISSUE]->(:HealthIssue)-[:IN_GROUP]->(g:HealthGroup) "
            "WHERE r.status = 'active' AND g.name IN $health_groups }",
            health_groups=f.health_groups,
        )

    if f.goals:
        add("EXISTS { (u)-[:HAS_GOAL]->(g:Goal) WHERE g.name IN $goals }", goals=f.goals)
    if f.joined_from:
        add("u.consent_given_at >= $joined_from", joined_from=f.joined_from)
    if f.joined_to:
        add("u.consent_given_at <= $joined_to", joined_to=f.joined_to)

    if not conditions:
        return "", params
    return "WHERE " + "\n  AND ".join(conditions), params


def count_users(filters):
    """How many users match, and the query that counted them (shown on the page)."""
    where, params = where_clause(filters)
    cypher = f"MATCH (u:User)\n{where}\nRETURN count(u) AS users"
    return {"users": run_read(cypher, **params)[0]["users"], "cypher": cypher}


# Finds users by a part of the name, the start of the user id, or the end of the mobile number.
# The mobile number itself is never returned: to find a user by it, you must already know it.
SEARCH_USERS_QUERY = """
MATCH (u:User)
WHERE toLower(u.name) CONTAINS toLower($text)
   OR u.user_id STARTS WITH toUpper($text)
   OR (size($digits) >= 8 AND u.mobile ENDS WITH $digits)
MATCH (u)-[:LIVES_IN]->(c:City)
RETURN u.user_id AS user_id, u.name AS name, c.name AS city
ORDER BY u.user_id = toUpper($text) DESC, u.name, u.user_id
LIMIT 20
"""


def search_users(text):
    """Users for the search box of the "User" filter. At most 20."""
    text = text.strip()
    if len(text) < 2:
        return []
    digits = re.sub(r"\D", "", text)  # "+91 93505 37559" -> "919350537559"
    if len(digits) > 10:
        digits = digits[-10:]  # the number without the country code
    return run_read(SEARCH_USERS_QUERY, text=text, digits=digits)


def get_options():
    """Everything the filter form can offer, read from the graph."""

    def names(label):
        return [row["name"] for row in run_read(f"MATCH (n:{label}) RETURN n.name AS name ORDER BY name", max_rows=1000)]

    cities = run_read(
        "MATCH (c:City) RETURN c.name + ', ' + c.state AS name ORDER BY name", max_rows=1000
    )  # fmt: skip
    return {
        "cities": [row["name"] for row in cities],
        "states": names("State"),
        "countries": names("Country"),
        "genders": ["female", "male", "other"],
        "languages": names("Language"),
        "professions": names("Profession") + [NOT_GIVEN],
        "health_issues": names("HealthIssue"),
        "health_groups": names("HealthGroup"),
        "severities": ["mild", "moderate", "severe"],
        "goals": names("Goal"),
    }
