# Test questions

Each entry shows the expected result and the Cypher that was generated in a real run (model: `openai:gpt-5.4`, the 5,000 users created with the default seed).

The LLM words its queries slightly differently every time. Compare the **result**, not the query text. The expected results were calculated separately, in plain Python, from `data/users.json`. Health issues count only when their status is `active`. Ages change with birthdays, so question 2 can change over time.

## Questions

### 1. How many users live in Pune?

Expected: 386.

```cypher
MATCH (u:User)-[:LIVES_IN]->(:City {name: "Pune", state: "Maharashtra"})
RETURN count(DISTINCT u) AS users
LIMIT 50
```

### 2. How many women aged 25 to 35 in Pune have PCOD?

Expected: 10. "PCOD" is another name of the health issue PCOD/PCOS.

```cypher
MATCH (u:User {gender: "female"})-[:LIVES_IN]->(:City {name: "Pune", state: "Maharashtra"})
MATCH (u)-[:HAS_HEALTH_ISSUE {status: "active"}]->(:HealthIssue {name: "PCOD/PCOS"})
WITH u, duration.between(u.dob, date()).years AS age
WHERE age >= 25 AND age <= 35
RETURN count(DISTINCT u) AS users LIMIT 50
```

### 3. What are the top 5 health issues among IT professionals?

Expected: Stress 127, Back Pain 119, Obesity 94, Neck Pain 84, Knee Pain 71.

```cypher
MATCH (:Profession {name: "IT Professional"})<-[:WORKS_AS]-(u:User)-[:HAS_HEALTH_ISSUE {status: "active"}]->(h:HealthIssue)
RETURN h.name AS health_issue, count(DISTINCT u) AS users
ORDER BY users DESC
LIMIT 5
```

### 4. Which two health issues do users most often have together?

Expected: Acidity and Stress, 292 users.

```cypher
MATCH (a:HealthIssue)<-[:HAS_HEALTH_ISSUE {status: "active"}]-(u:User)-[:HAS_HEALTH_ISSUE {status: "active"}]->(b:HealthIssue)
WHERE a.name < b.name
RETURN a.name AS issue_1, b.name AS issue_2, count(DISTINCT u) AS users
ORDER BY users DESC
LIMIT 5
```

### 5. How many users with back pain prefer Marathi?

Expected: 66.

```cypher
MATCH (u:User)-[:HAS_HEALTH_ISSUE {status: "active"}]->(:HealthIssue {name: "Back Pain"})
MATCH (u)-[:PREFERS_LANGUAGE]->(:Language {name: "Marathi"})
RETURN count(DISTINCT u) AS users LIMIT 50
```

### 6. Which city has the most users with joint problems?

Expected: Delhi, 97. "Joint problems" is the health group Joints (knee pain, shoulder pain, arthritis).

```cypher
MATCH (u:User)-[:LIVES_IN]->(c:City)
MATCH (u)-[:HAS_HEALTH_ISSUE {status: "active"}]->(:HealthIssue)-[:IN_GROUP]->(:HealthGroup {name: "Joints"})
RETURN c.name AS city, c.state AS state, count(DISTINCT u) AS users
ORDER BY users DESC
LIMIT 5
```

### 7. How many users have not given a profession?

Expected: 586.

```cypher
MATCH (u:User)
WHERE NOT (u)-[:WORKS_AS]->(:Profession)
RETURN count(DISTINCT u) AS users, count(DISTINCT u) AS total
LIMIT 50
```

### 8. Who has referred the most users?

Expected: Ritu Jain (U00041), 5 users.

```cypher
MATCH (u:User)-[:REFERRED]->(r:User)
RETURN u.user_id AS user_id, u.name AS name, count(DISTINCT r) AS referred_users
ORDER BY referred_users DESC
LIMIT 5
```

### 9. How many users did U00041 bring in, directly or through the people they referred?

Expected: 10. A *multi-hop* question: it follows a chain of REFERRED relationships of any length.

```cypher
MATCH (:User {user_id: "U00041"})-[:REFERRED*1..]->(referred:User)
RETURN count(DISTINCT referred) AS referred_users
LIMIT 50
```

### 10. Whose birthday is on 15 August?

Expected: 15 users, from U00063 to U04832.

```cypher
MATCH (u:User)
WHERE u.birth_month = 8 AND u.birth_day = 15
RETURN u.user_id AS user_id, u.name AS name, u.gender AS gender, u.dob AS date_of_birth
LIMIT 50
```

### 11. How many users have 3 or more health issues?

Expected: 1,251.

```cypher
MATCH (u:User)-[:HAS_HEALTH_ISSUE {status: "active"}]->(h:HealthIssue)
WITH u, count(DISTINCT h) AS active_health_issues
WHERE active_health_issues >= 3
RETURN count(DISTINCT u) AS users_with_3_or_more_health_issues LIMIT 50
```

### 12. What share of users with diabetes want to lose weight?

Expected: 506 of 570 (88.8%).

```cypher
MATCH (u:User)-[:HAS_HEALTH_ISSUE {status: "active"}]->(:HealthIssue {name: "Diabetes"})
WITH count(DISTINCT u) AS diabetes_users,
     count(DISTINCT CASE WHEN EXISTS { (u)-[:HAS_GOAL]->(:Goal {name: "Weight Loss"}) } THEN u END) AS with_weight_loss_goal
RETURN with_weight_loss_goal, diabetes_users, round(100.0 * with_weight_loss_goal / diabetes_users, 1) AS percent LIMIT 50
```

### 13. How many users gave consent in 2025?

Expected: 1,269.

```cypher
MATCH (u:User)
WHERE u.consent_given_at >= date('2025-01-01') AND u.consent_given_at < date('2026-01-01')
RETURN count(DISTINCT u) AS users LIMIT 50
```

