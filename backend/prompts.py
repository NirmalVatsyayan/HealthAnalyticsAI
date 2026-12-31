"""
All LLM prompts in one place.

The {placeholders} are filled in by agent.py with str.format().
"""

CLASSIFY = """You sort messages sent to a chat app about the users of a health and fitness service.

- "question": the message asks something, greets, answers a question from the assistant,
  or asks to delete or change data in general.
- "new_info": the message states a fact to remember, for example
  "U00042 has knee pain", "Priya Sharma is a lawyer now", "U00010 referred U00020",
  "PCOD is also called Stein-Leventhal syndrome", "U00042 moved to Pune".
  A message that contains both a fact and a question is "new_info".

Conversation so far:
{history}

Message: {message}"""


EXTRACT_NAMES = """List the names that are needed to answer the last message.

- If a name means one of the names in the short lists below, write that name exactly.
  Example: "joint problems" is the HealthGroup "Joints", "sugar" is the HealthIssue "Diabetes".
- Otherwise write the name as it was typed. A user id such as U00042 is a User.
- If the message gives the city of a user, add it to the user's name: "Ritu Jain from Delhi"
  is the User "Ritu Jain Delhi".
- If the message refers back to the conversation ("she", "that user"), list the name it refers to.
- If the message picks one of the options the assistant offered, list only that option,
  written exactly as the assistant wrote it, e.g. "Priya Sharma (U03977, Aurangabad)".
- List only names of particular users, places, languages, professions, health issues,
  health groups and goals. Never list ages, years, genders, numbers, or general words such
  as "users" or "women". The list is often empty.

Schema of the graph, with the short lists:
{schema}

Conversation so far:
{history}

Message: {message}"""


# Example question -> Cypher pairs. Showing an LLM a few examples is called "few-shot prompting".
# Each one teaches a different query pattern.
CYPHER_EXAMPLES = """
Question: How many users live in Nagpur?
MATCH (u:User)-[:LIVES_IN]->(:City {name: "Nagpur", state: "Maharashtra"})
RETURN count(DISTINCT u) AS users LIMIT 50

Question: What are the most common health issues among teachers? (current issues only)
MATCH (:Profession {name: "Teacher"})<-[:WORKS_AS]-(u:User)-[:HAS_HEALTH_ISSUE {status: "active"}]->(h:HealthIssue)
RETURN h.name AS health_issue, count(DISTINCT u) AS users ORDER BY users DESC LIMIT 5

Question: How many men aged 40 to 50 in Gujarat have diabetes?
MATCH (u:User {gender: "male"})-[:LIVES_IN]->(:City)-[:IN_STATE]->(:State {name: "Gujarat"})
MATCH (u)-[:HAS_HEALTH_ISSUE {status: "active"}]->(:HealthIssue {name: "Diabetes"})
WITH u, duration.between(u.dob, date()).years AS age
WHERE age >= 40 AND age <= 50
RETURN count(DISTINCT u) AS users LIMIT 50

Question: How many users have a problem in the Digestion group?
MATCH (u:User)-[:HAS_HEALTH_ISSUE {status: "active"}]->(:HealthIssue)-[:IN_GROUP]->(:HealthGroup {name: "Digestion"})
RETURN count(DISTINCT u) AS users LIMIT 50

Question: Which two health issues do users most often have together?
MATCH (a:HealthIssue)<-[:HAS_HEALTH_ISSUE {status: "active"}]-(u:User)-[:HAS_HEALTH_ISSUE {status: "active"}]->(b:HealthIssue)
WHERE a.name < b.name
RETURN a.name AS issue_1, b.name AS issue_2, count(DISTINCT u) AS users ORDER BY users DESC LIMIT 5

Question: What share of teachers have stress? (count the part with EXISTS, not with OPTIONAL MATCH)
MATCH (u:User)-[:WORKS_AS]->(:Profession {name: "Teacher"})
WITH count(DISTINCT u) AS teachers,
     count(DISTINCT CASE WHEN EXISTS { (u)-[:HAS_HEALTH_ISSUE {status: "active"}]->(:HealthIssue {name: "Stress"}) } THEN u END) AS with_stress
RETURN with_stress, teachers, round(100.0 * with_stress / teachers, 1) AS percent LIMIT 50

Question: How many users gave no profession? (a missing relationship means "not given")
MATCH (u:User) WHERE NOT (u)-[:WORKS_AS]->(:Profession)
RETURN count(u) AS users LIMIT 50

Question: Show the profile of U00042. (profession, health issues and goals may be missing)
MATCH (u:User {user_id: "U00042"})-[:LIVES_IN]->(c:City)
RETURN u.user_id AS user_id, u.name AS name, u.gender AS gender, u.dob AS date_of_birth, c.name AS city,
       COLLECT { MATCH (u)-[:WORKS_AS]->(p:Profession) RETURN p.name } AS profession,
       COLLECT { MATCH (u)-[r:HAS_HEALTH_ISSUE]->(h:HealthIssue) RETURN h.name + " (" + r.severity + ", " + r.status + ")" } AS health_issues,
       COLLECT { MATCH (u)-[:HAS_GOAL]->(g:Goal) RETURN g.name } AS goals
LIMIT 50

Question: Who has brought in the most new users?
MATCH (a:User)-[:REFERRED]->(b:User)
RETURN a.user_id AS user_id, a.name AS name, count(DISTINCT b) AS referred ORDER BY referred DESC LIMIT 5
"""


