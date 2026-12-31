"""
Loads the fake users from data/users.json into Neo4j.

To load other data, give it the same fields as data/users.json.

    python -m ingest.load_users            load (or update) everything
    python -m ingest.load_users --reset    delete the whole graph first, then load

Two steps:
1. The fixed lists from reference_data.py: places, languages, professions, health issues, goals.
2. The users, 500 at a time, with links to the nodes from step 1, then the referrals.

Every write uses MERGE ("find it, or create it if it is missing"), so running the script
twice does not create duplicates.
"""

import argparse
import json

from backend.db import PROJECT_FOLDER, driver, run_write
from ingest import reference_data as ref

USERS_FILE = PROJECT_FOLDER / "data" / "users.json"
BATCH_SIZE = 500

# A uniqueness constraint means "no two nodes may share this value". It also makes MERGE fast.
# A city is unique only together with its state: there are two cities called Aurangabad.
# The full-text index powers the fuzzy name search.
SETUP_QUERIES = [
    "CREATE CONSTRAINT user_id IF NOT EXISTS FOR (n:User) REQUIRE n.user_id IS UNIQUE",
    "CREATE CONSTRAINT city_name IF NOT EXISTS FOR (n:City) REQUIRE (n.name, n.state) IS UNIQUE",
    "CREATE CONSTRAINT state_name IF NOT EXISTS FOR (n:State) REQUIRE n.name IS UNIQUE",
    "CREATE CONSTRAINT country_name IF NOT EXISTS FOR (n:Country) REQUIRE n.name IS UNIQUE",
    "CREATE CONSTRAINT language_name IF NOT EXISTS FOR (n:Language) REQUIRE n.name IS UNIQUE",
    "CREATE CONSTRAINT profession_name IF NOT EXISTS FOR (n:Profession) REQUIRE n.name IS UNIQUE",
    "CREATE CONSTRAINT issue_name IF NOT EXISTS FOR (n:HealthIssue) REQUIRE n.name IS UNIQUE",
    "CREATE CONSTRAINT group_name IF NOT EXISTS FOR (n:HealthGroup) REQUIRE n.name IS UNIQUE",
    "CREATE CONSTRAINT goal_name IF NOT EXISTS FOR (n:Goal) REQUIRE n.name IS UNIQUE",
    "CREATE INDEX user_mobile IF NOT EXISTS FOR (n:User) ON (n.mobile)",
    "CREATE INDEX user_name IF NOT EXISTS FOR (n:User) ON (n.name)",
    "CREATE FULLTEXT INDEX entity_search IF NOT EXISTS "
    "FOR (n:User|City|State|Country|Language|Profession|HealthIssue|HealthGroup|Goal) "
    "ON EACH [n.search_text]",
]

PLACES_QUERY = """
UNWIND $rows AS row
MERGE (country:Country {name: row.country})
SET country.code = row.country_code
MERGE (state:State {name: row.state})
MERGE (state)-[:IN_COUNTRY]->(country)
MERGE (city:City {name: row.city, state: row.state})
MERGE (city)-[:IN_STATE]->(state)
"""

LANGUAGES_QUERY = """
UNWIND $rows AS row
MERGE (language:Language {name: row.name})
SET language.code = row.code
"""

# Professions and goals: a name plus other names (aliases)
NAMED_LIST_QUERY = """
UNWIND $rows AS row
MERGE (n:$($label) {name: row.name})
WITH n, row, coalesce(n.aliases, []) AS old
SET n.aliases = old + [alias IN row.aliases WHERE NOT alias IN old]
"""

HEALTH_ISSUES_QUERY = """
UNWIND $rows AS row
MERGE (issue:HealthIssue {name: row.name})
MERGE (group:HealthGroup {name: row.group})
MERGE (issue)-[:IN_GROUP]->(group)
WITH issue, row, coalesce(issue.aliases, []) AS old
SET issue.aliases = old + [alias IN row.aliases WHERE NOT alias IN old]
"""

RELATED_ISSUES_QUERY = """
UNWIND $rows AS row
MATCH (a:HealthIssue {name: row.a}), (b:HealthIssue {name: row.b})
MERGE (a)-[:RELATED_TO]->(b)
"""

