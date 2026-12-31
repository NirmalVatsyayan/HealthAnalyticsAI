# HealthAnalyticsAI: Graph RAG with LangGraph

An app about the users of a health and fitness service: their cities, languages, professions, health issues, goals and referrals. It has four pages:

| Page | What it does |
|---|---|
| **Chat** | Answers questions in plain English ("Which city has the most users with joint problems?"). It can also add new facts, such as "U00042 has knee pain", but saves them only after you click **Confirm**. |
| **Dashboards** | Charts such as *age vs health issues* or *age vs profession*, for any group of users, in as many dashboards as you like (Overview, Users, Engagement...). |
| **Notifications** | Pick users with filters and write one instruction in English. The LLM writes a personal message for each user, in their preferred language. |
| **Graph explorer** | Pick users with filters (a city, an age, a health issue...) and see them drawn as a graph, with what they are connected to. |

The pages follow the design of habuild.in: the fonts Inter and Hind (Hind for Devanagari and other Indian scripts), pill-shaped buttons with a blue-to-green gradient, navy headings and soft mint backgrounds. All colours are defined once, at the top of [frontend/style.css](frontend/style.css).

**All users are fake.** A script invents 5,000 realistic users. No real person's data is used anywhere, and mobile numbers are hidden on every page (see [Privacy](#privacy)).

The chat page:
- The sidebar keeps your conversations in the browser.
- **Sample questions** opens example questions to click.
- **Type @ to pick a name** from the graph: a health issue, health group, profession, goal, language, city, state, country or user. Pick it with the arrow keys and Enter, or with the mouse. The message then says "@Diabetes", a chip above the box shows what was picked, and the exact node is sent with the question (see `find_mention` in [backend/entities.py](backend/entities.py)). So the agent never has to guess: "@Priya Sharma (U03977)" is one particular user, not one of four with that name. Names typed without @ are still found by the fuzzy search.
- While the agent works, the page shows each step as it happens.
- Under every answer, **Steps** lists the steps again with their times, **How I found this** shows the database query and the rows it returned, and **Show the graph** draws the users, health issues and places behind the answer.