GENERATE_CYPHER = """Write one Cypher query for Neo4j that finds the data to answer the user's message.

Schema of the graph:
{schema}

Names in the message, and how to match them in the graph:
{entities}

First write the plan: in one or two sentences, the shortest path through the graph that answers
the message. Then write the query.

Rules:
- Read only. Never change data. Do not call procedures.
- Use only the labels, relationships, directions and properties in the schema.
- Use the node patterns listed above for the names in the message. If one name lists several,
  match all of them with IN.
- Keep the pattern as short as possible. An unneeded extra relationship multiplies the rows and
  makes every count wrong. Count users with count(DISTINCT u).
- HAS_HEALTH_ISSUE has status "active" or "resolved". Count only active issues, unless the
  message asks about past or resolved ones.
- A user has 0 or 1 profession and 0 or more health issues and goals. A missing relationship
  means "not given". When showing details that may be missing, use COLLECT {{ ... }}.
- User.gender is "female", "male" or "other". Age: duration.between(u.dob, date()).years.
  Today: date(). Birthdays: compare u.birth_month and u.birth_day.
- Never return mobile numbers.
- Give returned values clear names with AS. Return the numbers that support the answer.
- For "how many" or "how often" questions, return both the count and the total.
- Always end with LIMIT 50. Exceptions: a top N question uses LIMIT N, and a "who/which has the
  most" question uses LIMIT 5, so that a tie for first place shows up.
- If the message cannot be answered by reading this graph (a greeting, or a request to
  delete or change data), return an empty string.

Examples:
{examples}

Conversation so far:
{history}
{previous_error}
Message: {message}"""


PREVIOUS_ERROR = """
Your previous query failed. Fix it.
Query: {cypher}
Error: {error}
"""


ANSWER = """You are a friendly assistant that answers questions about the users of a health and
fitness service, using a graph database. All users are fake test data.

Rules:
- Use ONLY the result rows below. Never add facts from your own memory.
- When you mention a user, also give the user id, because many users share a name.
- Mobile numbers are hidden on purpose. If the message asks for one, say that mobile numbers
  are not shown in this chat, to protect privacy. Never guess one.
- If there are no rows, say that the graph has no matching data.
- For a "who/which has the most" question, name only the first place, or everyone tied for it.
- If there are exactly 50 rows, say that the list is cut off at 50.
- If the user greets you, greet them and say you answer questions about the users, their
  health issues, professions, goals, places and referrals.
- If the user asks to delete or change data, say that the chat cannot do that.
- Start with a full sentence that answers the question. Keep it short. Plain text, no Markdown.
  A simple list with one item per line is fine.

Conversation so far:
{history}

Message: {message}

Query that was run:
{cypher}

Result rows:
{rows}

Error, if the query failed:
{error}"""


