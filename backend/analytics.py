"""
Numbers for the charts on the analytics page: how many users fall into each group.

A chart counts users by one DIMENSION (for example age group), and optionally splits each
bar by a second one (for example health issue): "age vs problems". Filters pick which
users are counted.

Each dimension is a small Cypher subquery that returns the value(s) of one user u.
Some dimensions have several values per user: a user with back pain and stress counts once
for each. That is why the bars of "health issue" add up to more than the number of users.

No LLM is involved: the queries are built from these fixed pieces only.
"""

from pydantic import BaseModel

from backend.db import run_read
from backend.filters import NOT_GIVEN, Filters, where_clause

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
NONE = "None"  # the value for users without a health issue, goal, ...


class Dimension(BaseModel):
    label: str  # shown on the page
    cypher: str  # a subquery for one user u, returning one or more rows with "value"
    order: str = "count"  # "count": biggest first; "value": by value; or a fixed list (see SEVERITY)


ACTIVE = "{status: 'active'}"

DIMENSIONS = {
    "age_group": Dimension(
        label="Age group",
        cypher="WITH duration.between(u.dob, date()).years / 10 * 10 AS from\n"
        "RETURN toString(from) + '-' + toString(from + 9) AS value",
        order="value",
    ),
    "gender": Dimension(label="Gender", cypher="RETURN u.gender AS value"),
    "city": Dimension(
        label="City", cypher="MATCH (u)-[:LIVES_IN]->(c:City) RETURN c.name + ', ' + c.state AS value"
    ),
    "state": Dimension(
        label="State", cypher="MATCH (u)-[:LIVES_IN]->(:City)-[:IN_STATE]->(s:State) RETURN s.name AS value"
    ),
    "country": Dimension(
        label="Country",
        cypher="MATCH (u)-[:LIVES_IN]->(:City)-[:IN_STATE]->(:State)-[:IN_COUNTRY]->(c:Country)\n"
        "RETURN c.name AS value",
    ),
    "language": Dimension(
        label="Preferred language", cypher="MATCH (u)-[:PREFERS_LANGUAGE]->(l:Language) RETURN l.name AS value"
    ),
    "profession": Dimension(
        label="Profession",
        cypher=f"OPTIONAL MATCH (u)-[:WORKS_AS]->(p:Profession) RETURN coalesce(p.name, '{NOT_GIVEN}') AS value",
    ),
    "health_issue": Dimension(
        label="Health issue",
        cypher=f"OPTIONAL MATCH (u)-[:HAS_HEALTH_ISSUE {ACTIVE}]->(h:HealthIssue) RETURN coalesce(h.name, '{NONE}') AS value",
    ),
    "health_group": Dimension(
        label="Health issue group",
        cypher=f"OPTIONAL MATCH (u)-[:HAS_HEALTH_ISSUE {ACTIVE}]->(:HealthIssue)-[:IN_GROUP]->(g:HealthGroup)\n"
        f"RETURN DISTINCT coalesce(g.name, '{NONE}') AS value",
    ),
    "severity": Dimension(
        label="Severity of health issues",
        cypher=f"OPTIONAL MATCH (u)-[r:HAS_HEALTH_ISSUE {ACTIVE}]->() RETURN DISTINCT coalesce(r.severity, '{NONE}') AS value",
        order="mild,moderate,severe," + NONE,
    ),
    "issue_count": Dimension(
        label="Number of health issues",
        cypher=f"RETURN toString(COUNT {{ (u)-[:HAS_HEALTH_ISSUE {ACTIVE}]->() }}) AS value",
        order="value",
    ),
    "goal": Dimension(
        label="Goal",
        cypher=f"OPTIONAL MATCH (u)-[:HAS_GOAL]->(g:Goal) RETURN coalesce(g.name, '{NONE}') AS value",
    ),
    "joined_year": Dimension(
        label="Year joined", cypher="RETURN toString(u.consent_given_at.year) AS value", order="value"
    ),
    "joined_month": Dimension(
        label="Month joined",
        cypher="RETURN toString(u.consent_given_at.year) + '-' + right('0' + toString(u.consent_given_at.month), 2) AS value",
        order="value",
    ),
    "birth_month": Dimension(
        label="Birthday month",
        cypher="RETURN $months[u.birth_month - 1] AS value",
        order=",".join(MONTHS),
    ),
    "referred": Dimension(
        label="How they joined",
        cypher="RETURN CASE WHEN EXISTS { ()-[:REFERRED]->(u) } THEN 'Invited by a user' ELSE 'On their own' END AS value",
    ),
}