# One query writes 500 users. FOREACH over a list of 0 or 1 items works as an "if".
USERS_QUERY = """
UNWIND $users AS row
MERGE (user:User {user_id: row.user_id})
SET user.name = row.name,
    user.mobile = row.mobile,
    user.gender = row.gender,
    user.dob = date(row.dob),
    user.birth_year = row.birth_year,
    user.birth_month = row.birth_month,
    user.birth_day = row.birth_day,
    user.locale = row.locale,
    user.consent_given_at = date(row.consent_given_at),
    user.search_text = row.name + ' ' + row.user_id + ' ' + row.city

MERGE (city:City {name: row.city, state: row.state})
MERGE (user)-[:LIVES_IN]->(city)
MERGE (language:Language {name: row.language})
MERGE (user)-[:PREFERS_LANGUAGE]->(language)

FOREACH (name IN CASE WHEN row.profession IS NULL THEN [] ELSE [row.profession] END |
    MERGE (profession:Profession {name: name})
    MERGE (user)-[works:WORKS_AS]->(profession)
    SET works.description = row.profession_other)

FOREACH (issue IN row.health_issues |
    MERGE (health_issue:HealthIssue {name: issue.name})
    MERGE (user)-[has:HAS_HEALTH_ISSUE]->(health_issue)
    SET has.severity = issue.severity,
        has.since_year = issue.since_year,
        has.status = issue.status)

FOREACH (name IN row.goals |
    MERGE (goal:Goal {name: name})
    MERGE (user)-[:HAS_GOAL]->(goal))
"""

REFERRALS_QUERY = """
UNWIND $rows AS row
MATCH (referrer:User {user_id: row.referred_by}), (user:User {user_id: row.user_id})
MERGE (referrer)-[:REFERRED]->(user)
"""

# search_text is what the fuzzy name search looks at:
#   a user:    name, user id and city      "Priya Sharma U03977 Aurangabad"
#   a city:    name and state              "Aurangabad Bihar"
#   the rest:  name and other names        "PCOD/PCOS PCOD PCOS Polycystic ovary syndrome"
# (A user's search_text is set in USERS_QUERY.) A null in Cypher makes ' ' + n.state null,
# so coalesce() turns a missing state into "".
SEARCH_TEXT_QUERY = """
MATCH (n:City|State|Country|Language|Profession|HealthIssue|HealthGroup|Goal)
SET n.search_text = reduce(text = n.name + coalesce(' ' + n.state, ''),
                           alias IN coalesce(n.aliases, []) | text + ' ' + alias)
"""


def load_reference_data():
    run_write(
        PLACES_QUERY,
        rows=[
            {"city": city, "state": state, "country": country, "country_code": ref.COUNTRIES[country][0]}
            for city, state, country, _ in ref.CITIES
        ],
    )
    run_write(LANGUAGES_QUERY, rows=[{"name": n, "code": c} for n, c in ref.LANGUAGES.items()])
    for label, items in [("Profession", ref.PROFESSIONS), ("Goal", ref.GOALS)]:
        run_write(NAMED_LIST_QUERY, label=label, rows=[{"name": n, "aliases": a} for n, a in items.items()])
    run_write(
        HEALTH_ISSUES_QUERY,
        rows=[{"name": n, "group": g, "aliases": a} for n, (g, a) in ref.HEALTH_ISSUES.items()],
    )
    run_write(RELATED_ISSUES_QUERY, rows=[{"a": a, "b": b} for a, b in ref.RELATED_HEALTH_ISSUES])


def load_users(users):
    for start in range(0, len(users), BATCH_SIZE):
        run_write(USERS_QUERY, users=users[start : start + BATCH_SIZE])
        print(f"Loaded {min(start + BATCH_SIZE, len(users))} of {len(users)} users")

    referrals = [u for u in users if u["referred_by"]]
    run_write(REFERRALS_QUERY, rows=referrals)


def reset():
    """Delete everything, in batches so a large graph does not run out of memory."""
    with driver.session() as session:
        session.run("MATCH (n) CALL (n) { DETACH DELETE n } IN TRANSACTIONS OF 1000 ROWS").consume()
    print("Deleted all nodes and relationships.")


def print_summary():
    queries = {
        "Nodes": "MATCH (n) RETURN labels(n)[0] AS type, count(*) AS count ORDER BY type",
        "Relationships": "MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS count ORDER BY type",
    }
    with driver.session() as session:
        for title, query in queries.items():
            rows = session.run(query).data()
            print(f"\n{title}: {sum(row['count'] for row in rows)}")
            for row in rows:
                print(f"  {row['type']:<18} {row['count']}")


def main():
    parser = argparse.ArgumentParser(description="Load the fake users into Neo4j")
    parser.add_argument("--reset", action="store_true", help="delete the whole graph first")
    args = parser.parse_args()

    if not USERS_FILE.exists():
        raise SystemExit(f"{USERS_FILE} not found. Run: python -m ingest.generate_users")

    if args.reset:
        reset()
    for query in SETUP_QUERIES:
        run_write(query)

    load_reference_data()
    load_users(json.loads(USERS_FILE.read_text()))
    run_write(SEARCH_TEXT_QUERY)
    print_summary()
    driver.close()


if __name__ == "__main__":
    main()