**Contents:** [Setup on your own computer](#setup-on-your-own-computer) · [The graph](#the-graph) · [Queries to try](#queries-to-try) · [Sample questions](#sample-questions-with-cypher-and-answers) · [Filters](#filters-picking-a-group-of-users) · [Dashboards](#dashboards-charts) · [Notifications](#notifications-a-personal-message-for-every-user) · [Graph explorer](#graph-explorer) · [How the agent works](#how-the-agent-works) · [Privacy](#privacy) · [Troubleshooting](#troubleshooting) · [Files](#files)

## Key terms

| Term | Meaning |
|---|---|
| **Graph database** | Stores *nodes* (things, such as a user or a city) and *relationships* (connections, such as `LIVES_IN`). Neo4j is the one used here. |
| **Label** | The kind of a node: `User`, `City`, `HealthIssue`, ... |
| **Property** | A value stored on a node or relationship, such as a user's `dob` (date of birth). |
| **Cypher** | The query language of Neo4j. It draws the pattern to look for: `(u:User)-[:LIVES_IN]->(c:City)`. |
| **RAG** | Retrieval-Augmented Generation: look up data first (*retrieval*), then let the LLM write an answer from it (*generation*). |
| **Graph RAG** | RAG where the data comes from a graph database. |
| **LangGraph** | A library for building an LLM app as a flowchart of small steps. |
| **Structured output** | Making the LLM fill in a fixed form (a Pydantic model) instead of replying with free text. |

## Setup on your own computer

These steps set up the app from nothing on a Mac, Windows or Linux computer. It takes about 15 minutes. Every command after step 1 is run in a terminal, in the `HealthAnalyticsAI` folder.

**Short version**, if you have done this before (Mac with Homebrew):

```bash
brew install neo4j
neo4j-admin dbms set-initial-password '<choose-a-password>'
neo4j start

git clone https://github.com/<your-account>/HealthAnalyticsAI.git
cd HealthAnalyticsAI
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env           # then fill in your password and API key
python -m ingest.generate_users
python -m ingest.load_users
uvicorn backend.main:app --reload       # then open http://localhost:8000
```

### What you need

| What | Version | Why |
|---|---|---|
| **Python** | 3.11 or newer | Runs the app. Check with `python3 --version` (on Windows: `python --version`). Get it from [python.org](https://www.python.org/downloads/) or with `brew install python@3.12`. |
| **Neo4j** | 2025.06 or newer (tested with 2026.11) | The graph database. The app's queries use *Cypher 25*, the newer version of Neo4j's query language, which older Neo4j versions do not understand. Step 2 shows three ways to install it. |
| **An LLM API key** | OpenAI or Anthropic | The chat and the notifications ask an LLM. The app does not start without a key. |
| **Git** | any | To download the code. You can also copy the folder by hand. |
| **A web browser with internet** | any recent one | The pages load two drawing libraries from the internet: Chart.js for the charts and vis-network for the graphs. |

Neo4j needs about 1 GB of memory and 500 MB of disk space. Nothing else is installed globally: the Python packages go into a folder inside the project.

### 1. Get the code

```bash
git clone https://github.com/<your-account>/HealthAnalyticsAI.git
cd HealthAnalyticsAI
```

Stay in this folder for all the other steps. (If you copied the folder instead, open a terminal in it.)

### 2. Install and start Neo4j

Pick one of the three options. Write down the password you choose: step 4 needs it. Neo4j wants a password of **at least 8 characters**.

**Option A: Mac, with [Homebrew](https://brew.sh).** Homebrew also installs Java, which Neo4j needs.

```bash
brew install neo4j
neo4j-admin dbms set-initial-password '<choose-a-password>'   # works only before the first start
neo4j start
```

`neo4j stop` stops it. `brew services start neo4j` instead of `neo4j start` starts it every time you log in.

**Option B: Docker, on any computer.** Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) first, then run:

```bash
docker run -d --name healthanalytics-neo4j \
  -p 7474:7474 -p 7687:7687 \
  -e NEO4J_AUTH=neo4j/<choose-a-password> \
  -v healthanalytics-neo4j-data:/data \
  neo4j:2026.11
```

On Windows PowerShell, write it on one line without the `\`. The data is kept in a Docker volume called `healthanalytics-neo4j-data`, so it survives a restart. Later, use `docker stop healthanalytics-neo4j` and `docker start healthanalytics-neo4j`.

**Option C: Neo4j Desktop, on Windows, Linux or Mac.** Install [Neo4j Desktop](https://neo4j.com/download/), create a local instance with version 2025.06 or newer, set its password, and click **Start**.

**Check that it runs.** Open the Neo4j Browser at http://localhost:7474 and log in with the user `neo4j` and your password. Then run this query:

```cypher
SHOW DATABASES YIELD name, defaultLanguage
```

The row for `neo4j` should say `CYPHER 25`. If it says `CYPHER 5` (a database first created with an older Neo4j), switch it once:

```cypher
ALTER DATABASE neo4j SET DEFAULT LANGUAGE CYPHER 25
```

### 3. Install the Python packages

The packages go into a *virtual environment*: a folder called `.venv` inside the project, so they do not mix with other Python projects on your computer.

```bash
python3 -m venv .venv          # Windows: python -m venv .venv
```

Then *activate* it, which tells the terminal to use that folder:

| System | Command |
|---|---|
| Mac or Linux | `source .venv/bin/activate` |
| Windows PowerShell | `.venv\Scripts\Activate.ps1` |
| Windows Command Prompt | `.venv\Scripts\activate.bat` |

The prompt now starts with `(.venv)`. Install the packages:

```bash
pip install -r requirements.txt
```

Activate the environment again in every new terminal window before running the app.

### 4. Add your settings

Copy the example settings file to `.env`:

```bash
cp .env.example .env           # Windows: copy .env.example .env
```

Open `.env` in a text editor and fill in your own values. The file must be called exactly `.env`, with the dot and without `.txt` at the end. It looks like this:

```
NEO4J_URI=bolt://localhost:7687
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=<the-password-from-step-2>

# The LLM, written as provider:model.
# A small model such as openai:gpt-5.4-mini is cheaper and faster, but writes wrong queries more often.
LLM_MODEL=openai:gpt-5.4

# The API key of that provider
OPENAI_API_KEY=<your-key>

# Optional: the LLM that writes the notifications (default: openai:gpt-5.4-mini, small and cheap)
# NOTIFICATION_MODEL=openai:gpt-5.4-mini
```

**Only an Anthropic key?** Use these lines instead of the OpenAI ones. Set the notification model too, because its default is an OpenAI model:

```
LLM_MODEL=anthropic:claude-sonnet-5-6
ANTHROPIC_API_KEY=<your-key>
NOTIFICATION_MODEL=anthropic:claude-haiku-5-5
```

`.env` is listed in `.gitignore`, so it is never committed. Keep your keys only in this file. `.env.example` is committed, so it holds only placeholders, never real keys. A shared `.env` in a parent folder is read too; if both files set a value, the one in `HealthAnalyticsAI` wins.

### 5. Create the fake users and load them into Neo4j

```bash
python -m ingest.generate_users
python -m ingest.load_users
```

The first command writes 5,000 fake users to `data/users.json`. The second loads them into Neo4j in about 10 seconds and ends with a summary: **5,118 nodes** and **32,830 relationships**.

- `python -m ingest.generate_users --count 200` makes fewer users.
- The same command always makes the same users, so everyone gets the same answers. `--seed 7` gives a different set.
- Running `load_users` again does not create duplicates. `--reset` deletes the **whole graph** first, including facts added through the chat.

To look at the data yourself, open the Neo4j Browser at http://localhost:7474 and try the queries in [Queries to try](#queries-to-try).

### 6. Start the app

```bash
uvicorn backend.main:app --reload
```

Open http://localhost:8000. The bar at the top switches between the four modes: Chat, Dashboards, Notifications and Graph explorer. The sidebar on the left belongs to the chosen mode: conversations, dashboards or campaigns, each with a small **+** to add one. Press Ctrl+C in the terminal to stop the app.

The frontend needs no command or build step of its own. It is plain HTML, CSS and JavaScript, and FastAPI sends those files to the browser. `--reload` restarts the server when a Python file changes; after a change to a page, reload it in the browser.

To chat in the terminal instead, run `python -m backend.cli`.

### 7. Check that everything works

| Check | Expected |
|---|---|
| http://localhost:8000/health | `{"status":"ok"}`, so the app can reach Neo4j |
| **Chat**: ask "How many users live in Pune?" | 386 (with the default 5,000 users) |
| **Dashboards** | An **Overview** dashboard with example charts, made the first time you open it |
| **Graph explorer**: pick a city, then **Draw the graph** | A picture of users and their health issues, goals and places |
| http://localhost:8000/docs | The list of API requests, which you can try out |

[eval/questions.md](eval/questions.md) has more questions with their expected answers.

### First things to try

1. **Chat:** click **Sample questions** and pick one. Then type your own, such as *Which cities have the most users with @dia*, and pick **Diabetes** from the list that opens. Under the answer, **How I found this** shows the query that was run.
2. **Dashboards:** open **Overview**, click **+ Add chart**, set **Count by** to *Age group* and **Split by** to *Health issue*, and click **Add to dashboard**. The **+** next to *Dashboards* in the sidebar makes a new dashboard.
3. **Graph explorer:** pick a city and a health issue in the filters, then click **Draw the graph**. Hover over a circle or an arrow to see its details.
4. **Notifications:** click **+** next to *Campaigns*, pick a small group (such as one city and one health issue), write an instruction such as *Invite them to tomorrow's 6 am yoga class*, and click **Preview 5 messages** before **Write messages for all matching users**. Nothing is sent: the messages are only shown.

Each mode has its own section further down: [Filters](#filters-picking-a-group-of-users), [Dashboards](#dashboards-charts), [Notifications](#notifications-a-personal-message-for-every-user), [Graph explorer](#graph-explorer).

### Starting it again later

1. Start Neo4j: `neo4j start`, `docker start healthanalytics-neo4j`, or **Start** in Neo4j Desktop.
2. In the `HealthAnalyticsAI` folder, activate the environment (step 3).
3. Run `uvicorn backend.main:app --reload`.

The users stay in Neo4j, so steps 4 and 5 are needed only once.

### Starting over

| To remove | Do this |
|---|---|
| Facts added through the chat | `python -m ingest.load_users --reset` (reloads all users) |
| Saved dashboards and campaigns | Delete `data/dashboards.json` and `data/campaigns.json`. The Overview dashboard comes back on the next visit. |
| Chat conversations | They are stored in your browser. Delete them in the chat sidebar. |

### What it costs

Only the LLM calls cost money; Neo4j runs on your computer for free.
- **Chat:** a few LLM calls per question.
- **Notifications:** one call per 10 users, made with the small notification model. Up to 500 users per campaign.
- **Dashboards and graph explorer:** no LLM calls. The numbers come from the app's own queries.

## The graph

```
                (:Country)
                    ^ IN_COUNTRY
                (:State)
                    ^ IN_STATE
(:Language) <-- PREFERS_LANGUAGE -- (:User) -- LIVES_IN --> (:City)
                                   |  |  |
            WORKS_AS (0 or 1) <----+  |  +----> HAS_GOAL (0 or more) --> (:Goal)
                  |                   |
            (:Profession)             +--> HAS_HEALTH_ISSUE (0 or more) --> (:HealthIssue) -- IN_GROUP --> (:HealthGroup)
                                                                                 |
(:User) -- REFERRED --> (:User)                                       RELATED_TO (issues that often come together)
```

With 5,000 users, the graph has about 5,100 nodes and 33,000 relationships.

### What is stored where

| Data | Stored as | Why |
|---|---|---|
| user id, name, mobile, gender, locale | properties of the user | They belong to this one user. |
| date of birth | `dob` (a date), plus `birth_year`, `birth_month`, `birth_day` | The numbers make "born in March" or "birthday today" easy to ask. |
| age | not stored, worked out from `dob` when asked | A stored age would be wrong after the next birthday. |
| consent date | `consent_given_at` (a date) on the user | When the user agreed that their data may be used. |
| city, state, country | 3 linked nodes | "Everyone in Maharashtra" works without repeating the state on every user. |
| preferred language | a `Language` node | Groups users by language. |
| profession | a `Profession` node, **0 or 1** per user | A missing profession is simply a missing relationship. |
| health issues, goals | nodes, **0 or more** per user | The core of the graph. |
| severity, since when, still a problem? | properties of `HAS_HEALTH_ISSUE` | They describe "this user has this issue", not the user or the issue alone. |
| "Other" profession | `description` on `WORKS_AS`, e.g. "Doctor" | Keeps what the user typed. |
| other names, e.g. PCOD = PCOS | `aliases` on the node | Different words find the same node. |

**Why a user id?** A mobile number cannot identify a user: families share phones, and people change numbers. Names are not unique either. The 5,000 fake users share only 1,464 names: there are 4 users called Priya Sharma and 12 called Simran Kumar.

**Why does a city need its state?** There is an Aurangabad in Maharashtra and another in Bihar. A city is unique only together with its state.

### How the fake users are made

[ingest/generate_users.py](ingest/generate_users.py) picks values from the lists in [ingest/reference_data.py](ingest/reference_data.py). It follows simple rules, so that the answers make sense:
- only women get PCOD/PCOS or menopause symptoms, and only at a fitting age
- knee pain, arthritis, diabetes and high blood pressure are more common after 40
- people who sit at a desk all day have more back pain, neck pain and stress
- having one health issue makes a related one more likely: obesity with knee pain, stress with acidity
- goals fit the health issues: diabetes often comes with the goal "Weight Loss"
- about 1 user in 4 was invited by an earlier user, often from the same city

To load real data instead, give it the same fields as `data/users.json`.

## Queries to try

Open the Neo4j Browser at http://localhost:7474 and paste these. They only read, so nothing can break.

How to read Cypher: `( )` is a node, `-[ ]->` is a relationship, `MATCH` says what to look for, and `RETURN` says what to show.

**See the graph as a picture**

```cypher
// What kinds of nodes and relationships are there?
CALL db.schema.visualization();

// One user with everything around them
MATCH p = (u:User {user_id: "U00042"})-[]->() RETURN p;

// Health issues, their groups, and which ones come together
MATCH p = (:HealthIssue)-[:IN_GROUP|RELATED_TO]->() RETURN p;

// A referral chain: everyone U00041 brought in, directly or through others
MATCH p = (:User {user_id: "U00041"})-[:REFERRED*1..]->(:User) RETURN p;
```

**Get answers as a table**

```cypher
// How many users have each health issue (current ones only)?
MATCH (u:User)-[:HAS_HEALTH_ISSUE {status: "active"}]->(h:HealthIssue)
RETURN h.name AS health_issue, count(u) AS users ORDER BY users DESC;

// Users per state
MATCH (u:User)-[:LIVES_IN]->(:City)-[:IN_STATE]->(s:State)
RETURN s.name AS state, count(u) AS users ORDER BY users DESC;

// Age groups: 10-year steps
MATCH (u:User)
WITH duration.between(u.dob, date()).years / 10 * 10 AS age_from
RETURN age_from, age_from + 9 AS age_to, count(*) AS users ORDER BY age_from;

// Whose birthday is today?
MATCH (u:User) WHERE u.birth_month = date().month AND u.birth_day = date().day
RETURN u.user_id, u.name;

// Find a name even when it is misspelled (the fuzzy search that the app uses)
CALL db.index.fulltext.queryNodes("entity_search", "kne~ pain~") YIELD node, score
RETURN labels(node)[0] AS type, node.name AS name, score LIMIT 5;
```

## Sample questions with Cypher and answers

Type the question into the chat app, or paste the Cypher into the Neo4j Browser. Both give the same answer.

Each answer was checked in three ways: by running this Cypher, by calculating it separately in Python from `data/users.json`, and by asking the chat app. It applies to the 5,000 users created with the default seed. Health issues count only when their status is `active`.

**1. How many women aged 25 to 35 in Pune have PCOD?**

```cypher
MATCH (u:User {gender: "female"})-[:LIVES_IN]->(:City {name: "Pune", state: "Maharashtra"})
MATCH (u)-[:HAS_HEALTH_ISSUE {status: "active"}]->(:HealthIssue {name: "PCOD/PCOS"})
WITH u, duration.between(u.dob, date()).years AS age
WHERE age >= 25 AND age <= 35
RETURN count(DISTINCT u) AS users;
```

Answer: **10.** The ages are worked out on the day the query runs, so this number can change after a birthday.

**2. What are the top 5 health issues among IT professionals?**

```cypher
MATCH (:Profession {name: "IT Professional"})<-[:WORKS_AS]-(u:User)-[:HAS_HEALTH_ISSUE {status: "active"}]->(h:HealthIssue)
RETURN h.name AS health_issue, count(DISTINCT u) AS users
ORDER BY users DESC LIMIT 5;
```

Answer: **Stress 127, Back Pain 119, Obesity 94, Neck Pain 84, Knee Pain 71.**

**3. Which two health issues do users most often have together?**

```cypher
MATCH (a:HealthIssue)<-[:HAS_HEALTH_ISSUE {status: "active"}]-(u:User)-[:HAS_HEALTH_ISSUE {status: "active"}]->(b:HealthIssue)
WHERE a.name < b.name
RETURN a.name AS issue_1, b.name AS issue_2, count(DISTINCT u) AS users
ORDER BY users DESC LIMIT 3;
```

Answer: **Acidity and Stress, 292 users.** Next are Knee Pain with Obesity (261) and Obesity with Thyroid (259). `a.name < b.name` counts each pair once, not as both "A, B" and "B, A".

**4. Which city has the most users with joint problems?**

```cypher
MATCH (u:User)-[:HAS_HEALTH_ISSUE {status: "active"}]->(:HealthIssue)-[:IN_GROUP]->(:HealthGroup {name: "Joints"})
MATCH (u)-[:LIVES_IN]->(c:City)
RETURN c.name AS city, count(DISTINCT u) AS users
ORDER BY users DESC LIMIT 3;
```

Answer: **Delhi, 97.** Next are Mumbai (91) and Bengaluru (79). "Joints" is a group of three health issues, so one question covers all three.

**5. How many users with back pain prefer Marathi?**

```cypher
MATCH (:Language {name: "Marathi"})<-[:PREFERS_LANGUAGE]-(u:User)-[:HAS_HEALTH_ISSUE {status: "active"}]->(:HealthIssue {name: "Back Pain"})
RETURN count(DISTINCT u) AS users;
```

Answer: **66.**

**6. How many users have not given a profession?**

```cypher
MATCH (u:User) WHERE NOT (u)-[:WORKS_AS]->(:Profession)
RETURN count(u) AS users;
```

Answer: **586.** A missing relationship means "not given".

**7. What share of users with diabetes want to lose weight?**

```cypher
MATCH (u:User)-[:HAS_HEALTH_ISSUE {status: "active"}]->(:HealthIssue {name: "Diabetes"})
WITH count(DISTINCT u) AS with_diabetes,
     count(DISTINCT CASE WHEN EXISTS { (u)-[:HAS_GOAL]->(:Goal {name: "Weight Loss"}) } THEN u END) AS want_weight_loss
RETURN want_weight_loss, with_diabetes, round(100.0 * want_weight_loss / with_diabetes, 1) AS percent;
```

Answer: **506 of 570 (88.8%).** `EXISTS { }` checks for the goal without adding rows. An `OPTIONAL MATCH` here would keep every user and give 570 of 570, which is wrong.

**8. How many users did U00041 bring in, directly or through the people they referred?**

```cypher
MATCH (:User {user_id: "U00041"})-[:REFERRED*1..]->(u:User)
RETURN count(DISTINCT u) AS users;
```

Answer: **10.** U00041 (Ritu Jain) referred 5 users directly, more than anyone else, and those users referred 5 more. `*1..` means "one or more REFERRED steps".

More test questions are in [eval/questions.md](eval/questions.md).

## Filters: picking a group of users

The analytics, notifications and graph explorer pages share one filter form: user, city, state, country, gender, age, language, profession, health issue, health issue group, severity, goal and the date the user joined. Click a filter to open its list of choices; click anywhere else or press Escape to close it. The form shows straight away how many users match.

- **User** picks particular users, e.g. to send a message to one person. Type a name, a user id or a mobile number, and tick the users. The other filters still apply, so leave them empty to get exactly these users.
- **Select all** and **Clear** sit at the top of every list. With a search typed, they change only the choices the search shows: search "Pradesh" and click Select all to pick every city in Madhya Pradesh and Uttar Pradesh.
- Within one filter, choices are combined with **or**: City Pune or Mumbai.
- Between filters, they are combined with **and**: City Pune and Gender female.
- With several health issues, you choose: users with **any** of them, or with **all** of them.
- Severity goes with the health issues: "Back Pain" and "severe" means severe back pain.
- Health issues count only while they are active, not after they are resolved.
- The profession choice "Not given" picks users without a profession.

[backend/filters.py](backend/filters.py) turns the filters into the `WHERE` part of a Cypher query. Unlike in the chat, **no LLM is involved**: our own code builds the query, and every chosen value is passed as a parameter (`$cities`, `$age_min`), so no value can change the query itself. For example, "women aged 25 to 35 in Pune" becomes:

```cypher
MATCH (u:User)
WHERE EXISTS { (u)-[:LIVES_IN]->(c:City) WHERE c.name + ', ' + c.state IN $cities }
  AND u.gender IN $genders
  AND duration.between(u.dob, date()).years >= $age_min
  AND duration.between(u.dob, date()).years <= $age_max
RETURN count(u) AS users
```

`EXISTS { ... }` asks "does this user have such a connection?" without adding a row for each one.

## Dashboards: charts

A chart counts users. Choose:

| Setting | Example |
|---|---|
| **Count by** | Age group: one bar per age group |
| **Split by** (optional) | Health issue: each bar split by health issue. This gives *age vs health issues*. |
| **Chart** | bars, stacked bars, bars side by side, line, pie, heat map, table, or one number |
| **Which users** | the filters, e.g. only women in Maharashtra |
| **Only the biggest** | keep the 5, 10 or 20 biggest groups |
| **Show as %** | percentages instead of numbers of users |
| **Width on the dashboard** | half (1 of the 2 columns) or full (both). It starts as full for heat maps, tables and lines, and half for the rest. An empty half next to a full-width chart is filled by the next half-width chart. |

You can count by: age group, gender, city, state, country, preferred language, profession, health issue, health issue group, severity, number of health issues, goal, year joined, month joined, birthday month, and how they joined (invited or on their own). Any two make a chart: *age vs profession*, *profession vs goal*, *city vs severity*...

**Dashboards.** Charts are grouped in dashboards, such as Overview, Users or Engagement. They are listed in the sidebar; click one to open it. The small **+** at the top of the sidebar adds one: type its name and press Enter. **Rename** (or a double-click on the name) changes the name, and **Delete** removes the dashboard with its charts. **+ Add chart** opens the chart editor: the settings and filters on the left, a live preview on the right. There is no limit on dashboards or charts. The first one, **Overview**, is created with example charts.

Dashboards are saved in `data/dashboards.json`. They store only the settings, never the numbers: the numbers are counted again every time a dashboard opens, so they are always up to date. Under every chart, **Data and query** shows the numbers as a table and the Cypher query that counted them.

Things to know when reading the charts:
- **A user can be counted more than once.** A user with back pain and stress is in the Back Pain bar and the Stress bar. So the bars of "health issue" add up to more than the number of users.
- **"%" in stacked bars** is the share of the bar, so each bar adds up to 100%. In the other charts, "%" is the share of the users in that group: in *age vs health issue*, "Stress 15%" means 15% of the users of that age have stress. These do not add up to 100%, for the reason above.
- **"None" and "Not given"** (no health issue, no profession) always come last. In the heat map they get no colour, because they would make all other cells look pale.
- More than 8 colours cannot be told apart, so a chart with more series shows the 7 biggest and adds the rest up as "Other". The heat map has no such limit: use it for *age vs health issues*.

How it is counted: [backend/analytics.py](backend/analytics.py) has a small Cypher subquery for each dimension. It returns the value(s) of one user. `CALL (u) { ... }` runs it once for every user, and `count(DISTINCT u)` counts each user once per group:

```cypher
MATCH (u:User)
CALL (u) {
  WITH duration.between(u.dob, date()).years / 10 * 10 AS from
  RETURN toString(from) + '-' + toString(from + 9) AS value
}
WITH u, value AS x
CALL (u) {
  OPTIONAL MATCH (u)-[:HAS_HEALTH_ISSUE {status: 'active'}]->(h:HealthIssue)
  RETURN coalesce(h.name, 'None') AS value
}
WITH u, x, value AS split
RETURN x, split, count(DISTINCT u) AS users
```

`OPTIONAL MATCH` keeps the users without a health issue: they get the value `'None'` instead of being left out.

## Notifications: a personal message for every user

1. **Who gets the message:** the filters, e.g. users over 50 with joint problems.
2. **What it is about:** an instruction in English, e.g. *"Our new chair yoga class for joint pain starts on Monday 5 January, at 9 am online. Invite them warmly."*
3. **Channel and language:** WhatsApp (up to 400 characters), SMS (160) or push notification (120), in each user's preferred language or in English.
4. **Preview 5 messages** to check the instruction. Nothing is saved.
5. **Write messages for all matching users**, up to 500 per run. A progress bar shows how far it is.

Each run is saved as a **campaign** in `data/campaigns.json`, with its filters, instruction and messages. Open it from the sidebar, or download it as a CSV file for a spreadsheet or a messaging service.

How it works ([backend/notifications.py](backend/notifications.py)):
- The LLM writes 10 messages per request, with structured output (a list of `{user_id, message}`), and 4 requests run at the same time. 500 messages take about 1 to 2 minutes.
- Every message is personal: the LLM gets a few facts about each user and picks one or two that fit, such as the first name and a goal. It writes in the user's language and script, e.g. Marathi in Devanagari, and the preview shows what it was told about each user.
- The prompt also gives today's date, so "Happy New Year" names the right year: an LLM does not know the date by itself.
- The prompt forbids medical advice, promised results, and offers, dates or links that are not in the instruction.
- The default model is `openai:gpt-5.4-mini`, which is enough for short messages and costs little. Change it with `NOTIFICATION_MODEL` in `.env`.

**Nothing is sent.** The users are fake and no SMS or WhatsApp service is connected. A real system would send each message through such a service. That service would look up the mobile number from the user id on the server, so the number never has to pass through the browser or the LLM.

## Graph explorer

Pick users with the filters, tick what to draw around each user (city and state, language, profession, health issues, health issue groups, goals, referrals between them), choose how many users to draw (25 to 150), and click **Draw the graph**. Click a circle or an arrow to see its details. If more users match than are drawn, the first ones by user id are drawn, and the page says so.

[backend/explore.py](backend/explore.py) builds one query: the filters pick the users, and each ticked box adds one `COLLECT { MATCH p = ... RETURN p }`, a list of that user's paths of that kind. This gives one row per user, even for a user with many health issues. No LLM is involved.

## How the agent works

```mermaid
graph TD
    START([message]) --> classify
    classify -- question --> resolve_entities
    classify -- new information --> extract_facts
    resolve_entities --> generate_cypher
    resolve_entities -- unclear name --> END1([ask which one])
    generate_cypher --> run_cypher
    run_cypher -- error, try once more --> generate_cypher
    run_cypher -- ok --> answer
    answer --> END2([reply])
    extract_facts --> END3([reply with Confirm button])
```

Each box is one function in [backend/agent.py](backend/agent.py). The functions share a dictionary called the *state*: each one reads what it needs and returns what it changed.

| Node | What it does | Uses the LLM? |
|---|---|---|
| `classify` | Decides whether the message is a question or new information. | Yes |
| `resolve_entities` | Finds the names in the message and matches them to nodes. "sugar" becomes the health issue Diabetes. If a name fits several users or cities, it asks which one: "Priya Sharma" fits 4 users. | Yes, to find the names. The lookup itself is a fuzzy search (one that tolerates typos) in Neo4j. |
| `generate_cypher` | Writes a Cypher query. It sees the graph schema, the full short lists (every profession, health issue, city...), the matched names, and a few example queries. | Yes |
| `run_cypher` | Checks that the query only reads data, runs it, and hides mobile numbers in the result. If the query fails, the error goes back to `generate_cypher` for one more try. | No |
| `answer` | Writes the reply using only the rows that came back. | Yes |
| `extract_facts` | Turns new information into facts, checks them against the rules, and checks whether the graph has them already. Writes nothing. | Yes |

The agent has no memory of its own. The browser sends the last 6 messages with every request, so follow-ups work: after "Which Priya Sharma?", the answer "U03977" or "the one from Hyderabad" is understood.

**Show the graph** asks the LLM for a second query, one that returns the paths behind the answer instead of numbers (see [backend/graph_view.py](backend/graph_view.py)). Hundreds of circles cannot be read, so a large group of users is drawn as a sample of 25.

## What the chat may change

The LLM never writes a query that changes data. It only fills in a form (a fact), and fixed queries in [backend/facts.py](backend/facts.py) do the writing. Facts are checked twice: when proposed, and again after Confirm, because data from a browser can be forged.

| Allowed | Example |
|---|---|
| a user's health issue | "U00042 has knee pain" |
| a user's goal | "U00500 wants to improve flexibility" |
| a user's profession | "U00100 is a lawyer now" (replaces the old profession, because a user has at most one) |
| a referral | "U00010 brought in U00020" |
| related health issues | "Obesity is linked to back pain" |
| another name | "PCOD is also called Stein-Leventhal syndrome" |

A new health issue or goal, such as "U00042 has vertigo", becomes a new node. Users, professions and places must already exist.

**Not allowed:** a user's name, mobile number, date of birth, gender, city or language. In a real service, only the user changes these, in their own profile. "U00042 moved to Pune" gets a polite refusal.

### Seeing and removing what the chat added

Every node and relationship added through the chat has `source: "user"`, `added_at` and `original_text` (the sentence that was typed). Run these in the Neo4j Browser:

```cypher
// See what was added
MATCH (n {source: "user"}) RETURN n;
MATCH (a)-[r {source: "user"}]->(b) RETURN a.name, type(r), b.name, r.original_text;
MATCH (n) WHERE n.user_aliases IS NOT NULL RETURN n.name, n.user_aliases;

// Remove it again
MATCH ()-[r {source: "user"}]->() DELETE r;
MATCH (n {source: "user"}) DETACH DELETE n;
MATCH (n) WHERE n.user_aliases IS NOT NULL
SET n.aliases = [a IN n.aliases WHERE NOT a IN n.user_aliases]
REMOVE n.user_aliases, n.aliases_source, n.aliases_added_at, n.aliases_original_text
SET n.search_text = reduce(text = n.name + coalesce(" " + n.state, ""), a IN n.aliases | text + " " + a);
```

A changed profession deletes the old `WORKS_AS`. To get the generated professions back, run `python -m ingest.load_users` again.

## Privacy

Health information together with a name and a mobile number is sensitive personal data. In India, the Digital Personal Data Protection Act (DPDP Act, 2023) covers it. This project uses only fake users, but it is built as if the data were real:

- **Mobile numbers are hidden** before results leave the server: `+919350537559` becomes `+91XXXXXXXX59`. This covers the chat's result rows (which also go to the LLM provider), the graph pictures of the chat and the explorer, and the tables on the page. See [backend/privacy.py](backend/privacy.py). The check looks at the values, not at the column names, so a renamed or shortened number is caught too.
- **Notifications send only what a message needs** to the LLM provider: user id, first name, age, gender, city, language, profession, current health issues and goals. Never the surname, mobile number or date of birth. Sending less data is called *data minimisation*.
- **Analytics send nothing** to the LLM provider: the charts are counted by our own queries.
- **Profile details cannot be changed** through the chat (see above).
- **Consent:** every user has `consent_given_at`, the date they agreed that their data may be used.

**Limits.** Hiding numbers in the results is a safety net, not a guarantee: a cleverly written query could still return the digits one at a time. With real data, store mobile numbers where the chat's queries cannot read them, for example in a separate database, or give the chat a Neo4j user that may not read that property (Neo4j Enterprise Edition can do this). Also check what your LLM provider does with the data you send.

## Troubleshooting

| Problem | Likely cause and fix |
|---|---|
| `KeyError: 'NEO4J_URI'` or `KeyError: 'LLM_MODEL'` | `.env` is missing, has another name (such as `.env.txt`), or is not in the `HealthAnalyticsAI` folder. Copy `.env.example` to `.env` (step 4). |
| `api_key client option must be set` or `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` not found | The API key for the provider in `LLM_MODEL` (or `NOTIFICATION_MODEL`) is missing from `.env`. |
| `Unable to retrieve routing information`, `Connection refused`, or `/health` says *Neo4j is not reachable* | Neo4j is not running. Start it with `neo4j start`, `docker start healthanalytics-neo4j`, or in Neo4j Desktop. |
| `The client is unauthorized` | Wrong password in `.env`. With Homebrew, `neo4j-admin dbms set-initial-password` works only before the first start. With Docker, the password is the one in `NEO4J_AUTH`. |
| `Invalid input` errors that point at `CALL (u)`, `COLLECT {` or `$(` | Neo4j is older than 2025.06, or the database still uses Cypher 5. See *Check that it runs* in step 2. |
| `data/users.json not found` | Run `python -m ingest.generate_users` first. |
| `No module named 'backend'` | Run the commands from the `HealthAnalyticsAI` folder. |
| `No module named 'fastapi'` (or another package) | The virtual environment is not active. Activate it (step 3). |
| Windows PowerShell: *running scripts is disabled on this system* | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then activate again. Or use the Command Prompt. |
| `python3 -m venv` fails, or the packages need a newer Python | Python is older than 3.11. Install a newer one and run `python3.12 -m venv .venv`. |
| `Address already in use` | Something else uses port 8000. Run `uvicorn backend.main:app --reload --port 8001` and open http://localhost:8001. |
| `port is already allocated` (Docker) | Another Neo4j already runs on port 7687. Stop it, or use that one. |
| The charts or graph pictures stay empty | The browser cannot load Chart.js or vis-network from cdn.jsdelivr.net. Check the internet connection, or a firewall or ad blocker. |
| A page still looks old after an update | The browser kept an old copy. Reload once with Cmd+Shift+R (Windows: Ctrl+Shift+R). |
| A surprising answer | Open **How I found this** and read the query. See also [eval/questions.md](eval/questions.md). |

## Files

```
.gitignore                 what git leaves out: .env, .venv, data/
.env.example               the settings, with placeholders: copy it to .env
ingest/reference_data.py   the fixed lists: places, languages, professions, health issues, goals
ingest/generate_users.py   creates the fake users (data/users.json)
ingest/load_users.py       loads them into Neo4j
backend/db.py              runs queries, describes the schema
backend/entities.py        matches typed names to nodes
backend/prompts.py         all LLM prompts
backend/facts.py           facts added through the chat: models, rules, and the write queries
backend/privacy.py         hides mobile numbers
backend/agent.py           the LangGraph agent (chat)
backend/graph_view.py      the query behind "Show the graph" (chat)
backend/filters.py         the filters: which users, as a Cypher WHERE (analytics, notifications, explorer)
backend/analytics.py       the numbers for a chart
backend/dashboards.py      saving dashboards
backend/notifications.py   personal messages and campaigns
backend/explore.py         the graph explorer's query
backend/storage.py         saves dashboards and campaigns as JSON files in data/
backend/main.py            the web API
backend/cli.py             chat in the terminal
frontend/index.html        the chat page             (chat.js)
frontend/analytics.html    the analytics page        (analytics.js, charts.js)
frontend/notifications.html  the notifications page  (notifications.js)
frontend/explore.html      the graph explorer        (explore.js)
frontend/common.js         helpers every page uses
frontend/filters.js        the filter form
frontend/graph.js          draws a graph (chat and explorer)
eval/questions.md          test questions with the expected answers
```

API, also to try at http://localhost:8000/docs:

| Part | Requests |
|---|---|
| Chat | `POST /chat`, `POST /chat/stream`, `POST /graph`, `POST /facts/confirm` |
| Filters | `GET /options` (the choices), `POST /users/count` |
| Analytics | `POST /analytics/chart`, `GET /dashboards`, `POST /dashboards` (create or save), `DELETE /dashboards/{id}` |
| Notifications | `POST /notifications/preview`, `POST /notifications/generate` (with progress), `GET /campaigns`, `GET /campaigns/{id}`, `DELETE /campaigns/{id}` |
| Graph explorer | `POST /explore` |
| Other | `GET /schema`, `GET /health` |