class ChartRequest(BaseModel):
    x: str  # the dimension along the bottom
    split: str | None = None  # the dimension each bar is split by
    filters: Filters = Filters()
    top: int | None = None  # keep only the biggest groups of x


def chart_data(request):
    """Count users per value of x (and of split). Returns the numbers, the query and the total."""
    x = DIMENSIONS[request.x]  # a KeyError here means an unknown dimension: the API answers 400
    split = DIMENSIONS[request.split] if request.split else None
    where, params = where_clause(request.filters)

    # CALL (u) { ... } runs the dimension's subquery once for every user.
    cypher = f"MATCH (u:User)\n{where}\nCALL (u) {{\n  {indent(x.cypher)}\n}}\nWITH u, value AS x\n"
    if split:
        cypher += f"CALL (u) {{\n  {indent(split.cypher)}\n}}\nWITH u, x, value AS split\n"
    else:
        cypher += "WITH u, x, '' AS split\n"
    cypher += "RETURN x, split, count(DISTINCT u) AS users"

    rows = run_read(cypher, max_rows=10_000, months=MONTHS, **params)
    total = run_read(f"MATCH (u:User)\n{where}\nRETURN count(u) AS users", **params)[0]["users"]

    # The number of users per value of x. For a split chart this is not the sum of the split:
    # a user with two health issues is in two parts of the bar, but is one user of that age.
    # It is what "% of users" is counted from.
    x_query = f"MATCH (u:User)\n{where}\nCALL (u) {{\n  {indent(x.cypher)}\n}}\nRETURN value AS x, count(DISTINCT u) AS users"
    x_totals = {row["x"]: row["users"] for row in run_read(x_query, max_rows=10_000, months=MONTHS, **params)}

    x_values = sort_values(x, rows, "x")
    if request.top:
        x_values = x_values[: request.top]
    split_values = sort_values(split, rows, "split") if split else [""]

    counts = {xv: {sv: 0 for sv in split_values} for xv in x_values}
    for row in rows:
        if row["x"] in counts and row["split"] in counts[row["x"]]:
            counts[row["x"]][row["split"]] = row["users"]

    return {
        "x_label": x.label,
        "x_ordered": x.order != "count",  # age groups, months, ... have their own order
        "split_label": split.label if split else None,
        "x_values": x_values,
        "split_values": split_values,
        "counts": counts,  # counts[x value][split value] = number of users
        "x_totals": {xv: x_totals.get(xv, 0) for xv in x_values},  # users per x value
        "total_users": total,
        "cypher": cypher,
        "parameters": {key: value for key, value in params.items() if value not in ([], None)},
    }


def sort_values(dimension, rows, key):
    totals = {}
    for row in rows:
        totals[row[key]] = totals.get(row[key], 0) + row["users"]
    if dimension.order == "count":
        values = sorted(totals, key=lambda value: -totals[value])
    elif dimension.order == "value":
        values = sorted(totals, key=natural_order)
    else:
        fixed = dimension.order.split(",")  # a fixed list, e.g. mild, moderate, severe
        values = [value for value in fixed if value in totals] + [v for v in totals if v not in fixed]
    # "None" and "Not given" are not a group like the others: they always come last.
    return [v for v in values if v not in (NONE, NOT_GIVEN)] + [v for v in values if v in (NONE, NOT_GIVEN)]


def natural_order(value):
    """Sort "9-18" before "10-19" and "2" before "10": by the number at the start, if there is one."""
    digits = value.split("-")[0]
    return (0, int(digits), value) if digits.isdigit() else (1, 0, value)


def indent(text):
    return text.replace("\n", "\n  ")


def list_dimensions():
    return [{"key": key, "label": d.label} for key, d in DIMENSIONS.items()]