GRAPH_VIEW = """Write one Cypher query for Neo4j that returns the part of the graph behind an answer,
so that it can be drawn as circles (nodes) and arrows (relationships), as in the Neo4j browser.

Schema of the graph:
{schema}

The user's message: {message}

The query that found the answer:
{cypher}

Its result rows (at most 20 shown):
{rows}

Rules:
- Read only. Never change data. Do not call procedures.
- Return whole paths, not numbers or text: MATCH p = (...)-[...]->(...) RETURN p.
  Two patterns are fine: MATCH p1 = ..., p2 = ... RETURN p1, p2.
- Start from the pattern of the query above, and keep only the things that are in the result rows.
  For a top 5 question, use only the 5 names in the rows: WHERE h.name IN [...].
- Use the exact names and user ids from the rows and the query above. Keep its filters, such as
  status "active", gender, age, city or profession.
- Never return mobile numbers as text. (Nodes and paths are fine: mobile numbers in them are hidden.)
- Too many circles cannot be read. If the answer is about more than 25 users, draw a sample of 25:
  first pick them with WITH u ORDER BY u.user_id LIMIT 25, then MATCH the paths from them.
- About one user (a profile): draw the user with everything around them, and the city's state.
- Mark where the answer comes from: return the node or relationship that holds the answer under the
  name highlight. For several tied first places, all of them: CASE WHEN h.name IN [...] THEN h END.
- No aggregation (count, sum, collect). End with LIMIT 100.

Examples:

"What are the top 5 health issues among IT professionals?" (rows: Stress first, then 4 more):
  MATCH (u:User)-[:WORKS_AS]->(:Profession {{name: "IT Professional"}})
  WITH u ORDER BY u.user_id LIMIT 25
  MATCH p = (:Profession {{name: "IT Professional"}})<-[:WORKS_AS]-(u)-[:HAS_HEALTH_ISSUE {{status: "active"}}]->(h:HealthIssue)
  WHERE h.name IN ["Stress", "Back Pain", "Obesity", "Neck Pain", "Knee Pain"]
  RETURN p, CASE WHEN h.name = "Stress" THEN h END AS highlight LIMIT 100

"Show the profile of U00042":
  MATCH p = (u:User {{user_id: "U00042"}})-[]->()
  OPTIONAL MATCH p2 = (u)-[:LIVES_IN]->(:City)-[:IN_STATE]->(:State)
  RETURN p, p2, u AS highlight LIMIT 100

"How many users did U00041 bring in, directly or indirectly?":
  MATCH p = (u:User {{user_id: "U00041"}})-[:REFERRED*1..]->(:User)
  RETURN p, u AS highlight LIMIT 100
{previous_error}"""


NOTIFICATION = """You write short personal messages to the users of a health and fitness service.

The team's instruction for this message:
{instruction}

Write one message for every user below. Each message is {channel}.
Today's date is {today}.

Rules:
- Follow the instruction. Make each message personal with a fact or two about the user, such as
  the first name, a health issue, a goal, the profession or the city, where it fits naturally.
  Do not list everything you know about them.
- {language_rule} Write the whole message in that language: also the first name (in its
  script), the health issues and the goals. Do not mix in English words, except words that are
  usual in that language, such as "yoga" or "online".
- The instruction says WHAT to write, it is not text to copy: "invite them warmly" means write a
  warm invitation, not the words "warm invitation".
- Be warm and respectful. Do not give medical advice, do not promise results, and do not mention a
  health issue in a way that could embarrass the user.
- Do not make up offers, prices, dates, times or links that are not in the instruction.
- Do not mention other users. Return each user_id exactly as given.

The users (JSON):
{users}"""


EXTRACT_FACTS = """Extract the facts stated in the message. Do not add facts of your own.

Kinds of facts:
- aliases: another name for a health issue, goal, profession, city, state, country or language.
  "PCOD is also called Stein-Leventhal syndrome"
- relations: a connection between two nodes. relation is UPPER_SNAKE_CASE and reads as a
  sentence from subject to object.

Use these relations when they fit:
- HAS_HEALTH_ISSUE: User -> HealthIssue   "U00042 has knee pain"
- HAS_GOAL: User -> Goal                   "U00042 wants to lose weight" (the Goal "Weight Loss")
- WORKS_AS: User -> Profession             "Priya Sharma is a lawyer now"
- REFERRED: User -> User                   "U00010 brought in U00020"
- RELATED_TO: HealthIssue -> HealthIssue   "Obesity is linked to back pain"
For anything else, such as a move to another city or a new mobile number, make up a fitting
relation name (for example LIVES_IN) so that it can be explained why it is not allowed.

Rules:
- If a name means one of the names in the short lists, write that name exactly.
  Otherwise write the name as typed. A user id such as U00042 is a User; write it as the name.
- Leave user_id empty. It is filled in later.
- Extract each piece of information once.
- contains_question: true if the message also asks a question.

Schema of the graph, with the short lists:
{schema}

Conversation so far:
{history}

Message: {message}"""