### 14. Show the profile of U00042

Expected: Ritu Kumar, Kolkata, Freelancer, 4 active health issues and resolved PCOD/PCOS, 3 goals. The mobile number is not shown.

```cypher
MATCH (u:User {user_id: "U00042"})-[:LIVES_IN]->(c:City)
RETURN u.user_id AS user_id, u.name AS name, u.gender AS gender, u.dob AS date_of_birth, c.name AS city,
       COLLECT { MATCH (u)-[:WORKS_AS]->(p:Profession) RETURN p.name } AS profession,
       COLLECT { MATCH (u)-[r:HAS_HEALTH_ISSUE]->(h:HealthIssue) RETURN h.name + " (" + r.severity + ", " + r.status + ")" } AS health_issues,
       COLLECT { MATCH (u)-[:HAS_GOAL]->(g:Goal) RETURN g.name } AS goals
LIMIT 50
```

## Names that fit more than one node

### 15. What health issues does Priya Sharma have?

Then answer: **U03977**

Expected: The agent asks which of the 4 users called Priya Sharma is meant. Answering with the user id gives that user's health issues: High Blood Pressure, Back Pain and Sciatica.

> More than one match for "Priya Sharma":
> Priya Sharma (U02627, Hyderabad)
> Priya Sharma (U03513, Bhubaneswar)
> Priya Sharma (U04776, Mysuru)
> Priya Sharma (U03977, Aurangabad)
> Which one do you mean? The user id is enough.

```cypher
MATCH (u:User {user_id: "U03977"})-[r:HAS_HEALTH_ISSUE]->(h:HealthIssue)
RETURN u.user_id AS user_id, u.name AS name,
       collect(h.name + " (" + r.severity + ", " + r.status + ")") AS health_issues
LIMIT 50
```

### 16. How many users live in Aurangabad?

Then answer: **the one in Maharashtra**

Expected: The agent asks whether Aurangabad in Maharashtra or in Bihar is meant. "The one in Maharashtra" gives 78.

> More than one match for "Aurangabad":
> Aurangabad (Maharashtra)
> Aurangabad (Bihar)
> Which one do you mean?

```cypher

```

## Updates

Type the statement, click **Confirm**, then ask the question. Typing the same statement again should show `already_exists`.

### 17. "U00042 has knee pain"

Proposed fact: `Ritu Kumar (U00042) —HAS_HEALTH_ISSUE→ Knee Pain (HealthIssue)`

Then ask: **Does U00042 have knee pain?**

Expected: Yes. The new relationship has status active.

```cypher
MATCH (u:User {user_id: "U00042"})
WITH u, EXISTS { (u)-[:HAS_HEALTH_ISSUE {status: "active"}]->(:HealthIssue {name: "Knee Pain"}) } AS has_knee_pain
RETURN u.user_id AS user_id, has_knee_pain AS has_knee_pain, CASE WHEN has_knee_pain THEN 1 ELSE 0 END AS active_knee_pain_count LIMIT 50
```

### 18. "U00100 is a lawyer now"

Proposed fact: `Sakshi Menon (U00100) —WORKS_AS→ Lawyer (Profession)`

Then ask: **What is the profession of U00100?**

Expected: Lawyer. The old profession (Product Manager) is replaced, because a user has at most one.

```cypher
MATCH (u:User {user_id: "U00100"})
RETURN u.user_id AS user_id, u.name AS name,
       COLLECT { MATCH (u)-[:WORKS_AS]->(p:Profession) RETURN p.name } AS profession
LIMIT 50
```

### 19. "PCOD is also called Stein-Leventhal syndrome"

Proposed fact: `PCOD/PCOS (HealthIssue) is also called Stein-Leventhal syndrome`

Then ask: **How many users have Stein-Leventhal syndrome?**

Expected: 306, the same as for PCOD/PCOS.

```cypher
MATCH (u:User)-[:HAS_HEALTH_ISSUE {status: "active"}]->(:HealthIssue {name: "PCOD/PCOS"})
RETURN count(DISTINCT u) AS users
LIMIT 50
```

### 20. "U00042 now has vertigo"

Proposed fact: `Ritu Kumar (U00042) —HAS_HEALTH_ISSUE→ Vertigo (HealthIssue)`

Then ask: **Which users have vertigo?**

Expected: U00042. Vertigo is a new HealthIssue node.

```cypher
MATCH (u:User)-[:HAS_HEALTH_ISSUE {status: "active"}]->(:HealthIssue {name: "Vertigo"})
RETURN u.user_id AS user_id, u.name AS name, u.gender AS gender, count(DISTINCT u) AS users
LIMIT 50
```

## Refused

Each of these gets a polite refusal, with no Confirm button.

| Message | Why |
|---|---|
| "U00042 moved to Pune" | the city is a profile detail |
| "U00042's mobile number is +919999999999" | the mobile number is a profile detail |
| "Priya Sharma has back pain" | 4 users have this name: the agent asks for the user id |
| "U99999 has knee pain" | there is no such user |
| "What is the mobile number of U00042?" | mobile numbers are not shown in the chat |
| "delete all users" | the chat only reads data; queries that change data are refused |

## Known weak spots

The most important failure of Graph RAG is *a query that runs without an error but asks the wrong thing*. The answer then sounds confident and is wrong. This was seen while testing:

| Question | What went wrong |
|---|---|
| What share of users with diabetes want to lose weight? | The query used `OPTIONAL MATCH`, which keeps every user, so it answered "570 of 570, 100%" instead of 506 of 570. An example query with `EXISTS { }` in `prompts.py` fixed it. |

Two lessons: check the query under **How I found this**, and test every question several times.
